import pytest
import numpy as np
from app.data.schema import Candle, CandleStateEnum, QualityStatusEnum
from app.indicators.engine import IndicatorEngine
from app.structure.engine import MarketStructureEngine


def create_candle(ts: int, o: float, h: float, l: float, c: float, v: float = 100.0) -> Candle:
    return Candle(
        timestamp=ts,
        open=o,
        high=h,
        low=l,
        close=c,
        volume=v,
        is_closed=True,
        state=CandleStateEnum.CLOSED,
    )


def test_structure_determinism():
    """
    Verify running MarketStructureEngine twice on the same input yields identical results.
    """
    np.random.seed(42)
    base_ts = 1700000000000
    candles = []
    price = 60000.0
    for i in range(120):
        price += np.random.uniform(-100, 105)
        h = price + np.random.uniform(10, 50)
        l = price - np.random.uniform(10, 50)
        c = price + np.random.uniform(-10, 10)
        candles.append(create_candle(base_ts + i * 60000, price, h, l, c))

    ind = IndicatorEngine.calculate_snapshot(candles, symbol="BTCUSDT", timeframe="15m", is_confirmed=True)

    struct1 = MarketStructureEngine.evaluate(candles, indicators=ind, is_confirmed=True)
    struct2 = MarketStructureEngine.evaluate(candles, indicators=ind, is_confirmed=True)

    assert struct1.structure_direction == struct2.structure_direction
    assert len(struct1.confirmed_swings) == len(struct2.confirmed_swings)
    assert len(struct1.bos_events) == len(struct2.bos_events)
    assert len(struct1.support_zones) == len(struct2.support_zones)
    for s1, s2 in zip(struct1.confirmed_swings, struct2.confirmed_swings):
        assert s1.id == s2.id
        assert s1.price == s2.price


def test_structure_non_repainting():
    """
    Verify that appending future candles does NOT modify or erase previously confirmed swings or BOS events.
    """
    base_ts = 1700000000000
    candles_initial = []
    price = 50000.0
    for i in range(80):
        price += 10.0 if i % 2 == 0 else -8.0
        candles_initial.append(create_candle(base_ts + i * 60000, price, price + 30, price - 30, price))

    ind_initial = IndicatorEngine.calculate_snapshot(candles_initial, symbol="BTCUSDT", timeframe="15m", is_confirmed=True)
    struct_initial = MarketStructureEngine.evaluate(candles_initial, indicators=ind_initial, is_confirmed=True)
    initial_confirmed_ids = [s.id for s in struct_initial.confirmed_swings]

    # Append 30 more future candles
    candles_extended = list(candles_initial)
    for i in range(80, 110):
        price += 15.0
        candles_extended.append(create_candle(base_ts + i * 60000, price, price + 20, price - 20, price))

    ind_extended = IndicatorEngine.calculate_snapshot(candles_extended, symbol="BTCUSDT", timeframe="15m", is_confirmed=True)
    struct_extended = MarketStructureEngine.evaluate(candles_extended, indicators=ind_extended, is_confirmed=True)
    extended_confirmed_ids = [s.id for s in struct_extended.confirmed_swings]

    # All initial confirmed swing IDs must still be present in the extended structure
    for s_id in initial_confirmed_ids:
        assert s_id in extended_confirmed_ids, f"Previously confirmed swing {s_id} must not disappear!"


def test_monotonic_ramp_produces_no_false_swings_and_equal_plateau_single():
    """Monotonic trends must not produce repeated false swings, and equal plateaus produce a single peak."""
    from app.structure.config import StructureConfig
    from app.structure.swings import detect_swings
    from app.structure.models import SwingTypeEnum

    base_ts = 1700000000000
    cfg = StructureConfig(SWING_LEFT=3, SWING_RIGHT=3, EQUAL_TOLERANCE_ATR=0.1)

    # Slowly rising ramp where step < tol (0.1 * 5.0 = 0.5)
    ramp_candles = [
        create_candle(base_ts + i * 60000, 100.0 + i * 0.1, 101.0 + i * 0.1, 99.0 + i * 0.1, 100.05 + i * 0.1)
        for i in range(25)
    ]
    atr_arr = np.full(len(ramp_candles), 5.0)
    confirmed_ramp, _ = detect_swings(ramp_candles, atr_arr, cfg)
    assert [s for s in confirmed_ramp if s.type == SwingTypeEnum.SWING_HIGH] == []

    # Exact equal double-top plateau
    plateau_highs = [105.0, 108.0, 112.0, 120.0, 120.0, 110.0, 105.0, 95.0]
    plateau_candles = [
        create_candle(base_ts + i * 60000, h - 2.0, h, h - 4.0, h - 1.0)
        for i, h in enumerate(plateau_highs)
    ]
    confirmed_plat, _ = detect_swings(plateau_candles, np.full(len(plateau_candles), 5.0), cfg)
    plat_sh = [s for s in confirmed_plat if s.type == SwingTypeEnum.SWING_HIGH]
    assert len(plat_sh) == 1
    assert plat_sh[0].price == 120.0


def test_support_zone_nearest_ordering_and_sub_dollar_clustering():
    """Support zones must be ordered highest (nearest to price) first and respect small-price ATR scales."""
    from app.structure.config import StructureConfig
    from app.structure.levels import cluster_support_resistance_zones
    from app.structure.models import SwingPoint, SwingTypeEnum

    base_ts = 1700000000000
    candles = [create_candle(base_ts + i * 60000, 0.55, 0.56, 0.54, 0.55) for i in range(5)]
    swings = [
        SwingPoint(id="SL_LOW", type=SwingTypeEnum.SWING_LOW, price=0.30, swing_timestamp=base_ts, confirmation_timestamp=base_ts + 60000, is_confirmed=True),
        SwingPoint(id="SL_MID", type=SwingTypeEnum.SWING_LOW, price=0.50, swing_timestamp=base_ts + 120000, confirmation_timestamp=base_ts + 180000, is_confirmed=True),
    ]
    sup_zones, _ = cluster_support_resistance_zones(candles, swings, latest_atr=0.02, config=StructureConfig())
    assert len(sup_zones) == 2
    assert sup_zones[0].price_center > sup_zones[1].price_center
    assert np.isclose(sup_zones[0].price_center, 0.50)


def test_bos_no_stale_swing_cascade():
    """Breaking latest swing high retires older lower swing highs so consecutive closes do not cascade BOS."""
    from app.structure.bos import detect_bos
    from app.structure.models import SwingPoint, SwingTypeEnum

    base_ts = 1700000000000
    sh_old = SwingPoint(id="SH_OLD", type=SwingTypeEnum.SWING_HIGH, price=100.0, swing_timestamp=base_ts, confirmation_timestamp=base_ts + 60000, is_confirmed=True)
    sh_new = SwingPoint(id="SH_NEW", type=SwingTypeEnum.SWING_HIGH, price=105.0, swing_timestamp=base_ts + 120000, confirmation_timestamp=base_ts + 180000, is_confirmed=True)

    c1 = create_candle(base_ts + 240000, 104.0, 107.0, 103.5, 106.0)
    c2 = create_candle(base_ts + 300000, 106.0, 108.0, 105.5, 107.0)
    bos_events = detect_bos([c1, c2], [sh_old, sh_new], np.array([2.0, 2.0]), np.array([150.0, 160.0]), np.array([100.0, 100.0]))
    assert len(bos_events) == 1
    assert bos_events[0].broken_swing_id == "SH_NEW"


def test_structure_causality_and_unclosed_confirmation_guard():
    """Unclosed right-edge candles and future-candle mutations cannot alter confirmed swings or structure output."""
    base_ts = 1700000000000
    # Build clear zigzag so confirmed swings exist before trailing candles
    closes = [
        50000, 50100, 50200, 50400, 50200, 50050, 49900, 49700, 49900, 50100,
        50300, 50600, 50400, 50200, 50000, 49800, 50000, 50200, 50500, 50800,
        50600, 50400, 50200, 50100, 50300,
    ]
    base_candles = [
        create_candle(base_ts + i * 60000, c - 30.0, c + 60.0, c - 60.0, c)
        for i, c in enumerate(closes)
    ]

    snap_base = MarketStructureEngine.evaluate(base_candles, is_confirmed=True)

    # Mark last candle unclosed and inflate its wick absurdly
    with_unclosed = [c.model_copy() for c in base_candles]
    unclosed_tail = Candle(
        timestamp=base_ts + len(base_candles) * 60000,
        open=50300.0,
        high=59999.0,
        low=40000.0,
        close=59500.0,
        volume=9999.0,
        is_closed=False,
        state=CandleStateEnum.UPDATING,
    )
    with_unclosed.append(unclosed_tail)
    snap_with_unclosed = MarketStructureEngine.evaluate(with_unclosed, is_confirmed=True)

    assert snap_with_unclosed.timestamp == snap_base.timestamp
    assert snap_with_unclosed.structure_direction == snap_base.structure_direction
    assert [s.id for s in snap_with_unclosed.confirmed_swings] == [s.id for s in snap_base.confirmed_swings]
    assert [e.event_id for e in snap_with_unclosed.bos_events] == [e.event_id for e in snap_base.bos_events]
