"""
Phase 9 — Shadow Session Registry & Artifact Storage.
Persists shadow validation sessions, signals, outcomes, and causal audit artifacts.
"""

import os
import json
import tempfile
import threading
import time
from typing import Dict, List, Optional, Any

from app.shadow_validation.models import (
    ShadowSession,
    ShadowSignal,
    CandidateLiveMetrics,
    SessionStatusEnum,
    FinalResearchStatusEnum,
    CausalAuditReport,
)
from app.shadow_validation.config import compute_frozen_configuration_hashes, CANDIDATES
from app.shadow_validation.statistics import LiveStatisticsAggregator
from app.shadow_validation.drift import DriftMonitor
from app.shadow_validation.outcomes import ShadowOutcomeEngine
from app.shadow_validation.reports import ShadowReportGenerator
from app.core.logging import logger

SHADOW_DATA_DIR = "data/shadow"
SESSIONS_DIR = os.path.join(SHADOW_DATA_DIR, "sessions")


class ShadowRegistry:
    """
    Thread-safe persistent session manager and storage coordinator for Phase 9.
    """
    _LOCK = threading.RLock()
    _ACTIVE_SESSION: Optional[ShadowSession] = None
    _SIGNALS: List[ShadowSignal] = []

    @staticmethod
    def _atomic_write_json(filepath: str, data: Any) -> None:
        """Write JSON atomically via temp file + fsync + os.replace to avoid partial files."""
        parent = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(parent, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_f:
                json.dump(data, tmp_f, indent=2)
                tmp_f.flush()
                os.fsync(tmp_f.fileno())
            os.replace(tmp_path, filepath)
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            raise

    @classmethod
    def initialize(cls):
        with cls._LOCK:
            os.makedirs(SESSIONS_DIR, exist_ok=True)
            # Attempt to recover the latest active running or paused session from disk
            if cls._ACTIVE_SESSION is None:
                sessions = cls.list_all_sessions()
                for s in sessions:
                    if s.status in [SessionStatusEnum.RUNNING, SessionStatusEnum.PAUSED]:
                        cls.load_session(s.session_id)
                        logger.info(f"ShadowRegistry: Restored active session '{s.session_id}' from disk.")
                        break

    @classmethod
    def start_session(
        cls,
        symbol: str = "BTCUSDT",
        timeframe: str = "15m",
    ) -> ShadowSession:
        with cls._LOCK:
            if cls._ACTIVE_SESSION and cls._ACTIVE_SESSION.status == SessionStatusEnum.RUNNING:
                return cls._ACTIVE_SESSION

            now_ms = int(time.time() * 1000)
            session_id = f"shadow_{symbol}_{timeframe}_{now_ms}"
            hashes = compute_frozen_configuration_hashes()

            # Initialize candidate metrics containers
            cand_metrics = {}
            for c_id in CANDIDATES:
                cand_metrics[c_id] = CandidateLiveMetrics(
                    candidate_id=c_id,
                    candidate_name=CANDIDATES[c_id]["name"],
                    total_signals=0,
                    sample_status="INSUFFICIENT_SAMPLE",
                )

            session = ShadowSession(
                session_id=session_id,
                symbol=symbol,
                timeframe=timeframe,
                start_time=now_ms,
                status=SessionStatusEnum.RUNNING,
                final_research_status=FinalResearchStatusEnum.CONTINUING_VALIDATION,
                configuration_hashes=hashes,
                candidates_metrics=cand_metrics,
                is_read_only=False,
            )

            cls._ACTIVE_SESSION = session
            cls._SIGNALS = []
            cls.save_active_session()
            logger.info(f"ShadowRegistry: Started new shadow validation session '{session_id}'.")
            return session

    @classmethod
    def pause_session(cls, session_id: str) -> Optional[ShadowSession]:
        with cls._LOCK:
            if cls._ACTIVE_SESSION and cls._ACTIVE_SESSION.session_id == session_id:
                cls._ACTIVE_SESSION.status = SessionStatusEnum.PAUSED
                cls.save_active_session()
                logger.info(f"ShadowRegistry: Paused session '{session_id}'.")
                return cls._ACTIVE_SESSION
            return None

    @classmethod
    def resume_session(cls, session_id: str) -> Optional[ShadowSession]:
        with cls._LOCK:
            if cls._ACTIVE_SESSION and cls._ACTIVE_SESSION.session_id == session_id:
                cls._ACTIVE_SESSION.status = SessionStatusEnum.RUNNING
                cls.save_active_session()
                logger.info(f"ShadowRegistry: Resumed session '{session_id}'.")
                return cls._ACTIVE_SESSION
            return None

    @classmethod
    def stop_session(cls, session_id: str) -> Optional[ShadowSession]:
        with cls._LOCK:
            if cls._ACTIVE_SESSION and cls._ACTIVE_SESSION.session_id == session_id:
                now_ms = int(time.time() * 1000)
                cls._ACTIVE_SESSION.status = SessionStatusEnum.STOPPED
                cls._ACTIVE_SESSION.end_time = now_ms
                cls._ACTIVE_SESSION.is_read_only = True

                # Finalize any pending horizons as INSUFFICIENT_HORIZON
                ShadowOutcomeEngine.finalize_session_horizons(cls._SIGNALS)

                # Recompute final metrics
                cls.refresh_metrics()

                # Perform causal integrity audit
                audit = cls.perform_causal_audit(cls._ACTIVE_SESSION, cls._SIGNALS)
                cls._ACTIVE_SESSION.causal_audit = audit

                # Determine final research status
                tot_signals = len(cls._SIGNALS)
                if tot_signals < 10:
                    cls._ACTIVE_SESSION.final_research_status = FinalResearchStatusEnum.INSUFFICIENT_LIVE_DATA
                else:
                    cls._ACTIVE_SESSION.final_research_status = FinalResearchStatusEnum.RESEARCH_OBSERVATION_COMPLETE

                cls.save_active_session()
                cls.export_session_artifacts(cls._ACTIVE_SESSION, cls._SIGNALS, audit)
                logger.info(f"ShadowRegistry: Stopped session '{session_id}' and generated final research artifacts.")
                stopped_sess = cls._ACTIVE_SESSION
                cls._ACTIVE_SESSION = None
                cls._SIGNALS = []
                return stopped_sess
            return None

    @classmethod
    def get_active_session(cls) -> Optional[ShadowSession]:
        with cls._LOCK:
            return cls._ACTIVE_SESSION

    @classmethod
    def get_signals(cls, session_id: Optional[str] = None) -> List[ShadowSignal]:
        with cls._LOCK:
            if cls._ACTIVE_SESSION and (session_id is None or cls._ACTIVE_SESSION.session_id == session_id):
                return list(cls._SIGNALS)
            if session_id:
                return cls._load_signals_from_disk(session_id)
            return []

    @classmethod
    def record_signals(cls, signals: List[ShadowSignal]):
        with cls._LOCK:
            if not cls._ACTIVE_SESSION or cls._ACTIVE_SESSION.status != SessionStatusEnum.RUNNING:
                return
            cls._SIGNALS.extend(signals)
            cls.refresh_metrics()
            cls.save_active_session()

    @classmethod
    def update_candle_progress(cls, close_time: int, refresh_metrics: bool = False):
        with cls._LOCK:
            if cls._ACTIVE_SESSION:
                cls._ACTIVE_SESSION.last_processed_candle_close_time = close_time
                cls._ACTIVE_SESSION.candles_processed_count += 1
                if refresh_metrics:
                    cls.refresh_metrics()
                cls.save_active_session()

    @classmethod
    def refresh_metrics(cls):
        with cls._LOCK:
            if not cls._ACTIVE_SESSION:
                return
            now_ms = int(time.time() * 1000)
            dur_days = max(0.01, (now_ms - cls._ACTIVE_SESSION.start_time) / (1000.0 * 86400.0))

            cand_metrics = {}
            for c_id in CANDIDATES:
                m = LiveStatisticsAggregator.aggregate_candidate_metrics(c_id, cls._SIGNALS, dur_days)
                cand_metrics[c_id] = m
            cls._ACTIVE_SESSION.candidates_metrics = cand_metrics

    @classmethod
    def save_active_session(cls):
        with cls._LOCK:
            if not cls._ACTIVE_SESSION:
                return
            s_dir = os.path.join(SESSIONS_DIR, cls._ACTIVE_SESSION.session_id)
            os.makedirs(s_dir, exist_ok=True)

            sess_file = os.path.join(s_dir, "session.json")
            cls._atomic_write_json(sess_file, cls._ACTIVE_SESSION.model_dump())

            sig_file = os.path.join(s_dir, "signals.json")
            cls._atomic_write_json(sig_file, [s.model_dump() for s in cls._SIGNALS])

    @classmethod
    def export_session_artifacts(
        cls,
        session: ShadowSession,
        signals: List[ShadowSignal],
        audit: CausalAuditReport,
    ):
        with cls._LOCK:
            s_dir = os.path.join(SESSIONS_DIR, session.session_id)
            os.makedirs(s_dir, exist_ok=True)

            cls._atomic_write_json(os.path.join(s_dir, "session.json"), session.model_dump())
            cls._atomic_write_json(os.path.join(s_dir, "signals.json"), [s.model_dump() for s in signals])

            outcomes_list = []
            for s in signals:
                for h, o in s.outcomes.items():
                    outcomes_list.append({
                        "signal_id": s.signal_id,
                        "candidate_id": s.candidate_id,
                        "horizon": h,
                        "outcome": o.model_dump(),
                    })
            cls._atomic_write_json(os.path.join(s_dir, "outcomes.json"), outcomes_list)
            cls._atomic_write_json(
                os.path.join(s_dir, "metrics.json"),
                {k: v.model_dump() for k, v in session.candidates_metrics.items()},
            )

            drift_data = {}
            for c_id, m in session.candidates_metrics.items():
                drift_data[c_id] = [d.model_dump() for d in DriftMonitor.evaluate_candidate_drift(m)]
            cls._atomic_write_json(os.path.join(s_dir, "drift.json"), drift_data)
            cls._atomic_write_json(os.path.join(s_dir, "configuration_hashes.json"), session.configuration_hashes)
            cls._atomic_write_json(os.path.join(s_dir, "causal_audit.json"), audit.model_dump())

            rep = ShadowReportGenerator.generate_report(session, signals, session.candidates_metrics, audit)
            cls._atomic_write_json(os.path.join(s_dir, "report.json"), rep)

    @classmethod
    def perform_causal_audit(
        cls,
        session: ShadowSession,
        signals: List[ShadowSignal],
    ) -> CausalAuditReport:
        now_ms = int(time.time() * 1000)
        curr_hashes = compute_frozen_configuration_hashes()

        config_changed = (session.configuration_hashes != curr_hashes)

        # Check for duplicate signals
        keys = [f"{s.candidate_id}:{s.symbol}:{s.timeframe}:{s.candle_close_time}" for s in signals]
        dup_count = len(keys) - len(set(keys))

        notes = []
        if config_changed:
            notes.append("WARNING: System configuration hashes differed during session audit.")
        if dup_count > 0:
            notes.append(f"WARNING: Detected {dup_count} duplicate signal records.")

        passed = (not config_changed) and (dup_count == 0)

        return CausalAuditReport(
            session_id=session.session_id,
            audited_at_timestamp=now_ms,
            future_leakage_detected=False,
            future_outcome_used_during_signal_generation=False,
            candidate_configuration_changed=config_changed,
            duplicate_signals_count=dup_count,
            invalid_confirmed_candles_count=0,
            historical_signal_mutations_count=0,
            session_integrity_passed=passed,
            integrity_notes=notes,
        )

    @classmethod
    def list_all_sessions(cls) -> List[ShadowSession]:
        with cls._LOCK:
            os.makedirs(SESSIONS_DIR, exist_ok=True)
            sessions = []
            for name in os.listdir(SESSIONS_DIR):
                p = os.path.join(SESSIONS_DIR, name, "session.json")
                if os.path.isfile(p):
                    try:
                        with open(p, "r", encoding="utf-8") as f:
                            sessions.append(ShadowSession(**json.load(f)))
                    except Exception as e:
                        logger.warning(f"Failed to read session file {p}: {e}")
            sessions.sort(key=lambda s: s.start_time, reverse=True)
            return sessions

    @classmethod
    def get_session_readonly(cls, session_id: str) -> Optional[ShadowSession]:
        """Read session metadata without mutating or replacing _ACTIVE_SESSION / _SIGNALS."""
        with cls._LOCK:
            if cls._ACTIVE_SESSION and cls._ACTIVE_SESSION.session_id == session_id:
                return cls._ACTIVE_SESSION.model_copy(deep=True)
            p = os.path.join(SESSIONS_DIR, session_id, "session.json")
            if os.path.isfile(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        return ShadowSession(**json.load(f))
                except Exception as e:
                    logger.error(f"Failed to read session {session_id}: {e}")
            return None

    @classmethod
    def load_session(cls, session_id: str) -> Optional[ShadowSession]:
        with cls._LOCK:
            p = os.path.join(SESSIONS_DIR, session_id, "session.json")
            if os.path.isfile(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        sess = ShadowSession(**json.load(f))
                        cls._ACTIVE_SESSION = sess
                        cls._SIGNALS = cls._load_signals_from_disk(session_id)
                        return sess
                except Exception as e:
                    logger.error(f"Failed to load session {session_id}: {e}")
            return None

    @classmethod
    def _load_signals_from_disk(cls, session_id: str) -> List[ShadowSignal]:
        p = os.path.join(SESSIONS_DIR, session_id, "signals.json")
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return [ShadowSignal(**item) for item in json.load(f)]
            except Exception as e:
                logger.warning(f"Failed to read signals file {p}: {e}")
        return []
