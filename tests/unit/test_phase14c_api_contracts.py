"""
Phase 14C API Contract Regression Tests
Verifies that backend REST payloads match the reconciled TypeScript contracts:
- /api/v1/trade-decision exposes confirmed_decision, realtime_preview, multi_strategy, and quality.
- /api/v1/scalp/compare exposes v1 (with trade_plan) and v2 (with entry, stop_loss, take_profits, alignment_score).
- MarketDataQuality uses canonical candle_count, stale, and validation_messages keys.
"""

import time
import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app
from app.data.schema import Candle, CandleStateEnum


def _make_candles(count: int = 250, tf_seconds: int = 60):
    now_ms = int(time.time() * 1000)
    step_ms = tf_seconds * 1000
    latest_closed_start = (now_ms // step_ms - 1) * step_ms
    base_ts = latest_closed_start - (count - 1) * step_ms
    return [
        Candle(
            timestamp=base_ts + i * step_ms,
            open=60000.0 + i * 2.0,
            high=60040.0 + i * 2.0,
            low=59960.0 + i * 2.0,
            close=60020.0 + i * 2.0,
            volume=25.0 + (i % 7),
            close_time=base_ts + (i + 1) * step_ms - 1,
            is_closed=True,
            state=CandleStateEnum.CLOSED,
        )
        for i in range(count)
    ]


@pytest.mark.asyncio
async def test_trade_decision_api_contract_keys():
    class MockProvider:
        async def get_historical_klines(self, symbol, timeframe, limit=300, start_time=None, end_time=None):
            tf_map = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
            return _make_candles(count=min(limit, 300), tf_seconds=tf_map.get(timeframe, 900))

        async def close(self):
            pass

    from app.api.v1.endpoints import trade_decision

    app.dependency_overrides[trade_decision.get_market_provider] = lambda: MockProvider()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get(
                "/api/v1/trade-decision?symbol=BTCUSDT&timeframe=15m&include_realtime=true"
            )
            assert res.status_code == 200
            data = res.json()

            # Reconciled field names expected by frontend/src/services/api.ts
            assert "confirmed_decision" in data
            assert "realtime_preview" in data
            assert "multi_strategy" in data
            assert "realtime_decision" not in data
            assert "multi_strategy_decisions" not in data

            # Canonical MarketDataQuality schema expected by DataQualityBadge & Header
            quality = data["quality"]
            assert isinstance(quality["candle_count"], int)
            assert isinstance(quality["stale"], bool)
            assert isinstance(quality["validation_messages"], list)
            assert quality["status"] in {"HEALTHY", "DEGRADED", "INSUFFICIENT_DATA", "UNHEALTHY"}
    finally:
        app.dependency_overrides.pop(trade_decision.get_market_provider, None)


@pytest.mark.asyncio
async def test_scalp_compare_api_contract_keys():
    class MockProvider:
        async def get_historical_klines(self, symbol, timeframe, limit=300, start_time=None, end_time=None):
            tf_map = {"1m": 60, "5m": 300, "15m": 900}
            return _make_candles(count=min(limit, 300), tf_seconds=tf_map.get(timeframe, 60))

        async def close(self):
            pass

    from app.api.v1.endpoints import scalp_v2

    app.dependency_overrides[scalp_v2.get_market_provider] = lambda: MockProvider()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/v1/scalp/compare?symbol=BTCUSDT")
            assert res.status_code == 200
            data = res.json()

            assert "v1" in data and "v2" in data
            assert "direction" in data["v1"]
            assert "score" in data["v1"]
            assert "trade_plan" in data["v1"]

            v2 = data["v2"]
            assert "direction" in v2
            assert "trade_state" in v2
            assert "alignment_score" in v2
            assert "entry" in v2
            assert "stop_loss" in v2
            assert "take_profits" in v2
    finally:
        app.dependency_overrides.pop(scalp_v2.get_market_provider, None)
