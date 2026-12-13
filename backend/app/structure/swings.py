import numpy as np
from typing import List, Tuple, Optional
from app.data.schema import Candle, CandleStateEnum
from app.structure.config import StructureConfig, default_structure_config
from app.structure.models import SwingPoint, SwingTypeEnum


def detect_swings(
    candles: List[Candle],
    atr_values: np.ndarray,
    config: Optional[StructureConfig] = None,
) -> Tuple[List[SwingPoint], List[SwingPoint]]:
    """
    Deterministic pivot swing detection with causally verified confirmation lifecycle.
    - Confirmed Swings: Have full SWING_RIGHT confirmed right-side bars.
      Event timestamp = candles[i+RIGHT].timestamp, Swing timestamp = candles[i].timestamp.
    - Developing Swings: Candidate pivots in the latest SWING_RIGHT bars that are still forming.
    """
    cfg = config or default_structure_config
    n = len(candles)
    left = cfg.SWING_LEFT
    right = cfg.SWING_RIGHT

    confirmed_swings: List[SwingPoint] = []
    developing_swings: List[SwingPoint] = []

    if n < (left + 1):
        return confirmed_swings, developing_swings

    highs = np.array([c.high for c in candles], dtype=np.float64)
    lows = np.array([c.low for c in candles], dtype=np.float64)
    timestamps = np.array([c.timestamp for c in candles], dtype=np.int64)
    volumes = np.array([c.volume for c in candles], dtype=np.float64)
    closed_flags = [bool(c.is_closed or c.state == CandleStateEnum.CLOSED) for c in candles]

    confirmed_indices: set[int] = set()

    # 1. Detect Confirmed Swings (Requires full closed left + right confirmation window)
    if n >= (left + right + 1):
        for i in range(left, n - right):
            # Causal confirmation requires pivot and every right-side confirmation candle to be closed
            if not all(closed_flags[i : i + right + 1]):
                continue

            current_high = highs[i]
            current_low = lows[i]
            if not (np.isfinite(current_high) and np.isfinite(current_low)):
                continue

            current_atr = atr_values[i] if i < len(atr_values) and not np.isnan(atr_values[i]) else 0.0

            # Check Swing High: strictly dominate equal ties on the right so monotonic ramps & plateaus never repeat
            is_swing_high = True
            for k in range(1, left + 1):
                if highs[i - k] > current_high:
                    is_swing_high = False
                    break
            if is_swing_high:
                for k in range(1, right + 1):
                    if highs[i + k] >= current_high:
                        is_swing_high = False
                        break

            if is_swing_high:
                confirmed_indices.add(i)
                confirmed_swings.append(
                    SwingPoint(
                        id=f"SH_{timestamps[i]}",
                        type=SwingTypeEnum.SWING_HIGH,
                        price=float(current_high),
                        swing_timestamp=int(timestamps[i]),
                        confirmation_timestamp=int(timestamps[i + right]),
                        is_confirmed=True,
                        volume=float(volumes[i]),
                        atr_normalized_magnitude=float(current_high / current_atr) if current_atr > 0 else None,
                    )
                )

            # Check Swing Low: strictly dominate equal ties on the right so monotonic slopes & plateaus never repeat
            is_swing_low = True
            for k in range(1, left + 1):
                if lows[i - k] < current_low:
                    is_swing_low = False
                    break
            if is_swing_low:
                for k in range(1, right + 1):
                    if lows[i + k] <= current_low:
                        is_swing_low = False
                        break

            if is_swing_low:
                confirmed_indices.add(i)
                confirmed_swings.append(
                    SwingPoint(
                        id=f"SL_{timestamps[i]}",
                        type=SwingTypeEnum.SWING_LOW,
                        price=float(current_low),
                        swing_timestamp=int(timestamps[i]),
                        confirmation_timestamp=int(timestamps[i + right]),
                        is_confirmed=True,
                        volume=float(volumes[i]),
                        atr_normalized_magnitude=float(current_low / current_atr) if current_atr > 0 else None,
                    )
                )

    # 2. Detect Developing Swings (right-edge or unclosed confirmation windows)
    start_dev = max(left, n - right) if n >= (left + right + 1) else left
    for i in range(left, n):
        if i in confirmed_indices:
            continue
        if i < start_dev and all(closed_flags[i : min(n, i + right + 1)]) and (i + right) < n:
            continue

        current_high = highs[i]
        current_low = lows[i]
        if not (np.isfinite(current_high) and np.isfinite(current_low)):
            continue
        available_right = min(right, n - 1 - i)

        # Check developing high (suppress flat runs when right-edge has no move above neighbors)
        is_dev_high = True
        for k in range(1, left + 1):
            if highs[i - k] > current_high:
                is_dev_high = False
                break
        if is_dev_high and available_right > 0:
            for k in range(1, available_right + 1):
                if highs[i + k] >= current_high:
                    is_dev_high = False
                    break
        if is_dev_high and available_right == 0 and highs[i - 1] >= current_high:
            is_dev_high = False

        if is_dev_high:
            developing_swings.append(
                SwingPoint(
                    id=f"DEV_SH_{timestamps[i]}",
                    type=SwingTypeEnum.SWING_HIGH,
                    price=float(current_high),
                    swing_timestamp=int(timestamps[i]),
                    confirmation_timestamp=int(timestamps[-1]),
                    is_confirmed=False,
                    volume=float(volumes[i]),
                )
            )

        # Check developing low
        is_dev_low = True
        for k in range(1, left + 1):
            if lows[i - k] < current_low:
                is_dev_low = False
                break
        if is_dev_low and available_right > 0:
            for k in range(1, available_right + 1):
                if lows[i + k] <= current_low:
                    is_dev_low = False
                    break
        if is_dev_low and available_right == 0 and lows[i - 1] <= current_low:
            is_dev_low = False

        if is_dev_low:
            developing_swings.append(
                SwingPoint(
                    id=f"DEV_SL_{timestamps[i]}",
                    type=SwingTypeEnum.SWING_LOW,
                    price=float(current_low),
                    swing_timestamp=int(timestamps[i]),
                    confirmation_timestamp=int(timestamps[-1]),
                    is_confirmed=False,
                    volume=float(volumes[i]),
                )
            )

    # Sort confirmed swings chronologically by confirmation_timestamp
    confirmed_swings.sort(key=lambda s: s.confirmation_timestamp)

    return confirmed_swings, developing_swings
