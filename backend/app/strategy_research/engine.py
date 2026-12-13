"""
Phase 8 — Strategy Research Engine.
Orchestrates causal execution of baseline and candidate experiments across Train, Validation, and Test.
"""

import time
from typing import List, Dict, Optional, Tuple, Any
import numpy as np

from app.data.schema import Candle, CandleStateEnum, MarketDataQuality, QualityStatusEnum
from app.indicators.engine import IndicatorEngine
from app.indicators.trend import compute_ema, compute_rolling_vwap, compute_adx, compute_supertrend
from app.indicators.momentum import compute_rsi, compute_macd, compute_stoch_rsi, compute_roc
from app.indicators.volatility import compute_atr, compute_bollinger_bands
from app.indicators.volume import compute_volume_sma, compute_relative_volume, compute_obv
from app.indicators.base import (
    safe_float, IndicatorSnapshot, TrendIndicators, MomentumIndicators,
    VolatilityIndicators, VolumeIndicators
)
from app.structure.config import default_structure_config
from app.structure.models import (
    SwingTypeEnum,
    SwingPoint,
    StructureEvent,
    StructureEventTypeEnum,
    BreakQualityEnum,
    MarketStructureSnapshot,
    ZoneStatusEnum,
)
from app.structure.levels import cluster_support_resistance_zones
from app.regime.engine import MarketRegimeEngine
from app.signals.models import SignalDirectionEnum, SignalStatusEnum
from app.signals.engine import MultiFactorSignalEngine
from app.forensics.models import ScoreTraceRecord
from app.strategy_research.config import (
    STRATEGY_BASELINE,
    TRAIN_START, TRAIN_END,
    VAL_START, VAL_END,
    TEST_START, TEST_END,
    EXPERIMENT_DEFINITIONS,
)
from app.strategy_research.models import (
    ExperimentEvaluation,
    PartitionPerformanceMetrics,
    ResearchStatusEnum,
)
from app.strategy_research.experiments import (
    PullbackResearchFilter,
    DivergenceResearchFilter,
    FirstStructuralEventFilter,
    EpisodeCooldownFilter,
    ExtensionResearchFilter,
    CombinedStrategyFilter,
)
from app.strategy_research.evaluation import StrategyEvaluator
from app.strategy_research.selection import StrategySelectionEngine
from app.backtesting.dataset import DatasetManager
from app.core.logging import logger


class StrategyResearchEngine:
    """
    Scientific experiment execution engine. Runs baseline and candidate filters causally.
    """

    @classmethod
    def run_all_experiments(
        cls,
        candles: List[Candle],
        symbol: Optional[str] = None,
        timeframe: Optional[str] = None,
    ) -> Dict[str, ExperimentEvaluation]:
        logger.info(f"StrategyResearchEngine: Running full research battery on {len(candles)} candles...")
        results: Dict[str, ExperimentEvaluation] = {}

        # 1. Precompute Indicator & Market Structure Data causally
        traces_baseline, traces_by_exp = cls._execute_causal_pass(candles, symbol=symbol, timeframe=timeframe)

        # 2. Evaluate Baseline across partitions
        n_total = len(candles)
        c_train = int(sum(1 for c in candles if TRAIN_START <= c.timestamp <= TRAIN_END))
        c_val = int(sum(1 for c in candles if VAL_START <= c.timestamp <= VAL_END))
        c_test = int(sum(1 for c in candles if TEST_START <= c.timestamp <= TEST_END))

        base_train = StrategyEvaluator.evaluate_partition("TRAIN (2024)", TRAIN_START, TRAIN_END, c_train, traces_baseline)
        base_val = StrategyEvaluator.evaluate_partition("VALIDATION (2025 H1)", VAL_START, VAL_END, c_val, traces_baseline)
        base_test = StrategyEvaluator.evaluate_partition("TEST (2025 H2)", TEST_START, TEST_END, c_test, traces_baseline)

        # Save Baseline Evaluation
        results["BASELINE"] = ExperimentEvaluation(
            experiment_id="BASELINE",
            experiment_name="Phase 5 Multi-Factor Baseline (v0.5.0)",
            description="Immutable frozen baseline reference",
            hypothesis="Frozen Phase 5 Multi-Factor Trend & Structure Signal Engine",
            parameters={},
            engine_version="0.5.0",
            dataset_hash=DatasetManager.compute_dataset_hash(candles),
            created_timestamp=int(time.time() * 1000),
            status=ResearchStatusEnum.VALIDATION_FAILED,  # Baseline failed Phase 7 validation
            train_metrics=base_train,
            validation_metrics=base_val,
            test_metrics=base_test,
            promotion_gates=[],
            gates_passed_count=0,
            total_gates_count=10,
            final_decision="BASELINE_REFERENCE",
            decision_rationale="Immutable baseline against which all candidate experiments are evaluated.",
        )

        # 3. Evaluate each experiment (A1 to E2) on TRAIN and VALIDATION
        validation_winners = []

        for exp_id, exp_def in EXPERIMENT_DEFINITIONS.items():
            if exp_id == "EXP_F1_COMBINED_CANDIDATE":
                continue  # Evaluated after A-E

            exp_traces = traces_by_exp.get(exp_id, [])
            e_train = StrategyEvaluator.evaluate_partition("TRAIN (2024)", TRAIN_START, TRAIN_END, c_train, exp_traces)
            e_val = StrategyEvaluator.evaluate_partition("VALIDATION (2025 H1)", VAL_START, VAL_END, c_val, exp_traces)

            # Evaluate against promotion gates on Validation (Test remains None at this stage)
            gates_val, status_val, rationale_val = StrategySelectionEngine.evaluate_gates(
                candidate_val=e_val,
                baseline_val=base_val,
                candidate_test=None,
                baseline_test=None,
            )

            # Open Test evaluation once frozen
            e_test = StrategyEvaluator.evaluate_partition("TEST (2025 H2)", TEST_START, TEST_END, c_test, exp_traces)
            gates_full, status_full, rationale_full = StrategySelectionEngine.evaluate_gates(
                candidate_val=e_val,
                baseline_val=base_val,
                candidate_test=e_test,
                baseline_test=base_test,
            )

            if status_val == ResearchStatusEnum.VALIDATION_PASSED or e_val.h5_median > base_val.h5_median:
                validation_winners.append(exp_id)

            passed_count = sum(1 for g in gates_full if g.passed)

            results[exp_id] = ExperimentEvaluation(
                experiment_id=exp_id,
                experiment_name=exp_def["name"],
                description=exp_def["description"],
                hypothesis=exp_def["hypothesis"],
                parameters=exp_def["parameters"],
                engine_version="0.8.1-research",
                dataset_hash=DatasetManager.compute_dataset_hash(candles),
                created_timestamp=int(time.time() * 1000),
                status=status_full,
                train_metrics=e_train,
                validation_metrics=e_val,
                test_metrics=e_test,
                promotion_gates=gates_full,
                gates_passed_count=passed_count,
                total_gates_count=len(gates_full),
                final_decision=status_full.value,
                decision_rationale=rationale_full,
            )

        # 4. Evaluate Experiment F (Combined Candidate)
        f_def = EXPERIMENT_DEFINITIONS["EXP_F1_COMBINED_CANDIDATE"]
        f_traces = traces_by_exp.get("EXP_F1_COMBINED_CANDIDATE", [])
        f_train = StrategyEvaluator.evaluate_partition("TRAIN (2024)", TRAIN_START, TRAIN_END, c_train, f_traces)
        f_val = StrategyEvaluator.evaluate_partition("VALIDATION (2025 H1)", VAL_START, VAL_END, c_val, f_traces)
        f_test = StrategyEvaluator.evaluate_partition("TEST (2025 H2)", TEST_START, TEST_END, c_test, f_traces)

        f_gates, f_status, f_rationale = StrategySelectionEngine.evaluate_gates(
            candidate_val=f_val,
            baseline_val=base_val,
            candidate_test=f_test,
            baseline_test=base_test,
        )

        f_passed_count = sum(1 for g in f_gates if g.passed)

        results["EXP_F1_COMBINED_CANDIDATE"] = ExperimentEvaluation(
            experiment_id="EXP_F1_COMBINED_CANDIDATE",
            experiment_name=f_def["name"],
            description=f_def["description"],
            hypothesis=f_def["hypothesis"],
            parameters=f_def["parameters"],
            engine_version="0.8.1-research",
            dataset_hash=DatasetManager.compute_dataset_hash(candles),
            created_timestamp=int(time.time() * 1000),
            status=f_status,
            train_metrics=f_train,
            validation_metrics=f_val,
            test_metrics=f_test,
            promotion_gates=f_gates,
            gates_passed_count=f_passed_count,
            total_gates_count=len(f_gates),
            final_decision=f_status.value,
            decision_rationale=f_rationale,
        )

        logger.info("StrategyResearchEngine: Research battery complete.")
        return results

    @classmethod
    def _execute_causal_pass(
        cls,
        candles: List[Candle],
        symbol: Optional[str] = None,
        timeframe: Optional[str] = None,
    ) -> Tuple[List[ScoreTraceRecord], Dict[str, List[ScoreTraceRecord]]]:
        """
        Executes an $O(N)$ single-pass causal evaluation generating baseline traces
        and filtering candidate experiment streams simultaneously.
        """
        candles = [c for c in candles if c.is_closed or c.state == CandleStateEnum.CLOSED]
        n = len(candles)
        if n == 0:
            return [], {exp_id: [] for exp_id in EXPERIMENT_DEFINITIONS}

        raw_symbol = symbol or getattr(candles[0], "symbol", None) or "BTCUSDT"
        raw_timeframe = timeframe or getattr(candles[0], "timeframe", None) or "15m"
        symbol = str(raw_symbol).upper()
        timeframe = str(raw_timeframe)

        timestamps, highs, lows, closes, volumes = IndicatorEngine._extract_arrays(candles)
        atr_arr = compute_atr(highs, lows, closes, 14)

        ema9 = compute_ema(closes, 9)
        ema21 = compute_ema(closes, 21)
        ema50 = compute_ema(closes, 50)
        ema100 = compute_ema(closes, 100)
        ema200 = compute_ema(closes, 200)
        vwap = compute_rolling_vwap(timestamps, highs, lows, closes, volumes, 24)
        adx_arr, pdi_arr, mdi_arr = compute_adx(highs, lows, closes, 14)
        st_arr, st_dir_arr = compute_supertrend(highs, lows, closes, 10, 3.0)
        rsi_arr = compute_rsi(closes, 14)
        macd_arr, macd_sig_arr, macd_hist_arr = compute_macd(closes, 12, 26, 9)
        stoch_k_arr, stoch_d_arr = compute_stoch_rsi(closes, 14, 3, 3)
        roc_arr = compute_roc(closes, 12)
        bbu_arr, bbm_arr, bbl_arr, bbw_arr, bbpb_arr = compute_bollinger_bands(closes, 20, 2.0)
        vol_sma_arr = compute_volume_sma(volumes, 20)
        rvol_arr = compute_relative_volume(volumes, 20)
        obv_arr = compute_obv(closes, volumes)

        macd_hist_by_ts: Dict[int, float] = {
            int(timestamps[idx]): float(macd_hist_arr[idx])
            for idx in range(n)
            if np.isfinite(macd_hist_arr[idx])
        }

        cfg_struct = default_structure_config
        VOL_LOOKBACK = 50
        left, right = cfg_struct.SWING_LEFT, cfg_struct.SWING_RIGHT
        acc_swings: List[SwingPoint] = []
        confirmed_shs: List[SwingPoint] = []
        confirmed_sls: List[SwingPoint] = []
        swing_snap = [0] * n
        sh_snap = [0] * n
        sl_snap = [0] * n

        for i in range(n):
            j = i - right
            if j >= left:
                c_atr_j = float(atr_arr[j]) if not np.isnan(atr_arr[j]) else 0.0
                if (all(highs[j - k] <= highs[j] for k in range(1, left + 1)) and
                        all(highs[j + k] < highs[j] for k in range(1, right + 1))):
                    sp = SwingPoint(
                        id=f"SH_{int(timestamps[j])}", type=SwingTypeEnum.SWING_HIGH,
                        price=float(highs[j]), swing_timestamp=int(timestamps[j]),
                        confirmation_timestamp=int(timestamps[i]),
                        is_confirmed=True, volume=float(volumes[j]),
                        atr_normalized_magnitude=float(highs[j] / c_atr_j) if c_atr_j > 0 else None,
                    )
                    acc_swings.append(sp)
                    confirmed_shs.append(sp)
                if (all(lows[j - k] >= lows[j] for k in range(1, left + 1)) and
                        all(lows[j + k] > lows[j] for k in range(1, right + 1))):
                    sp = SwingPoint(
                        id=f"SL_{int(timestamps[j])}", type=SwingTypeEnum.SWING_LOW,
                        price=float(lows[j]), swing_timestamp=int(timestamps[j]),
                        confirmation_timestamp=int(timestamps[i]),
                        is_confirmed=True, volume=float(volumes[j]),
                        atr_normalized_magnitude=float(lows[j] / c_atr_j) if c_atr_j > 0 else None,
                    )
                    acc_swings.append(sp)
                    confirmed_sls.append(sp)
            swing_snap[i] = len(acc_swings)
            sh_snap[i] = len(confirmed_shs)
            sl_snap[i] = len(confirmed_sls)

        traces_baseline: List[ScoreTraceRecord] = []
        traces_by_exp: Dict[str, List[ScoreTraceRecord]] = {exp_id: [] for exp_id in EXPERIMENT_DEFINITIONS}

        # Initialize candidate filter objects & causal structural event state
        episode_filter_d1 = EpisodeCooldownFilter()
        combined_filter_f1 = CombinedStrategyFilter(EXPERIMENT_DEFINITIONS["EXP_F1_COMBINED_CANDIDATE"]["parameters"])

        horizons = [1, 3, 5, 10, 20]
        last_struct_event_idx: Optional[int] = None
        last_struct_event_label: str = "NO_RECENT_EVENT"
        broken_bos_ids: set[str] = set()
        recent_bos_events: List[StructureEvent] = []

        for i in range(n):
            ts_i = int(timestamps[i])
            cur_atr = float(atr_arr[i]) if not np.isnan(atr_arr[i]) else 0.0
            close = float(closes[i])

            # Track confirmed causal BOS events across ALL bars so last_struct_event_idx is live
            n_sh_cur = sh_snap[i]
            n_sl_cur = sl_snap[i]
            avail_shs = [s for s in confirmed_shs[:n_sh_cur] if s.id not in broken_bos_ids]
            avail_sls = [s for s in confirmed_sls[:n_sl_cur] if s.id not in broken_bos_ids]

            if avail_shs:
                latest_sh = avail_shs[-1]
                if close > latest_sh.price:
                    broken_bos_ids.add(latest_sh.id)
                    for s in avail_shs:
                        if s.price <= latest_sh.price:
                            broken_bos_ids.add(s.id)
                    last_struct_event_idx = i
                    last_struct_event_label = StructureEventTypeEnum.BULLISH_BOS.value
                    recent_bos_events.append(
                        StructureEvent(
                            event_id=f"BOS_BULL_{latest_sh.id}_{ts_i}",
                            event_type=StructureEventTypeEnum.BULLISH_BOS,
                            broken_swing_id=latest_sh.id,
                            broken_level=latest_sh.price,
                            break_timestamp=ts_i,
                            confirmation_timestamp=int(candles[i].close_time or ts_i),
                            close_price=close,
                            break_distance=float(close - latest_sh.price),
                            atr_normalized_distance=float((close - latest_sh.price) / cur_atr) if cur_atr > 0 else 0.0,
                            volume_ratio=float(rvol_arr[i]) if np.isfinite(rvol_arr[i]) else 1.0,
                            candle_body_ratio=float(abs(close - candles[i].open) / max(1e-8, highs[i] - lows[i])),
                            break_quality=BreakQualityEnum.NORMAL_BREAK,
                            is_confirmed=True,
                        )
                    )

            if avail_sls:
                latest_sl = avail_sls[-1]
                if close < latest_sl.price:
                    broken_bos_ids.add(latest_sl.id)
                    for s in avail_sls:
                        if s.price >= latest_sl.price:
                            broken_bos_ids.add(s.id)
                    last_struct_event_idx = i
                    last_struct_event_label = StructureEventTypeEnum.BEARISH_BOS.value
                    recent_bos_events.append(
                        StructureEvent(
                            event_id=f"BOS_BEAR_{latest_sl.id}_{ts_i}",
                            event_type=StructureEventTypeEnum.BEARISH_BOS,
                            broken_swing_id=latest_sl.id,
                            broken_level=latest_sl.price,
                            break_timestamp=ts_i,
                            confirmation_timestamp=int(candles[i].close_time or ts_i),
                            close_price=close,
                            break_distance=float(latest_sl.price - close),
                            atr_normalized_distance=float((latest_sl.price - close) / cur_atr) if cur_atr > 0 else 0.0,
                            volume_ratio=float(rvol_arr[i]) if np.isfinite(rvol_arr[i]) else 1.0,
                            candle_body_ratio=float(abs(close - candles[i].open) / max(1e-8, highs[i] - lows[i])),
                            break_quality=BreakQualityEnum.NORMAL_BREAK,
                            is_confirmed=True,
                        )
                    )

            if i < 200 - 1:
                continue

            vsma = float(vol_sma_arr[i]) if not np.isnan(vol_sma_arr[i]) and vol_sma_arr[i] > 0 else float(volumes[i] or 1.0)
            cur_atr_safe = cur_atr if cur_atr > 0 else 1.0

            indicators = IndicatorSnapshot(
                symbol=symbol, timeframe=timeframe,
                timestamp=int(candles[i].close_time if candles[i].close_time else ts_i),
                is_confirmed=True,
                trend=TrendIndicators(
                    ema_9=safe_float(ema9[i]), ema_21=safe_float(ema21[i]), ema_50=safe_float(ema50[i]),
                    ema_100=safe_float(ema100[i]), ema_200=safe_float(ema200[i]),
                    vwap=safe_float(vwap[i]), adx=safe_float(adx_arr[i]),
                    plus_di=safe_float(pdi_arr[i]), minus_di=safe_float(mdi_arr[i]),
                    supertrend=safe_float(st_arr[i]),
                    supertrend_direction=int(st_dir_arr[i]) if not np.isnan(st_dir_arr[i]) else None,
                ),
                momentum=MomentumIndicators(
                    rsi=safe_float(rsi_arr[i]), macd=safe_float(macd_arr[i]),
                    macd_signal=safe_float(macd_sig_arr[i]), macd_histogram=safe_float(macd_hist_arr[i]),
                    stoch_rsi_k=safe_float(stoch_k_arr[i]), stoch_rsi_d=safe_float(stoch_d_arr[i]),
                    roc=safe_float(roc_arr[i]),
                ),
                volatility=VolatilityIndicators(
                    atr=safe_float(cur_atr), bb_upper=safe_float(bbu_arr[i]), bb_middle=safe_float(bbm_arr[i]),
                    bb_lower=safe_float(bbl_arr[i]), bb_bandwidth=safe_float(bbw_arr[i]),
                    bb_percent_b=safe_float(bbpb_arr[i]),
                ),
                volume=VolumeIndicators(
                    volume_sma=safe_float(vsma), relative_volume=safe_float(rvol_arr[i]),
                    obv=safe_float(obv_arr[i]),
                ),
            )

            num_sw = swing_snap[i]
            n_sh = sh_snap[i]
            n_sl = sl_snap[i]
            active_sh = confirmed_shs[n_sh - 1] if n_sh > 0 else None
            active_sl = confirmed_sls[n_sl - 1] if n_sl > 0 else None

            if n_sh >= 2 and n_sl >= 2:
                p_sh, c_sh = confirmed_shs[n_sh - 2], confirmed_shs[n_sh - 1]
                p_sl, c_sl = confirmed_sls[n_sl - 2], confirmed_sls[n_sl - 1]
                if c_sh.price > p_sh.price and c_sl.price > p_sl.price:
                    direction = "BULLISH"
                elif c_sh.price < p_sh.price and c_sl.price < p_sl.price:
                    direction = "BEARISH"
                else:
                    direction = "RANGE"
            else:
                direction = "UNKNOWN"

            recent_swings = acc_swings[max(0, num_sw - 50):num_sw]
            sup_zones, res_zones = cluster_support_resistance_zones([candles[i]], recent_swings, cur_atr_safe, cfg_struct)

            structure = MarketStructureSnapshot(
                symbol=symbol, timeframe=timeframe, timestamp=ts_i,
                is_confirmed=True, structure_direction=direction,
                active_structural_high=active_sh, active_structural_low=active_sl,
                confirmed_swings=recent_swings, developing_swings=[],
                bos_events=recent_bos_events[-10:], choch_events=[],
                support_zones=sup_zones, resistance_zones=res_zones,
                structure_engine_version=cfg_struct.structure_engine_version,
                structure_config_version=cfg_struct.structure_config_version,
            )

            regime_start = max(0, i - (VOL_LOOKBACK + 14) + 1)
            regime = MarketRegimeEngine.classify(
                candles=candles[regime_start:i + 1], indicators=indicators,
                structure_state=structure.structure_direction, is_confirmed=True,
            )

            quality = MarketDataQuality(
                symbol=symbol, timeframe=timeframe,
                status=QualityStatusEnum.HEALTHY, latest_timestamp=ts_i,
                candle_count=i + 1, duplicate_count=0, gap_count=0, invalid_count=0,
                stale=False, validation_messages=[],
            )

            sig = MultiFactorSignalEngine.calculate_signal(
                candles=[candles[i]], indicators=indicators,
                regime=regime, structure=structure, quality=quality, is_confirmed=True,
            )

            if sig.direction in [SignalDirectionEnum.LONG_SETUP, SignalDirectionEnum.SHORT_SETUP] and sig.status == SignalStatusEnum.VALID:
                is_long = (sig.direction == SignalDirectionEnum.LONG_SETUP)

                pre_ret = {
                    h: round(float((close - closes[i - h]) / closes[i - h]), 6)
                    for h in horizons
                    if i - h >= 0 and closes[i - h] > 0
                }
                post_ret: Dict[int, float] = {}
                post_mfe: Dict[int, float] = {}
                post_mae: Dict[int, float] = {}
                if close > 0:
                    for h in horizons:
                        if i + h < n:
                            ret_val = ((closes[i + h] - close) / close) if is_long else ((close - closes[i + h]) / close)
                            post_ret[h] = round(float(ret_val), 6)
                            win_hi = float(np.max(highs[i + 1 : i + h + 1]))
                            win_lo = float(np.min(lows[i + 1 : i + h + 1]))
                            if is_long:
                                mfe_val = max(0.0, (win_hi - close) / close)
                                mae_val = min(0.0, (win_lo - close) / close)
                            else:
                                mfe_val = max(0.0, (close - win_lo) / close)
                                mae_val = min(0.0, (close - win_hi) / close)
                            post_mfe[h] = round(float(mfe_val), 6)
                            post_mae[h] = round(float(mae_val), 6)

                nearest_res_dist = (
                    round(float((res_zones[0].price_low - close) / cur_atr), 4)
                    if res_zones and cur_atr > 0
                    else None
                )
                nearest_sup_dist = (
                    round(float((close - sup_zones[0].price_high) / cur_atr), 4)
                    if sup_zones and cur_atr > 0
                    else None
                )
                event_label = (
                    last_struct_event_label
                    if last_struct_event_idx is not None and (i - last_struct_event_idx) <= 5
                    else "NO_RECENT_EVENT"
                )

                trace = ScoreTraceRecord(
                    signal_id=f"{symbol}_{timeframe}_{ts_i}_{sig.direction.value}",
                    candle_index=i,
                    timestamp=ts_i,
                    close_price=close,
                    direction=sig.direction.value,
                    strength=sig.strength.value,
                    status=sig.status.value,
                    trend_score=sig.evidence_groups["TREND"].score,
                    momentum_score=sig.evidence_groups["MOMENTUM"].score,
                    structure_score=sig.evidence_groups["STRUCTURE"].score,
                    volume_score=sig.evidence_groups["VOLUME"].score,
                    volatility_score=sig.evidence_groups.get("VOLATILITY", sig.evidence_groups["TREND"]).score,
                    regime_score=sig.evidence_groups.get("REGIME", sig.evidence_groups["TREND"]).score,
                    trend_contribution=sig.evidence_groups["TREND"].weighted_contribution,
                    momentum_contribution=sig.evidence_groups["MOMENTUM"].weighted_contribution,
                    structure_contribution=sig.evidence_groups["STRUCTURE"].weighted_contribution,
                    volume_contribution=sig.evidence_groups["VOLUME"].weighted_contribution,
                    raw_score=sig.score_trace.base_directional_score,
                    regime_modifier=sig.score_trace.regime_modifier,
                    volatility_modifier=sig.score_trace.volatility_modifier,
                    conflict_penalty=sig.score_trace.total_conflict_penalty,
                    net_score=sig.score,
                    pre_returns=pre_ret,
                    post_returns=post_ret,
                    post_mfe=post_mfe,
                    post_mae=post_mae,
                    regime_at_signal=regime.overall_regime.value if hasattr(regime.overall_regime, "value") else str(regime.overall_regime),
                    structure_at_signal=structure.structure_direction,
                    volatility_at_signal=regime.volatility_state.value if hasattr(regime.volatility_state, "value") else str(regime.volatility_state),
                    nearest_res_distance_atr=nearest_res_dist,
                    nearest_sup_distance_atr=nearest_sup_dist,
                    recent_structural_event=event_label,
                    conflicts_present=[c.conflict_id for c in sig.conflicts],
                )

                traces_baseline.append(trace)

                # Experiment A1: Pullback to 21 EMA
                if PullbackResearchFilter.evaluate(candles[i], indicators, sig.direction, "EMA_21", 0.75):
                    traces_by_exp["EXP_A1_PULLBACK_EMA21"].append(trace)

                # Experiment A2: Pullback to VWAP
                if PullbackResearchFilter.evaluate(candles[i], indicators, sig.direction, "VWAP", 0.75):
                    traces_by_exp["EXP_A2_PULLBACK_VWAP"].append(trace)

                # Experiment B1: RSI Divergence check
                if DivergenceResearchFilter.evaluate(sig.direction, recent_swings, indicators, "RSI_14"):
                    traces_by_exp["EXP_B1_DIVERGENCE_RSI"].append(trace)

                # Experiment B2: MACD Histogram Divergence check
                if DivergenceResearchFilter.evaluate(
                    sig.direction, recent_swings, indicators, "MACD_HIST", macd_hist_by_ts=macd_hist_by_ts
                ):
                    traces_by_exp["EXP_B2_DIVERGENCE_MACD"].append(trace)

                # Experiment C1: First Structural Event
                if FirstStructuralEventFilter.evaluate(i, last_struct_event_idx, 3):
                    traces_by_exp["EXP_C1_FIRST_STRUCTURAL_EVENT"].append(trace)

                # Experiment D1: Episode Cooldown Filter
                if episode_filter_d1.evaluate(sig.direction.value):
                    traces_by_exp["EXP_D1_EPISODE_COOLDOWN"].append(trace)

                # Experiment E1: Extension Cap (21 EMA <= 1.5 ATR)
                if ExtensionResearchFilter.evaluate(candles[i], indicators, "EMA21_DISTANCE_ATR", 1.5):
                    traces_by_exp["EXP_E1_EXTENSION_FILTER_EMA21"].append(trace)

                # Experiment E2: Extension Cap (VWAP <= 1.75 ATR)
                if ExtensionResearchFilter.evaluate(candles[i], indicators, "VWAP_DISTANCE_ATR", 1.75):
                    traces_by_exp["EXP_E2_EXTENSION_FILTER_VWAP"].append(trace)

                # Experiment F1: Combined Candidate Filter
                if combined_filter_f1.evaluate(candles[i], i, indicators, sig.direction, recent_swings, last_struct_event_idx):
                    traces_by_exp["EXP_F1_COMBINED_CANDIDATE"].append(trace)

        return traces_baseline, traces_by_exp
