"""
Unit and Integration Tests for Phase 8 — Controlled Strategy Research Engine.
Verifies baseline immutability, experiment filter correctness, partition isolation, and gate logic.
"""

import copy
import pytest
from app.data.schema import Candle, CandleStateEnum
from app.strategy_research.config import (
    STRATEGY_BASELINE,
    BASELINE_CONFIG_VERSION,
    EXPERIMENT_DEFINITIONS,
    TRAIN_START, TRAIN_END,
    VAL_START, VAL_END,
    TEST_START, TEST_END,
)
from app.strategy_research.baseline import BaselineStrategyRunner
from app.strategy_research.experiments import (
    PullbackResearchFilter,
    DivergenceResearchFilter,
    FirstStructuralEventFilter,
    EpisodeCooldownFilter,
    ExtensionResearchFilter,
)
from app.strategy_research.selection import StrategySelectionEngine
from app.strategy_research.evaluation import StrategyEvaluator
from app.strategy_research.models import PartitionPerformanceMetrics, ResearchStatusEnum
from app.strategy_research.engine import StrategyResearchEngine


def generate_synthetic_candles(n: int = 350) -> list[Candle]:
    """Generates synthetic 15m candles with a realistic trending price walk."""
    import numpy as np
    rng = np.random.default_rng(42)
    candles = []
    price = 50000.0
    start_ts = 1704067200000

    for i in range(n):
        ts = start_ts + i * 900000
        ret = rng.normal(0.0002, 0.003)
        open_p = price
        close_p = open_p * (1.0 + ret)
        high_p = max(open_p, close_p) * (1.0 + abs(rng.normal(0, 0.001)))
        low_p = min(open_p, close_p) * (1.0 - abs(rng.normal(0, 0.001)))
        vol = float(rng.uniform(10.0, 100.0))

        candles.append(Candle(
            timestamp=ts,
            open=round(open_p, 2),
            high=round(high_p, 2),
            low=round(low_p, 2),
            close=round(close_p, 2),
            volume=round(vol, 4),
            close_time=ts + 899999,
            is_closed=True,
            state=CandleStateEnum.CLOSED,
        ))
        price = close_p

    return candles


def test_baseline_immutability():
    """Verifies that Phase 5 Baseline identity and frozen versions are immutable."""
    identity = BaselineStrategyRunner.get_baseline_identity()
    assert identity["baseline_id"] == "PHASE5_V0.5.0"
    assert identity["engine_version"] == "0.5.0"
    assert identity["config_version"] == "2026-08-24-v1"
    assert identity["immutable"] is True


def test_experiment_predeclared_definitions():
    """Verifies that all required candidate experiments are predeclared without grid sweeps."""
    assert "EXP_A1_PULLBACK_EMA21" in EXPERIMENT_DEFINITIONS
    assert "EXP_A2_PULLBACK_VWAP" in EXPERIMENT_DEFINITIONS
    assert "EXP_B1_DIVERGENCE_RSI" in EXPERIMENT_DEFINITIONS
    assert "EXP_B2_DIVERGENCE_MACD" in EXPERIMENT_DEFINITIONS
    assert "EXP_C1_FIRST_STRUCTURAL_EVENT" in EXPERIMENT_DEFINITIONS
    assert "EXP_D1_EPISODE_COOLDOWN" in EXPERIMENT_DEFINITIONS
    assert "EXP_E1_EXTENSION_FILTER_EMA21" in EXPERIMENT_DEFINITIONS
    assert "EXP_E2_EXTENSION_FILTER_VWAP" in EXPERIMENT_DEFINITIONS
    assert "EXP_F1_COMBINED_CANDIDATE" in EXPERIMENT_DEFINITIONS


def test_episode_cooldown_filter_logic():
    """Verifies that EpisodeCooldownFilter emits exactly one setup per directional run."""
    flt = EpisodeCooldownFilter()
    flt.reset()

    assert flt.evaluate("LONG_SETUP") is True
    assert flt.evaluate("LONG_SETUP") is False
    assert flt.evaluate("LONG_SETUP") is False

    # Direction change triggers new episode setup
    assert flt.evaluate("SHORT_SETUP") is True
    assert flt.evaluate("SHORT_SETUP") is False


def test_first_structural_event_filter_logic():
    """Verifies that FirstStructuralEventFilter only allows signals within max_bars_post_breakout."""
    assert FirstStructuralEventFilter.evaluate(candle_idx=10, last_structure_event_idx=10, max_bars_post_breakout=3) is True
    assert FirstStructuralEventFilter.evaluate(candle_idx=12, last_structure_event_idx=10, max_bars_post_breakout=3) is True
    assert FirstStructuralEventFilter.evaluate(candle_idx=14, last_structure_event_idx=10, max_bars_post_breakout=3) is False
    assert FirstStructuralEventFilter.evaluate(candle_idx=10, last_structure_event_idx=None, max_bars_post_breakout=3) is False


def test_chronological_partition_boundaries():
    """Verifies strict non-overlapping chronological partition boundaries."""
    assert TRAIN_START < TRAIN_END
    assert TRAIN_END < VAL_START
    assert VAL_START < VAL_END
    assert VAL_END < TEST_START
    assert TEST_START < TEST_END


def test_promotion_gates_logic():
    """Verifies deterministic promotion gate grading and status lifecycle assignment."""
    b_val = PartitionPerformanceMetrics(
        partition_name="VAL", start_timestamp=VAL_START, end_timestamp=VAL_END,
        candle_count=1000, signal_count=500, long_count=250, short_count=250,
        signals_per_day=5.0, signals_per_100_candles=50.0,
        h5_median=-0.00033, positive_rate_5c=45.9,
    )
    c_val = PartitionPerformanceMetrics(
        partition_name="VAL", start_timestamp=VAL_START, end_timestamp=VAL_END,
        candle_count=1000, signal_count=100, long_count=50, short_count=50,
        signals_per_day=1.0, signals_per_100_candles=10.0,
        h5_median=+0.00050, positive_rate_5c=52.0,
        long_5c_median=0.0004, short_5c_median=0.0006,
        score_monotonicity_grade="WEAKLY_MONOTONIC", score_spearman_corr=0.6,
        regime_breakdown={"TRENDING_BULLISH": {}, "RANGING": {}},
    )
    c_test = PartitionPerformanceMetrics(
        partition_name="TEST", start_timestamp=TEST_START, end_timestamp=TEST_END,
        candle_count=1000, signal_count=80, long_count=40, short_count=40,
        signals_per_day=0.8, signals_per_100_candles=8.0,
        h5_median=+0.00030, positive_rate_5c=50.0,
    )
    b_test = PartitionPerformanceMetrics(
        partition_name="TEST", start_timestamp=TEST_START, end_timestamp=TEST_END,
        candle_count=1000, signal_count=500, long_count=250, short_count=250,
        signals_per_day=5.0, signals_per_100_candles=50.0,
        h5_median=-0.00053, positive_rate_5c=42.9,
    )

    gates, status, rationale = StrategySelectionEngine.evaluate_gates(
        candidate_val=c_val, baseline_val=b_val,
        candidate_test=c_test, baseline_test=b_test,
    )

    assert status in [ResearchStatusEnum.CANDIDATE_FOR_PAPER_TRADING, ResearchStatusEnum.RESEARCH_PROMOTED]
    assert len(gates) == 10
    assert sum(1 for g in gates if g.passed) >= 8


def test_research_engine_synthetic_run():
    """Verifies that StrategyResearchEngine runs deterministically on synthetic candles."""
    candles = generate_synthetic_candles(n=350)
    results = StrategyResearchEngine.run_all_experiments(candles)

    assert "BASELINE" in results
    assert "EXP_A1_PULLBACK_EMA21" in results
    assert "EXP_A2_PULLBACK_VWAP" in results
    assert "EXP_F1_COMBINED_CANDIDATE" in results
    assert results["BASELINE"].status == ResearchStatusEnum.VALIDATION_FAILED


def test_divergence_macd_hist_and_f1_structural_gates():
    """Verify EXP_B2 MACD histogram divergence and EXP_F1 first_structural_event parameters are active."""
    from app.indicators.base import (
        IndicatorSnapshot, TrendIndicators, MomentumIndicators, VolatilityIndicators, VolumeIndicators,
    )
    from app.structure.models import SwingPoint, SwingTypeEnum
    from app.signals.models import SignalDirectionEnum
    from app.data.schema import QualityStatusEnum
    from app.strategy_research.experiments import CombinedStrategyFilter

    base_ts = 1704067200000
    candle = Candle(timestamp=base_ts + 200 * 900000, open=50000.0, high=50100.0, low=49900.0, close=50050.0, volume=100.0, is_closed=True, state=CandleStateEnum.CLOSED)
    swings = [
        SwingPoint(id="SH_1", type=SwingTypeEnum.SWING_HIGH, price=50000.0, swing_timestamp=base_ts + 10 * 900000, confirmation_timestamp=base_ts + 13 * 900000, is_confirmed=True),
        SwingPoint(id="SH_2", type=SwingTypeEnum.SWING_HIGH, price=51000.0, swing_timestamp=base_ts + 30 * 900000, confirmation_timestamp=base_ts + 33 * 900000, is_confirmed=True),
    ]
    ind_bear_div = IndicatorSnapshot(
        symbol="BTCUSDT", timeframe="15m", timestamp=candle.timestamp, is_confirmed=True, quality_status=QualityStatusEnum.HEALTHY,
        trend=TrendIndicators(ema_21=50000.0),
        momentum=MomentumIndicators(rsi=65.0, macd_histogram=10.0),
        volatility=VolatilityIndicators(atr=200.0),
        volume=VolumeIndicators(),
    )
    # Earlier swing peak had stronger MACD histogram (40.0 > 10.0) -> bearish divergence suppresses LONG
    hist_map = {swings[0].swing_timestamp: 40.0}
    assert DivergenceResearchFilter.evaluate(SignalDirectionEnum.LONG_SETUP, swings, ind_bear_div, "MACD_HIST", macd_hist_by_ts=hist_map) is False
    # If current MACD histogram is stronger (50.0 > 40.0) -> confirms expansion, permitted
    ind_bull_conf = ind_bear_div.model_copy(deep=True)
    ind_bull_conf.momentum.macd_histogram = 50.0
    assert DivergenceResearchFilter.evaluate(SignalDirectionEnum.LONG_SETUP, swings, ind_bull_conf, "MACD_HIST", macd_hist_by_ts=hist_map) is True

    # EXP_F1 CombinedStrategyFilter must enforce first_structural_event when enabled
    flt = CombinedStrategyFilter({
        "first_structural_event": True,
        "max_bars_post_breakout": 3,
        "extension_cap_atr": 2.0,
        "pullback_ema21_max_atr": 2.0,
        "one_setup_per_episode": False,
        "suppress_rsi_divergence": False,
    })
    assert flt.evaluate(candle, 50, ind_bear_div, SignalDirectionEnum.LONG_SETUP, [], last_structure_event_idx=None) is False
    assert flt.evaluate(candle, 50, ind_bear_div, SignalDirectionEnum.LONG_SETUP, [], last_structure_event_idx=48) is True


def test_real_dataset_exp_c1_nonzero_mfe_mae_and_no_tail_zero_padding():
    """Verify real 500-bar dataset produces active EXP_C1 traces, true high/low MFE/MAE, and no 0-padded tails."""
    import json
    from pathlib import Path
    from app.forensics.models import ScoreTraceRecord

    data_path = Path("backend/data/processed/BTCUSDT_15m_1787132700000_1787582699999_d02351a2.json")
    raw = json.loads(data_path.read_text(encoding="utf-8"))
    candles = [Candle(**c) for c in (raw["candles"] if isinstance(raw, dict) else raw)]

    base_traces, by_exp = StrategyResearchEngine._execute_causal_pass(candles)
    assert len(base_traces) > 0
    assert len(by_exp["EXP_C1_FIRST_STRUCTURAL_EVENT"]) > 0, "EXP_C1 must track BOS breaks dynamically"
    assert len(by_exp["EXP_B2_DIVERGENCE_MACD"]) < len(base_traces)

    # Trailing signal near dataset end must omit unresolved horizon h=20 instead of padding 0.0
    tail_trace = max(base_traces, key=lambda t: t.candle_index)
    if tail_trace.candle_index + 20 >= len(candles):
        assert 20 not in tail_trace.post_returns

    # True MFE/MAE captures intra-horizon extremes even when close return is smaller
    for t in base_traces:
        if 5 in t.post_mfe and 5 in t.post_mae:
            assert t.post_mfe[5] >= 0.0
            assert t.post_mae[5] <= 0.0
            assert t.post_mae[5] <= t.post_returns[5] <= t.post_mfe[5] + 1e-6

    # StrategyEvaluator uses real post_mfe / post_mae and excludes missing horizon tails
    t_whipsaw = ScoreTraceRecord(
        signal_id="W1", candle_index=0, timestamp=TRAIN_START + 1000, close_price=100.0,
        direction="LONG_SETUP", strength="MODERATE", status="VALID",
        trend_score=60.0, momentum_score=60.0, structure_score=60.0, volume_score=60.0,
        volatility_score=50.0, regime_score=60.0,
        trend_contribution=20.0, momentum_contribution=15.0, structure_contribution=15.0, volume_contribution=10.0,
        raw_score=60.0, regime_modifier=1.0, volatility_modifier=1.0, conflict_penalty=0.0, net_score=60.0,
        pre_returns={5: 0.001},
        post_returns={5: 0.0},  # Close back to flat even though intra-horizon moved +4% / -3%
        post_mfe={5: 0.04},
        post_mae={5: -0.03},
    )
    metrics = StrategyEvaluator.evaluate_partition("TRAIN", TRAIN_START, TRAIN_END, 100, [t_whipsaw])
    assert abs(metrics.mfe_5c_median - 0.04) < 1e-6
    assert abs(metrics.mae_5c_median - (-0.03)) < 1e-6
