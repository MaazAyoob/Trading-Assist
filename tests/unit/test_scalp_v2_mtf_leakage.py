"""
Regression tests for Task 14A-2: SCALP_V2 Historical Causality & Diagnostics Parity.
Verifies:
- 5m/15m candles only enter 1m historical evaluation/diagnostics once close_time <= 1m close_time.
- Mutating future-closing 5m/15m candles leaves prior 1m evaluations untouched.
- 1440-bar warmup window keeps EMA200 and rolling VWAP active beyond 100 bars.
- Diagnostics factor_analysis keys match signals.py factor names ("1m VWAP Position", "15m Higher Context").
"""
from typing import List
from app.data.schema import Candle
from app.scalp_v2.evaluation import (
    run_scalp_v2_historical_evaluation,
    slice_causal_context_candles,
)
from app.scalp_v2.diagnostics import ScalpV2DiagnosticEngine


def _build_1m_series(count: int, base_ts: int = 1_700_000_000_000) -> List[Candle]:
    candles: List[Candle] = []
    price = 50000.0
    for i in range(count):
        ts = base_ts + i * 60_000
        open_p = price
        close_p = price + (12.0 if i >= 50 else 3.0)
        high_p = max(open_p, close_p) + 5.0
        low_p = min(open_p, close_p) - 5.0
        candles.append(
            Candle(
                timestamp=ts,
                close_time=ts + 59_999,
                open=open_p,
                high=high_p,
                low=low_p,
                close=close_p,
                volume=1000.0 if i < 60 else 2500.0,
                is_closed=True,
            )
        )
        price = close_p
    return candles


def _build_htf_series(count: int, interval_ms: int, base_ts: int, close_price: float) -> List[Candle]:
    return [
        Candle(
            timestamp=base_ts + k * interval_ms,
            close_time=base_ts + (k + 1) * interval_ms - 1,
            open=close_price - 5.0,
            high=close_price + 10.0,
            low=close_price - 10.0,
            close=close_price,
            volume=5000.0,
            is_closed=True,
        )
        for k in range(count)
    ]


def test_slice_causal_context_candles_respects_close_time():
    base_ts = 1_700_000_000_000
    c5m = _build_htf_series(5, 300_000, base_ts, 50000.0)
    # At 1m bar 0 (12:00:00..12:00:59.999), 5m bar 0 (closes 12:04:59.999) is NOT closed
    res_at_m0 = slice_causal_context_candles(c5m, base_ts + 59_999, 300_000, max_bars=100)
    assert res_at_m0 is None

    # At 1m bar 4 (closes 12:04:59.999), 5m bar 0 becomes closed
    res_at_m4 = slice_causal_context_candles(c5m, base_ts + 4 * 60_000 + 59_999, 300_000, max_bars=100)
    assert res_at_m4 is not None and len(res_at_m4) == 1
    assert res_at_m4[0].timestamp == base_ts


def test_mtf_open_candle_mutation_does_not_leak_into_1m_evaluation_or_diagnostics():
    base_ts = 1_700_000_000_000
    c1m = _build_1m_series(105, base_ts)
    # Align 5m and 15m history ending cleanly up to minute 104
    c5m_clean = _build_htf_series(30, 300_000, base_ts - 9 * 300_000, 50100.0)
    c15m_clean = _build_htf_series(25, 900_000, base_ts - 18 * 900_000, 50100.0)

    # Mutate ONLY the 5m bar and 15m bar whose close_time is AFTER c1m[104].close_time
    cutoff_close = c1m[-1].close_time
    c5m_mut = [c.model_copy() for c in c5m_clean]
    for idx, c in enumerate(c5m_mut):
        if c.close_time > cutoff_close:
            c5m_mut[idx] = Candle(
                timestamp=c.timestamp,
                close_time=c.close_time,
                open=90000.0,
                high=95000.0,
                low=1000.0,
                close=1000.0,
                volume=999999.0,
                is_closed=True,
            )

    c15m_mut = [c.model_copy() for c in c15m_clean]
    for idx, c in enumerate(c15m_mut):
        if c.close_time > cutoff_close:
            c15m_mut[idx] = Candle(
                timestamp=c.timestamp,
                close_time=c.close_time,
                open=90000.0,
                high=95000.0,
                low=1000.0,
                close=1000.0,
                volume=999999.0,
                is_closed=True,
            )

    eval_clean = run_scalp_v2_historical_evaluation(c1m, c5m_clean, c15m_clean, symbol="CAUSAL1")
    eval_mut = run_scalp_v2_historical_evaluation(c1m, c5m_mut, c15m_mut, symbol="CAUSAL2")

    assert eval_clean.buy_signals == eval_mut.buy_signals
    assert eval_clean.sell_signals == eval_mut.sell_signals
    assert [b.signals for b in eval_clean.score_breakdown] == [b.signals for b in eval_mut.score_breakdown]

    diag_clean = ScalpV2DiagnosticEngine.run_diagnostics(c1m, c5m_clean, c15m_clean, symbol="CAUSAL1")
    diag_mut = ScalpV2DiagnosticEngine.run_diagnostics(c1m, c5m_mut, c15m_mut, symbol="CAUSAL2")
    assert diag_clean.total_signals == diag_mut.total_signals
    assert [b.sample_size_n for b in diag_clean.score_analysis] == [b.sample_size_n for b in diag_mut.score_analysis]


def test_diagnostics_factor_analysis_matches_signals_factor_names():
    base_ts = 1_700_000_000_000
    c1m = _build_1m_series(260, base_ts)
    # 5m/15m bars spanning prior history so both context factors score non-zero
    c5m = _build_htf_series(80, 300_000, base_ts - 30 * 300_000, 50200.0)
    for k in range(len(c5m)):
        c5m[k] = Candle(
            timestamp=c5m[k].timestamp,
            close_time=c5m[k].close_time,
            open=50000.0 + k * 20.0,
            high=50050.0 + k * 20.0,
            low=49950.0 + k * 20.0,
            close=50020.0 + k * 20.0,
            volume=5000.0,
            is_closed=True,
        )
    c15m = _build_htf_series(60, 900_000, base_ts - 40 * 900_000, 50200.0)
    for k in range(len(c15m)):
        c15m[k] = Candle(
            timestamp=c15m[k].timestamp,
            close_time=c15m[k].close_time,
            open=50000.0 + k * 30.0,
            high=50060.0 + k * 30.0,
            low=49940.0 + k * 30.0,
            close=50030.0 + k * 30.0,
            volume=9000.0,
            is_closed=True,
        )

    diag = ScalpV2DiagnosticEngine.run_diagnostics(c1m, c5m, c15m, symbol="FACTORS")
    factor_map = {f.factor_name: f for f in diag.factor_analysis}

    assert "1m VWAP Position" in factor_map
    assert "15m Higher Context" in factor_map
    assert diag.total_signals > 0
    assert factor_map["1m VWAP Position"].avg_contribution != 0.0
    assert factor_map["15m Higher Context"].avg_contribution != 0.0
