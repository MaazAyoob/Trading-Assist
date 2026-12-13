import numpy as np
import pytest
from app.indicators.trend import (
    compute_ema,
    compute_wilder_rma,
    compute_rolling_vwap,
    compute_adx,
    compute_supertrend,
)
from app.indicators.momentum import compute_rsi, compute_macd, compute_stoch_rsi, compute_roc
from app.indicators.volatility import compute_atr, compute_bollinger_bands
from app.indicators.volume import compute_volume_sma, compute_relative_volume, compute_obv


def test_ema_math_reference():
    # 5-period EMA on simple known series [10, 11, 12, 13, 14, 15]
    # alpha = 2 / (5 + 1) = 1/3
    # SMA(first 5) = (10+11+12+13+14)/5 = 12.0
    # EMA_6 = 15 * (1/3) + 12.0 * (2/3) = 5.0 + 8.0 = 13.0
    prices = np.array([10.0, 11.0, 12.0, 13.0, 14.0, 15.0])
    ema = compute_ema(prices, 5)

    assert np.isnan(ema[0])
    assert np.isnan(ema[3])
    assert np.isclose(ema[4], 12.0)
    assert np.isclose(ema[5], 13.0)


def test_wilder_rma_math():
    # RMA on [10, 20, 30, 40] with period=3
    # SMA(3) = 20.0
    # RMA_4 = (20.0 * 2 + 40) / 3 = 80 / 3 = 26.666667
    vals = np.array([10.0, 20.0, 30.0, 40.0])
    rma = compute_wilder_rma(vals, 3)
    assert np.isnan(rma[0])
    assert np.isnan(rma[1])
    assert np.isclose(rma[2], 20.0)
    assert np.isclose(rma[3], 80.0 / 3.0)


def test_rsi_monotonically_rising():
    # Strictly rising prices should yield RSI = 100
    prices = np.linspace(100.0, 200.0, 30)
    rsi = compute_rsi(prices, 14)
    assert np.isnan(rsi[13])
    assert np.isclose(rsi[-1], 100.0)


def test_rsi_monotonically_falling():
    # Strictly falling prices should yield RSI = 0
    prices = np.linspace(200.0, 100.0, 30)
    rsi = compute_rsi(prices, 14)
    assert np.isclose(rsi[-1], 0.0)


def test_macd_formula_consistency():
    # Verify MACD Line = EMA(fast) - EMA(slow) and Hist = MACD - Signal
    prices = np.sin(np.linspace(0, 10, 100)) * 50 + 1000
    macd_line, sig_line, hist = compute_macd(prices, fast=12, slow=26, signal=9)

    for i in range(len(prices)):
        if not np.isnan(macd_line[i]) and not np.isnan(sig_line[i]) and not np.isnan(hist[i]):
            assert np.isclose(hist[i], macd_line[i] - sig_line[i])


def test_atr_true_range():
    # 2 candles:
    # C1: H=110, L=90, C=100
    # C2: H=125, L=105, C=120
    # TR2 = max(125-105=20, |125-100|=25, |105-100|=5) = 25
    highs = np.array([110.0, 125.0])
    lows = np.array([90.0, 105.0])
    closes = np.array([100.0, 120.0])
    atr = compute_atr(highs, lows, closes, 2)
    # ATR(2) is mean of TR1 (20) and TR2 (25) = 22.5
    assert np.isclose(atr[1], 22.5)


def test_bollinger_bands_math():
    # Constant series: prices = 100 -> std = 0 -> Upper = Middle = Lower = 100, Bandwidth = 0, %B = 0.5
    prices = np.full(30, 100.0)
    upper, middle, lower, bandwidth, pb = compute_bollinger_bands(prices, period=20, std_multiplier=2.0)

    assert np.isclose(middle[-1], 100.0)
    assert np.isclose(upper[-1], 100.0)
    assert np.isclose(lower[-1], 100.0)
    assert np.isclose(bandwidth[-1], 0.0)
    assert np.isclose(pb[-1], 0.5)


def test_supertrend_reference():
    # Deterministic sequence testing bull/bear transitions
    n = 30
    highs = np.linspace(100, 130, n)
    lows = np.linspace(95, 125, n)
    closes = np.linspace(98, 128, n)

    st, direction = compute_supertrend(highs, lows, closes, period=10, multiplier=3.0)
    # With strictly upward trend, direction should be +1 (Bullish) and supertrend < closes
    assert direction[-1] == 1
    assert st[-1] < closes[-1]


def test_rolling_vwap_math():
    # 2 bars within same 24h window:
    # B1: TP = (100+90+95)/3 = 95, Vol = 10 -> TP*Vol = 950
    # B2: TP = (110+100+105)/3 = 105, Vol = 10 -> TP*Vol = 1050
    # VWAP = (950 + 1050) / 20 = 100.0
    ts = np.array([1700000000000, 1700000900000])
    highs = np.array([100.0, 110.0])
    lows = np.array([90.0, 100.0])
    closes = np.array([95.0, 105.0])
    volumes = np.array([10.0, 10.0])

    vwap = compute_rolling_vwap(ts, highs, lows, closes, volumes, window_hours=24)
    assert np.isclose(vwap[0], 95.0)
    assert np.isclose(vwap[1], 100.0)


def test_obv_math():
    closes = np.array([100.0, 105.0, 102.0, 102.0])
    vols = np.array([10.0, 20.0, 15.0, 5.0])
    # OBV:
    # t0: 10
    # t1: close up -> 10 + 20 = 30
    # t2: close down -> 30 - 15 = 15
    # t3: close equal -> 15
    obv = compute_obv(closes, vols)
    assert np.isclose(obv[0], 10.0)
    assert np.isclose(obv[1], 30.0)
    assert np.isclose(obv[2], 15.0)
    assert np.isclose(obv[3], 15.0)


def test_relative_volume_math():
    # 20 bars of vol=10, 21st bar vol=30
    # SMA(20) at index 20 = 10.0 -> RelVol = 30 / 10 = 3.0
    vols = np.full(21, 10.0)
    vols[-1] = 30.0
    rel_vol = compute_relative_volume(vols, period=20)
    assert np.isclose(rel_vol[-1], 3.0)


def test_roc_math():
    # 13 bars: first bar = 100, last bar = 110 -> period=12 ROC = (110 - 100)/100 * 100 = 10.0%
    closes = np.full(13, 100.0)
    closes[-1] = 110.0
    roc = compute_roc(closes, period=12)
    assert np.isclose(roc[-1], 10.0)


def test_rsi_wilder_reference_and_first_valid_index():
    """Verify RSI initializes cleanly at index `period` from real price changes and follows Wilder smoothing."""
    # 10 gains of +2.0 followed by 4 losses of -1.0 -> avg_gain=20/14, avg_loss=4/14, RS=5
    prices = [100.0]
    for _ in range(10):
        prices.append(prices[-1] + 2.0)
    for _ in range(4):
        prices.append(prices[-1] - 1.0)
    # Two additional changes for multi-step Wilder smoothing checks
    prices.append(prices[-1] + 3.0)
    prices.append(prices[-1] - 2.0)

    rsi = compute_rsi(np.array(prices, dtype=np.float64), period=14)
    assert np.all(np.isnan(rsi[:14]))

    # Independent Wilder reference
    expected_ag = 20.0 / 14.0
    expected_al = 4.0 / 14.0
    expected_rsi_14 = 100.0 - (100.0 / (1.0 + expected_ag / expected_al))
    assert np.isclose(rsi[14], expected_rsi_14)

    expected_ag = (expected_ag * 13.0 + 3.0) / 14.0
    expected_al = (expected_al * 13.0 + 0.0) / 14.0
    expected_rsi_15 = 100.0 - (100.0 / (1.0 + expected_ag / expected_al))
    assert np.isclose(rsi[15], expected_rsi_15)

    expected_ag = (expected_ag * 13.0 + 0.0) / 14.0
    expected_al = (expected_al * 13.0 + 2.0) / 14.0
    expected_rsi_16 = 100.0 - (100.0 / (1.0 + expected_ag / expected_al))
    assert np.isclose(rsi[16], expected_rsi_16)


def test_adx_wilder_initialization_flat_symmetric_and_nan_guards():
    """Verify ADX Wilder init on bar-to-bar transitions and finite behavior on flat/symmetric markets."""
    # Strong monotonic uptrend: TR=3, +DM=2 -> +DI[14] = (2/3)*100, -DI[14] = 0, ADX[27] = 100
    n = 40
    up_h = np.array([102.0 + i * 2.0 for i in range(n)], dtype=np.float64)
    up_l = np.array([99.0 + i * 2.0 for i in range(n)], dtype=np.float64)
    up_c = np.array([101.0 + i * 2.0 for i in range(n)], dtype=np.float64)
    adx, pdi, mdi = compute_adx(up_h, up_l, up_c, period=14)
    assert np.all(np.isnan(pdi[:14]))
    assert np.all(np.isnan(adx[:27]))
    assert np.isclose(pdi[14], (2.0 / 3.0) * 100.0)
    assert np.isclose(mdi[14], 0.0)
    assert np.isclose(adx[27], 100.0)
    assert np.isclose(adx[-1], 100.0)

    # Flat / zero-range candles: no division-by-zero NaNs
    flat = np.full(n, 100.0, dtype=np.float64)
    flat_rsi = compute_rsi(flat, period=14)
    assert np.isclose(flat_rsi[14], 50.0)
    assert np.all(np.isfinite(flat_rsi[14:]))

    flat_adx, flat_pdi, flat_mdi = compute_adx(flat, flat, flat, period=14)
    assert np.isclose(flat_pdi[14], 0.0)
    assert np.isclose(flat_mdi[14], 0.0)
    assert np.isclose(flat_adx[27], 0.0)
    assert np.all(np.isfinite(flat_adx[27:]))

    # Symmetrical bidirectional oscillation (+DM == -DM == 0) must not poison ADX to NaN
    sym_h = np.array([102.0 if i % 2 == 0 else 101.0 for i in range(n)], dtype=np.float64)
    sym_l = np.array([98.0 if i % 2 == 0 else 99.0 for i in range(n)], dtype=np.float64)
    sym_c = np.full(n, 100.0, dtype=np.float64)
    sym_adx, _, _ = compute_adx(sym_h, sym_l, sym_c, period=14)
    assert np.all(np.isfinite(sym_adx[27:]))
    assert np.isclose(sym_adx[-1], 0.0)

    # Insufficient history & non-positive period guards
    short = np.linspace(100.0, 110.0, 14)
    assert np.all(np.isnan(compute_rsi(short, period=14)))
    assert np.all(np.isnan(compute_rsi(flat, period=0)))
    short_adx, _, _ = compute_adx(up_h[:27], up_l[:27], up_c[:27], period=14)
    assert np.all(np.isnan(short_adx))

    # Corrupted NaN prices must propagate NaN rather than masquerading as 0.0 change -> RSI 50.0
    nan_prices = flat.copy()
    nan_prices[5] = np.nan
    nan_rsi = compute_rsi(nan_prices, period=14)
    assert np.all(np.isnan(nan_rsi))
    nan_adx, _, _ = compute_adx(nan_prices, nan_prices, nan_prices, period=14)
    assert np.all(np.isnan(nan_adx))
