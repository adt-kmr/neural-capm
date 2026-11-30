"""
Moving-average crossover and volume-confirmation signals.

These are the timeframe-agnostic building blocks of the "when to buy"
screen: the same functions apply to 5-minute, 15-minute, hourly or
daily bars, since they only assume an ordered price/volume series.

Every value at bar t uses only bars <= t (no lookahead), so the output
is safe to use in a walk-forward backtest or on a live, growing series.
"""

import numpy as np
import pandas as pd


def compute_sma(prices: pd.Series, window: int) -> pd.Series:
    """Simple moving average over `window` bars; NaN until the window is full."""
    if window < 1:
        raise ValueError("window must be >= 1")
    return prices.rolling(window=window, min_periods=window).mean()


def detect_crossovers(fast: pd.Series, slow: pd.Series) -> pd.Series:
    """
    Marks the bars on which `fast` crosses `slow`.

    Returns an int Series aligned to the inputs:
        +1  bullish cross  (fast moved from <= slow to > slow on this bar)
        -1  bearish cross  (fast moved from >= slow to < slow on this bar)
         0  no cross (including bars where either average is undefined)
    """
    diff = fast - slow
    prev = diff.shift(1)
    valid = diff.notna() & prev.notna()

    bullish = valid & (prev <= 0) & (diff > 0)
    bearish = valid & (prev >= 0) & (diff < 0)

    out = pd.Series(0, index=fast.index, dtype=int)
    out[bullish] = 1
    out[bearish] = -1
    return out


def volume_ratio(volume: pd.Series, window: int = 20) -> pd.Series:
    """
    Current bar's volume relative to the average of the PREVIOUS `window`
    bars. The current bar is excluded from its own baseline so a volume
    spike is not diluted by itself.
    """
    baseline = volume.shift(1).rolling(window=window, min_periods=window).mean()
    return volume / baseline.replace(0, np.nan)


def volume_ratio_time_of_day(volume: pd.Series, sessions: int = 20) -> pd.Series:
    """
    Intraday volume relative to the SAME time slot on the previous
    `sessions` trading days (current session excluded).

    Intraday volume is U-shaped (heavy at the open and close, light at
    midday), so comparing a 12:00 bar with the bars just before it is
    biased. Comparing it with earlier 12:00 bars removes that effect.
    Requires a DatetimeIndex.
    """
    slot = volume.index.strftime("%H:%M")
    baseline = volume.groupby(slot).transform(
        lambda s: s.shift(1).rolling(window=sessions, min_periods=sessions).mean()
    )
    return volume / baseline.replace(0, np.nan)


def trend_snapshot(
    close: pd.Series,
    volume: pd.Series,
    short_pair: tuple[int, int] = (5, 20),
    long_pair: tuple[int, int] = (50, 200),
    volume_window: int = 20,
    volume_threshold: float = 1.5,
    lookback: int = 5,
    volume_mode: str = "bars",
) -> dict:
    """
    Summarises the trend state of one instrument as of its last bar.

    - short / long trend: "up" if fast SMA > slow SMA, "down" otherwise
      (None while the slow SMA is still warming up)
    - last cross: direction and bars-ago of the most recent crossover
      for each pair
    - volume confirmed: the most recent short-pair crossover within
      `lookback` bars happened on volume >= `volume_threshold` x average
    - signal: BUY when a fresh bullish short-term cross is volume
      confirmed and the long-term trend is up; SELL for the mirror case;
      otherwise WATCH (trend aligned, no fresh confirmed cross) or NEUTRAL.
    - volume_mode: "bars" compares with the previous `volume_window` bars
      (daily data); "time_of_day" compares with the same intraday slot
      over the previous `volume_window` sessions.
    """
    aligned = pd.concat([close.rename("close"), volume.rename("volume")], axis=1).dropna()
    close, volume = aligned["close"], aligned["volume"]

    result: dict = {"bars": int(len(close)), "volume_mode": volume_mode}
    if volume_mode == "bars":
        vr = volume_ratio(volume, volume_window)
    elif volume_mode == "time_of_day":
        vr = volume_ratio_time_of_day(volume, volume_window)
    else:
        raise ValueError(f"unknown volume_mode {volume_mode!r}")
    result["volume_ratio"] = _last_float(vr)

    for label, (f, s) in (("short", short_pair), ("long", long_pair)):
        fast, slow = compute_sma(close, f), compute_sma(close, s)
        crosses = detect_crossovers(fast, slow)
        last_fast, last_slow = _last_float(fast), _last_float(slow)

        if last_fast is None or last_slow is None:
            trend = None
        else:
            trend = "up" if last_fast > last_slow else "down"

        nz = np.flatnonzero(crosses.to_numpy())
        if len(nz):
            pos = int(nz[-1])
            cross = {
                "direction": "bullish" if crosses.iloc[pos] > 0 else "bearish",
                "bars_ago": int(len(crosses) - 1 - pos),
                "date": str(crosses.index[pos])[:10],
                "time": str(crosses.index[pos])[11:16] or None,
                "volume_ratio": _safe_float(vr.iloc[pos]),
            }
        else:
            cross = None

        result[label] = {
            "fast": f, "slow": s,
            "fast_value": last_fast, "slow_value": last_slow,
            "trend": trend, "last_cross": cross,
        }

    sc = result["short"]["last_cross"]
    fresh = sc is not None and sc["bars_ago"] < lookback
    confirmed = bool(fresh and sc["volume_ratio"] is not None and sc["volume_ratio"] >= volume_threshold)
    result["volume_confirmed"] = confirmed

    long_trend = result["long"]["trend"]
    short_trend = result["short"]["trend"]
    if confirmed and sc["direction"] == "bullish" and long_trend == "up":
        signal = "BUY"
    elif confirmed and sc["direction"] == "bearish" and long_trend == "down":
        signal = "SELL"
    elif short_trend is not None and short_trend == long_trend:
        signal = "WATCH"
    else:
        signal = "NEUTRAL"
    result["signal"] = signal
    return result


def _safe_float(x) -> float | None:
    return None if x is None or pd.isna(x) else float(x)


def _last_float(s: pd.Series) -> float | None:
    return _safe_float(s.iloc[-1]) if len(s) else None
