"""
Regression tests for Task 14A-1: Binance REST & DatasetManager candle closure detection.
Covers:
- Missing HTTP Date header (explicit warning + observable fallback + conservative margin)
- Invalid HTTP Date header (explicit warning + observable fallback + conservative margin)
- Timezone-naive Date header normalization to UTC (never local OS timezone)
- Valid GMT Date header handling
- Exact 1-second HTTP Date candle-close boundary
- Forming candle exclusion from confirmed analytical snapshots
"""
import json
import logging
import time
import pytest
from app.data.binance import BinanceMarketDataProvider
from app.data.schema import CandleStateEnum
from app.indicators.engine import IndicatorEngine
from app.backtesting.dataset import DatasetManager


def _make_raw_row(open_ms: int, close_ms: int, close_price: float) -> list:
    return [
        open_ms,
        "50000.0",
        str(close_price + 50.0),
        str(close_price - 50.0),
        str(close_price),
        "100.0",
        close_ms,
        "5000000.0",
        200,
        "50.0",
        "2500000.0",
        "0",
    ]


def _install_mock_response(monkeypatch, provider: BinanceMarketDataProvider, raw_rows: list, headers=None):
    class MockResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return raw_rows

    if headers is not None:
        MockResponse.headers = headers

    class MockClient:
        is_closed = False

        async def get(self, url, params=None):
            return MockResponse()

        async def aclose(self):
            pass

    async def mock_get_client(self):
        return MockClient()

    monkeypatch.setattr(provider, "_get_client", mock_get_client.__get__(provider))


@pytest.mark.asyncio
async def test_valid_gmt_date_header_and_forming_candle_exclusion(monkeypatch):
    provider = BinanceMarketDataProvider()

    # Exchange Date: Sun, 01 Jun 2025 12:00:30 GMT -> 1748779230000 ms
    base_ms = 1748779200000  # 12:00:00.000
    raw_rows = [
        _make_raw_row(base_ms - 60000 * (3 - i), base_ms - 60000 * (2 - i) - 1, 60000.0 + i)
        for i in range(3)
    ]
    raw_rows.append(_make_raw_row(base_ms, base_ms + 59999, 69999.0))

    _install_mock_response(monkeypatch, provider, raw_rows, headers={"Date": "Sun, 01 Jun 2025 12:00:30 GMT"})

    candles = await provider.get_historical_klines("BTCUSDT", "1m", limit=4)
    assert provider.last_time_source == BinanceMarketDataProvider.TIME_SOURCE_EXCHANGE_HTTP_DATE
    assert provider.last_reference_time_ms == 1748779230000
    assert len(candles) == 4
    assert all(c.is_closed is True and c.state == CandleStateEnum.CLOSED for c in candles[:-1])
    assert candles[-1].is_closed is False
    assert candles[-1].state == CandleStateEnum.UPDATING

    snap_conf = IndicatorEngine.calculate_snapshot(candles, "BTCUSDT", "1m", is_confirmed=True)
    snap_rt = IndicatorEngine.calculate_snapshot(candles, "BTCUSDT", "1m", is_confirmed=False)
    assert snap_conf.timestamp == candles[-2].timestamp
    assert snap_rt.timestamp == candles[-1].timestamp


@pytest.mark.asyncio
async def test_exact_one_second_http_date_candle_close_boundary(monkeypatch):
    provider = BinanceMarketDataProvider()
    # Candle 12:00:00.000 .. 12:00:59.999 -> close_time = 1748779259999
    open_ms = 1748779200000
    close_ms = 1748779259999
    raw_rows = [_make_raw_row(open_ms, close_ms, 60500.0)]

    # At 12:00:59 GMT -> ref = 1748779259000 < close_ms (1748779259999) => still UPDATING
    _install_mock_response(monkeypatch, provider, raw_rows, headers={"Date": "Sun, 01 Jun 2025 12:00:59 GMT"})
    candles_before = await provider.get_historical_klines("BTCUSDT", "1m", limit=1)
    assert candles_before[0].is_closed is False
    assert candles_before[0].state == CandleStateEnum.UPDATING

    # At 12:01:00 GMT -> ref = 1748779260000 >= close_ms => CLOSED
    _install_mock_response(monkeypatch, provider, raw_rows, headers={"Date": "Sun, 01 Jun 2025 12:01:00 GMT"})
    candles_after = await provider.get_historical_klines("BTCUSDT", "1m", limit=1)
    assert candles_after[0].is_closed is True
    assert candles_after[0].state == CandleStateEnum.CLOSED


@pytest.mark.asyncio
async def test_timezone_naive_date_header_normalized_to_utc(monkeypatch):
    provider = BinanceMarketDataProvider()
    open_ms = 1748779200000
    close_ms = 1748779259999
    raw_rows = [_make_raw_row(open_ms, close_ms, 60500.0)]

    # No GMT/offset suffix: must interpret as 12:01:00 UTC (1748779260000), never OS local time
    _install_mock_response(monkeypatch, provider, raw_rows, headers={"Date": "Sun, 01 Jun 2025 12:01:00"})
    candles = await provider.get_historical_klines("BTCUSDT", "1m", limit=1)
    assert provider.last_time_source == BinanceMarketDataProvider.TIME_SOURCE_EXCHANGE_HTTP_DATE
    assert provider.last_reference_time_ms == 1748779260000
    assert candles[0].is_closed is True


@pytest.mark.asyncio
async def test_missing_date_header_logs_warning_and_applies_conservative_margin(monkeypatch, caplog):
    provider = BinanceMarketDataProvider()
    now_ms = int(time.time() * 1000)

    raw_rows = [
        _make_raw_row(now_ms - 180_000, now_ms - 120_000, 50000.0),  # Safely >60s old -> CLOSED
        _make_raw_row(now_ms - 65_000, now_ms - 5_000, 50500.0),     # Within 60s skew margin -> HELD UPDATING
        _make_raw_row(now_ms - 10_000, now_ms + 50_000, 51000.0),    # Future close -> UPDATING
    ]
    _install_mock_response(monkeypatch, provider, raw_rows, headers=None)

    with caplog.at_level(logging.WARNING, logger="crypto_ai_trading"):
        candles = await provider.get_historical_klines("BTCUSDT", "1m", limit=3)

    assert provider.last_time_source == BinanceMarketDataProvider.TIME_SOURCE_LOCAL_FALLBACK_MISSING_DATE
    assert any("Missing HTTP Date header" in rec.message for rec in caplog.records)
    assert candles[0].is_closed is True
    assert candles[1].is_closed is False and candles[1].state == CandleStateEnum.UPDATING
    assert candles[2].is_closed is False and candles[2].state == CandleStateEnum.UPDATING


@pytest.mark.asyncio
async def test_invalid_date_header_logs_warning_and_applies_conservative_margin(monkeypatch, caplog):
    provider = BinanceMarketDataProvider()
    now_ms = int(time.time() * 1000)

    raw_rows = [
        _make_raw_row(now_ms - 180_000, now_ms - 120_000, 50000.0),
        _make_raw_row(now_ms - 65_000, now_ms - 5_000, 50500.0),
    ]
    _install_mock_response(monkeypatch, provider, raw_rows, headers={"Date": "not-a-valid-http-date"})

    with caplog.at_level(logging.WARNING, logger="crypto_ai_trading"):
        candles = await provider.get_historical_klines("BTCUSDT", "1m", limit=2)

    assert provider.last_time_source == BinanceMarketDataProvider.TIME_SOURCE_LOCAL_FALLBACK_INVALID_DATE
    assert any("Invalid Binance HTTP Date header" in rec.message for rec in caplog.records)
    assert candles[0].is_closed is True
    assert candles[1].is_closed is False and candles[1].state == CandleStateEnum.UPDATING


def test_dataset_manager_parse_respects_exchange_reference_time(tmp_path):
    dm = DatasetManager(raw_data_dir=str(tmp_path / "raw"), processed_data_dir=str(tmp_path / "proc"))
    ref_ms = 1700000950000
    raw_rows = [
        _make_raw_row(1700000000000, 1700000899999, 50000.0),
        _make_raw_row(1700000900000, 1700001799999, 50100.0),
    ]

    candles = dm.parse_binance_raw_klines(raw_rows, reference_timestamp_ms=ref_ms)
    assert candles[0].is_closed is True
    assert candles[0].state == CandleStateEnum.CLOSED
    assert candles[1].is_closed is False
    assert candles[1].state == CandleStateEnum.UPDATING

    raw_file = tmp_path / "raw" / "BTCUSDT_15m_with_ref.json"
    raw_file.write_text(
        json.dumps(
            {
                "symbol": "BTCUSDT",
                "timeframe": "15m",
                "exchange_time_ms": ref_ms,
                "klines": raw_rows,
            }
        ),
        encoding="utf-8",
    )
    loaded, _ = dm.load_from_raw_file(str(raw_file))
    assert loaded[0].is_closed is True
    assert loaded[1].is_closed is False
