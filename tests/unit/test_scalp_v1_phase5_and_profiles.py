"""
Regression tests for Task 14A-5 (SCALP V1 Phase 5 Integration) & Task 14A-6 (Profile HTF Alignment).
"""
import pytest
from app.api.v1.endpoints.scalp import get_scalp_signal
from app.data.schema import CandleStateEnum
from app.indicators.engine import IndicatorEngine
from app.profiles.config import SCALP_1M_CONFIG
from app.profiles.context import MultiTimeframeContextBuilder
from app.profiles.engine import TradingProfileEngine
from app.profiles.models import MultiTimeframeContext, ProfileStateEnum
from app.regime.engine import MarketRegimeEngine
from app.regime.models import (
    DirectionEnum,
    MarketRegimeSnapshot,
    MomentumStateEnum,
    OverallRegimeEnum,
    StructureStateEnum,
    TrendStrengthEnum,
    VolatilityStateEnum,
    VolumeStateEnum,
)
from app.scalp.engine import ScalpStrategyEngine
from app.signals.models import (
    EvidenceGroupScore,
    ResearchSignal,
    ScoreTrace,
    SignalDirectionEnum,
    SignalStatusEnum,
    SignalStrengthEnum,
)
from app.structure.engine import MarketStructureEngine
from app.trade_decision.engine import TradeDecisionEngine
from app.trade_decision.models import (
    AuditCheckItem,
    AuditCheckStatusEnum,
    ConfidenceGradeEnum,
    DecisionAuditTrace,
    DecisionContext,
    DecisionStatusEnum,
    RiskRewardSummary,
    TradeDecisionEnum,
    TradePlan,
    TradePlanState,
)
from tests.unit.test_signal_engine import create_clear_bullish_swings


class _MockMarketProvider:
    def __init__(self, candles_1m, candles_5m=None, candles_15m=None):
        self._data = {
            "1m": candles_1m,
            "5m": candles_5m or [],
            "15m": candles_15m or [],
        }

    async def get_historical_klines(self, symbol: str, timeframe: str, limit: int = 500):
        return self._data.get(timeframe, [])[-limit:]


@pytest.mark.asyncio
async def test_scalp_v1_endpoint_surfaces_genuine_phase5_direction():
    candles = create_clear_bullish_swings(10)
    provider = _MockMarketProvider(candles_1m=candles)

    res = await get_scalp_signal(symbol="BTCUSDT", include_preview=False, provider=provider)
    assert res.confirmed_signal.phase5_research_direction == "LONG_SETUP"

    # Verify V1 core direction & score remain invariant to phase5_direction display context
    direct = ScalpStrategyEngine.evaluate(
        candles_1m=candles,
        candles_5m=[],
        candles_15m=[],
        symbol="BTCUSDT",
        phase5_direction="NEUTRAL",
        is_preview=False,
    )
    assert res.confirmed_signal.direction == direct.direction
    assert res.confirmed_signal.score_breakdown.net_score == direct.score_breakdown.net_score
    assert res.confirmed_signal.score_breakdown.normalised_score == direct.score_breakdown.normalised_score


def _make_stub_signal(direction: SignalDirectionEnum, timeframe: str = "5m") -> ResearchSignal:
    score_val = 50.0 if direction == SignalDirectionEnum.LONG_SETUP else -50.0
    empty_group = EvidenceGroupScore(
        group_name="TREND",
        score=score_val,
        weight=0.30,
        weighted_contribution=15.0 if direction == SignalDirectionEnum.LONG_SETUP else -15.0,
        state="BULLISH" if direction == SignalDirectionEnum.LONG_SETUP else "BEARISH",
    )
    trace = ScoreTrace(
        trend_score=score_val,
        momentum_score=score_val,
        structure_score=score_val,
        volume_score=score_val,
        base_directional_score=score_val,
        regime_modifier=1.0,
        volatility_modifier=1.0,
        context_adjusted_score=score_val,
        total_conflict_penalty=0.0,
        net_score=score_val,
    )
    return ResearchSignal(
        symbol="BTCUSDT",
        timeframe=timeframe,
        timestamp=1_700_000_000_000,
        is_confirmed=True,
        candle_state=CandleStateEnum.CLOSED,
        direction=direction,
        strength=SignalStrengthEnum.MODERATE,
        score=score_val,
        status=SignalStatusEnum.VALID,
        evidence_groups={"TREND": empty_group},
        score_trace=trace,
        data_quality_status="HEALTHY",
    )


def _make_stub_regime(direction: DirectionEnum, timeframe: str = "5m") -> MarketRegimeSnapshot:
    is_bull = direction == DirectionEnum.BULLISH
    return MarketRegimeSnapshot(
        symbol="BTCUSDT",
        timeframe=timeframe,
        timestamp=1_700_000_000_000,
        is_confirmed=True,
        direction=direction,
        trend_strength=TrendStrengthEnum.MODERATE,
        volatility_state=VolatilityStateEnum.NORMAL,
        momentum_state=MomentumStateEnum.NEUTRAL,
        volume_state=VolumeStateEnum.NORMAL,
        structure_state=StructureStateEnum.BULLISH if is_bull else StructureStateEnum.BEARISH,
        overall_regime=OverallRegimeEnum.TRENDING_BULLISH if is_bull else OverallRegimeEnum.TRENDING_BEARISH,
        evidence_strength=70.0,
    )


def _make_stub_trade_plan(decision: TradeDecisionEnum) -> TradePlan:
    pass_item = AuditCheckItem(check_name="stub", status=AuditCheckStatusEnum.PASS, reason="ok")
    trace = DecisionAuditTrace(
        data_quality_check=pass_item,
        signal_check=pass_item,
        strategy_filter_check=pass_item,
        regime_check=pass_item,
        structure_check=pass_item,
        sr_clearance_check=pass_item,
        entry_check=pass_item,
        stop_check=pass_item,
        target_check=pass_item,
        risk_reward_check=pass_item,
        confidence_check=pass_item,
        final_decision=pass_item,
    )
    return TradePlan(
        decision=decision,
        direction="LONG" if decision == TradeDecisionEnum.BUY else "SHORT",
        state=TradePlanState.ENTRY_ZONE_ACTIVE,
        status=DecisionStatusEnum.VALID,
        decision_alignment_score=75.0,
        confidence_grade=ConfidenceGradeEnum.HIGH,
        symbol="BTCUSDT",
        timeframe="1m",
        decision_candle_open_time=1_700_000_000_000,
        decision_candle_close_time=1_700_000_059_999,
        calculated_at=1_700_000_060_000,
        market_data_last_updated_at=1_700_000_060_000,
        created_at=1_700_000_060_000,
        valid_until=1_700_000_720_000,
        max_valid_candles=12,
        bars_since_creation=0,
        is_confirmed=True,
        risk_reward=RiskRewardSummary(
            tp1_rr=1.5,
            tp2_rr=2.5,
            tp3_rr=3.5,
            risk_distance=100.0,
            is_acceptable=True,
            rejection_reason=None,
        ),
        context=DecisionContext(
            signal_score=65.0,
            regime="TRENDING_BULLISH",
            trend_strength="MODERATE",
            structure="BULLISH",
            volatility="NORMAL",
            momentum="POSITIVE",
            volume="NORMAL",
        ),
        audit_trace=trace,
    )


def test_profile_htf_alignment_flags_opposing_signals_and_regimes(monkeypatch):
    candles = create_clear_bullish_swings(8)
    ind_1m = IndicatorEngine.calculate_snapshot(candles, "BTCUSDT", "1m", is_confirmed=True)
    struct_1m = MarketStructureEngine.evaluate(candles, indicators=ind_1m, is_confirmed=True)
    reg_1m = MarketRegimeEngine.classify(candles, ind_1m, structure_state=struct_1m.structure_direction, is_confirmed=True)

    opposing_ctx = MultiTimeframeContext(
        symbol="BTCUSDT",
        primary_timeframe="1m",
        analytical_timestamp=candles[-1].timestamp,
        primary_candle=candles[-1],
        context_timeframes=["5m", "15m"],
        context_indicators={"1m": ind_1m},
        context_structures={"1m": struct_1m},
        context_regimes={
            "1m": reg_1m,
            "5m": _make_stub_regime(DirectionEnum.BEARISH, "5m"),
            "15m": _make_stub_regime(DirectionEnum.BULLISH, "15m"),
        },
        context_signals={
            "1m": _make_stub_signal(SignalDirectionEnum.LONG_SETUP, "1m"),
            "5m": _make_stub_signal(SignalDirectionEnum.SHORT_SETUP, "5m"),
            "15m": _make_stub_signal(SignalDirectionEnum.LONG_SETUP, "15m"),
        },
        is_causally_valid=True,
        validation_messages=[],
    )

    monkeypatch.setattr(MultiTimeframeContextBuilder, "build_context", classmethod(lambda cls, **kw: opposing_ctx))
    monkeypatch.setattr(
        TradeDecisionEngine,
        "calculate_decision",
        classmethod(lambda cls, **kw: _make_stub_trade_plan(TradeDecisionEnum.BUY)),
    )

    res = TradingProfileEngine.evaluate_profile(
        symbol="BTCUSDT",
        profile_config=SCALP_1M_CONFIG,
        primary_candles=candles,
        context_candles_map={"5m": candles, "15m": candles},
    )

    assert res.context_confirmed["5m"] is False
    assert res.context_confirmed["15m"] is True
    assert res.profile_state == ProfileStateEnum.WATCH
    assert any("5m" in r and "opposes" in r for r in res.reasons)

    # Symmetrical SELL vs LONG_SETUP on 15m
    monkeypatch.setattr(
        TradeDecisionEngine,
        "calculate_decision",
        classmethod(lambda cls, **kw: _make_stub_trade_plan(TradeDecisionEnum.SELL)),
    )
    res_sell = TradingProfileEngine.evaluate_profile(
        symbol="BTCUSDT",
        profile_config=SCALP_1M_CONFIG,
        primary_candles=candles,
        context_candles_map={"5m": candles, "15m": candles},
    )
    assert res_sell.context_confirmed["5m"] is True
    assert res_sell.context_confirmed["15m"] is False
    assert res_sell.profile_state == ProfileStateEnum.WATCH
