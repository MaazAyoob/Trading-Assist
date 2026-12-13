"""
Regression tests for Task 14A-4: End-to-End WebSocket Manager <-> Shadow Validation integration.
"""
import json
import pytest
from app.data.schema import Candle, CandleStateEnum, ConnectionStateEnum, MarketConnectionStatus
from app.data.ws_manager import ResilientBinanceWebSocketManager
from app.shadow_validation.models import SessionStatusEnum
from app.shadow_validation.registry import ShadowRegistry
from app.api.v1.endpoints.shadow import (
    get_shadow_session_detail,
    get_session_metrics,
    get_session_drift,
)
from tests.unit.test_signal_engine import create_clear_bullish_swings


@pytest.fixture
def isolated_shadow_registry(tmp_path, monkeypatch):
    sessions_dir = str(tmp_path / "shadow_sessions")
    monkeypatch.setattr("app.shadow_validation.registry.SESSIONS_DIR", sessions_dir)
    ShadowRegistry._ACTIVE_SESSION = None
    ShadowRegistry._SIGNALS = []
    yield sessions_dir
    ShadowRegistry._ACTIVE_SESSION = None
    ShadowRegistry._SIGNALS = []


@pytest.mark.asyncio
async def test_ws_closed_candle_drives_shadow_session_and_filters_mismatched_streams(isolated_shadow_registry):
    candles = create_clear_bullish_swings(10)
    sess = ShadowRegistry.start_session(symbol="BTCUSDT", timeframe="15m")

    mgr = ResilientBinanceWebSocketManager()
    mgr._candle_histories["BTCUSDT@15m"] = list(candles[:-2])
    status = MarketConnectionStatus(
        state=ConnectionStateEnum.LIVE,
        symbol="BTCUSDT",
        timeframe="15m",
        last_ping=0,
        last_message_time=0,
    )

    # 1. Mismatched timeframe stream must NOT advance active session or generate signals
    other_tf_candle = candles[-2].model_copy()
    mgr._candle_histories["BTCUSDT@1m"] = list(candles[:-2])
    await mgr._handle_candle_update(
        candle=other_tf_candle,
        is_final_closed=True,
        event_time=other_tf_candle.close_time,
        symbol="BTCUSDT",
        timeframe="1m",
        status=status,
    )
    assert ShadowRegistry.get_active_session().candles_processed_count == 0
    assert len(ShadowRegistry.get_signals(sess.session_id)) == 0

    # 2. Mismatched symbol stream must NOT advance active session or generate signals
    mgr._candle_histories["ETHUSDT@15m"] = list(candles[:-2])
    await mgr._handle_candle_update(
        candle=other_tf_candle,
        is_final_closed=True,
        event_time=other_tf_candle.close_time,
        symbol="ETHUSDT",
        timeframe="15m",
        status=status,
    )
    assert ShadowRegistry.get_active_session().candles_processed_count == 0
    assert len(ShadowRegistry.get_signals(sess.session_id)) == 0

    # 3. Process two matching closed BTCUSDT@15m candles end-to-end via ws_manager
    await mgr._handle_candle_update(
        candle=candles[-2],
        is_final_closed=True,
        event_time=candles[-2].close_time,
        symbol="BTCUSDT",
        timeframe="15m",
        status=status,
    )
    sigs_step1 = ShadowRegistry.get_signals(sess.session_id)
    assert len(sigs_step1) >= 1, "Fixture must emit at least one genuine ShadowSignal"
    assert all(s.candle_index == 0 for s in sigs_step1)
    assert ShadowRegistry.get_active_session().candles_processed_count == 1

    await mgr._handle_candle_update(
        candle=candles[-1],
        is_final_closed=True,
        event_time=candles[-1].close_time,
        symbol="BTCUSDT",
        timeframe="15m",
        status=status,
    )
    sigs_step2 = ShadowRegistry.get_signals(sess.session_id)
    assert len(sigs_step2) > len(sigs_step1)
    assert sigs_step2[-1].candle_index == 1
    assert ShadowRegistry.get_active_session().candles_processed_count == 2


@pytest.mark.asyncio
async def test_ws_shadow_candle_index_progresses_beyond_500_cap(isolated_shadow_registry):
    candles = create_clear_bullish_swings(10)
    # Prepend filler closed bars before the signal pattern so ws_manager hits the 500-bar cap
    filler_count = 420
    first_ts = candles[0].timestamp
    filler = [
        Candle(
            timestamp=first_ts - (filler_count - idx) * 900_000,
            close_time=first_ts - (filler_count - idx) * 900_000 + 899_999,
            open=50000.0,
            high=50050.0,
            low=49950.0,
            close=50000.0,
            volume=100.0,
            is_closed=True,
            state=CandleStateEnum.CLOSED,
        )
        for idx in range(filler_count)
    ]
    full_history = (filler + list(candles[:-1]))[-500:]
    assert len(full_history) == 500

    sess = ShadowRegistry.start_session(symbol="BTCUSDT", timeframe="15m")
    ShadowRegistry._ACTIVE_SESSION.candles_processed_count = 505

    mgr = ResilientBinanceWebSocketManager()
    mgr._candle_histories["BTCUSDT@15m"] = list(full_history)
    status = MarketConnectionStatus(
        state=ConnectionStateEnum.LIVE,
        symbol="BTCUSDT",
        timeframe="15m",
        last_ping=0,
        last_message_time=0,
    )

    await mgr._handle_candle_update(
        candle=candles[-1],
        is_final_closed=True,
        event_time=candles[-1].close_time,
        symbol="BTCUSDT",
        timeframe="15m",
        status=status,
    )

    emitted = ShadowRegistry.get_signals(sess.session_id)
    assert len(emitted) >= 1, "Expected genuine ShadowSignal emission on capped 500-bar history"
    assert all(s.candle_index == 505 for s in emitted), "Must use cumulative index 505 rather than 499 buffer tail"
    assert ShadowRegistry.get_active_session().candles_processed_count == 506


@pytest.mark.asyncio
async def test_ws_shadow_engine_preserves_dedup_across_restart(isolated_shadow_registry):
    candles = create_clear_bullish_swings(10)
    sess = ShadowRegistry.start_session(symbol="BTCUSDT", timeframe="15m")

    mgr1 = ResilientBinanceWebSocketManager()
    mgr1._candle_histories["BTCUSDT@15m"] = list(candles[:-1])
    status = MarketConnectionStatus(
        state=ConnectionStateEnum.LIVE,
        symbol="BTCUSDT",
        timeframe="15m",
        last_ping=0,
        last_message_time=0,
    )

    await mgr1._handle_candle_update(
        candle=candles[-1],
        is_final_closed=True,
        event_time=candles[-1].close_time,
        symbol="BTCUSDT",
        timeframe="15m",
        status=status,
    )
    signals_before_restart = ShadowRegistry.get_signals(sess.session_id)
    assert len(signals_before_restart) >= 1, "Restart dedup test requires >= 1 emitted ShadowSignal"
    persisted_ids = [s.signal_id for s in signals_before_restart]

    # Simulate process restart: wipe in-memory active session/signals and restore from disk
    ShadowRegistry._ACTIVE_SESSION = None
    ShadowRegistry._SIGNALS = []
    ShadowRegistry.initialize()

    restored_sess = ShadowRegistry.get_active_session()
    assert restored_sess is not None and restored_sess.session_id == sess.session_id

    # New WS manager instance hydrates ShadowValidationEngine from persisted signals
    mgr2 = ResilientBinanceWebSocketManager()
    mgr2._candle_histories["BTCUSDT@15m"] = list(candles[:-1])
    await mgr2._handle_candle_update(
        candle=candles[-1].model_copy(),
        is_final_closed=True,
        event_time=candles[-1].close_time,
        symbol="BTCUSDT",
        timeframe="15m",
        status=status,
    )

    signals_after_restart = ShadowRegistry.get_signals(sess.session_id)
    assert len(signals_after_restart) == len(signals_before_restart)
    assert [s.signal_id for s in signals_after_restart] == persisted_ids


def test_get_shadow_session_endpoints_do_not_hijack_active_session(isolated_shadow_registry):
    old_sess = ShadowRegistry.start_session(symbol="ETHUSDT", timeframe="15m")
    ShadowRegistry.stop_session(old_sess.session_id)

    live_sess = ShadowRegistry.start_session(symbol="BTCUSDT", timeframe="15m")
    assert ShadowRegistry.get_active_session().session_id == live_sess.session_id

    detail = get_shadow_session_detail(old_sess.session_id)
    metrics = get_session_metrics(old_sess.session_id)
    drift = get_session_drift(old_sess.session_id)

    assert detail.session_id == old_sess.session_id
    assert isinstance(metrics, dict)
    assert isinstance(drift, dict)

    active = ShadowRegistry.get_active_session()
    assert active is not None
    assert active.session_id == live_sess.session_id
    assert active.status == SessionStatusEnum.RUNNING


def test_atomic_write_json_produces_valid_file(tmp_path):
    target = str(tmp_path / "nested" / "atomic.json")
    payload = {"ok": True, "items": [1, 2, 3]}
    ShadowRegistry._atomic_write_json(target, payload)
    with open(target, "r", encoding="utf-8") as f:
        assert json.load(f) == payload
