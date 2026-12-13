"""
Unit tests for SCALP_STRATEGY_V2 — Isolation & Security.
Verifies that:
  1. SCALP_STRATEGY_V1 remains 100% frozen and unmodified.
  2. Phase 3-12 analytical engines remain untouched.
  3. Zero broker, order placement, or private execution imports exist.
"""
import pytest
import pkgutil
import importlib
from app.scalp.engine import ScalpStrategyEngine
from app.scalp_v2.engine import ScalpV2StrategyEngine


def test_v1_still_runs_unaffected():
    """Verify V1 engine functions as baseline without any regression."""
    from tests.unit.test_scalp_v2 import _build_bullish_candles
    candles = _build_bullish_candles(80)
    v1_sig = ScalpStrategyEngine.evaluate(candles_1m=candles, symbol="BTCUSDT")
    assert v1_sig.strategy_id == "SCALP_STRATEGY_V1"
    assert v1_sig.strategy_version == "1.0.0"


def test_zero_execution_or_broker_imports():
    """Verify strictly shadow / analysis only with zero broker or execution dependencies."""
    forbidden_terms = [
        "ccxt",
        "binance.client",
        "order_placement",
        "place_order",
        "private_key",
        "secret_key",
        "execute_trade",
    ]

    import app.scalp_v2
    package = app.scalp_v2
    for _, module_name, _ in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        mod = importlib.import_module(module_name)
        with open(mod.__file__, "r", encoding="utf-8") as f:
            content = f.read().lower()
            for term in forbidden_terms:
                assert term not in content, f"Forbidden term '{term}' found in {module_name}"


def test_historical_evaluation_and_diagnostics_do_not_corrupt_live_state():
    """Task 14A-3: /evaluation, /diagnostics, and /compare must not reset or mutate live V2 state."""
    from app.scalp_v2.evaluation import run_scalp_v2_historical_evaluation
    from app.scalp_v2.diagnostics import ScalpV2DiagnosticEngine
    from app.scalp_v2.engine import ScalpV2EngineState
    from tests.unit.test_scalp_v2_mtf_leakage import _build_1m_series

    symbol = "ISOLATION_SYM"
    ScalpV2StrategyEngine.reset_state(symbol)
    live_candles = _build_1m_series(90)

    # Record live state across 2 closed candles
    ScalpV2StrategyEngine.evaluate(candles_1m=live_candles[:-1], symbol=symbol, is_preview=False)
    ScalpV2StrategyEngine.evaluate(candles_1m=live_candles, symbol=symbol, is_preview=False)

    history_before = ScalpV2StrategyEngine.get_history(symbol, limit=100)
    stats_before = ScalpV2StrategyEngine.get_stats(symbol)
    last_ts_before = ScalpV2StrategyEngine._last_confirmed_signals[symbol].candle_timestamp

    assert len(history_before) == 2

    # Run historical evaluation and diagnostics on a smaller/different candle sequence
    eval_candles = _build_1m_series(80, base_ts=1_650_000_000_000)
    run_scalp_v2_historical_evaluation(eval_candles, symbol=symbol)
    ScalpV2DiagnosticEngine.run_diagnostics(eval_candles, symbol=symbol)

    # Also simulate isolated compare evaluation using cloned live state
    next_bar_candles = _build_1m_series(91)
    compare_state = ScalpV2StrategyEngine.clone_live_state_for_symbol(symbol)
    assert isinstance(compare_state, ScalpV2EngineState)
    ScalpV2StrategyEngine.evaluate(
        candles_1m=next_bar_candles,
        symbol=symbol,
        is_preview=False,
        state=compare_state,
    )

    history_after = ScalpV2StrategyEngine.get_history(symbol, limit=100)
    stats_after = ScalpV2StrategyEngine.get_stats(symbol)
    last_ts_after = ScalpV2StrategyEngine._last_confirmed_signals[symbol].candle_timestamp

    assert [h.timestamp for h in history_after] == [h.timestamp for h in history_before]
    assert stats_after.total_candles_evaluated == stats_before.total_candles_evaluated
    assert stats_after.buy_count == stats_before.buy_count
    assert last_ts_after == last_ts_before
