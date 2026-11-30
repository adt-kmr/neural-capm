import numpy as np
import pandas as pd
import pytest

from neural_capm.signals.technical import (
    compute_sma,
    detect_crossovers,
    volume_ratio,
    trend_snapshot,
)


def _dates(n):
    return pd.date_range("2022-01-03", periods=n, freq="B")


def test_sma_matches_manual_mean_and_warms_up():
    s = pd.Series(np.arange(1.0, 11.0), index=_dates(10))
    sma = compute_sma(s, 3)
    assert sma.iloc[:2].isna().all()
    assert sma.iloc[2] == pytest.approx(2.0)
    assert sma.iloc[-1] == pytest.approx(9.0)


def test_sma_rejects_bad_window():
    with pytest.raises(ValueError):
        compute_sma(pd.Series([1.0, 2.0]), 0)


def test_crossover_marks_exact_bars():
    idx = _dates(6)
    fast = pd.Series([1, 1, 3, 3, 1, 1], index=idx, dtype=float)
    slow = pd.Series([2, 2, 2, 2, 2, 2], index=idx, dtype=float)
    crosses = detect_crossovers(fast, slow)
    assert crosses.tolist() == [0, 0, 1, 0, -1, 0]


def test_crossover_ignores_nan_warmup():
    idx = _dates(4)
    fast = pd.Series([np.nan, 3, 3, 1], index=idx)
    slow = pd.Series([np.nan, 2, 2, 2], index=idx)
    assert detect_crossovers(fast, slow).tolist() == [0, 0, 0, -1]


def test_volume_ratio_excludes_current_bar():
    vol = pd.Series([100.0] * 5 + [300.0], index=_dates(6))
    vr = volume_ratio(vol, window=5)
    assert vr.iloc[-1] == pytest.approx(3.0)


def test_signals_have_no_lookahead():
    rng = np.random.default_rng(7)
    n = 400
    close = pd.Series(100 + rng.normal(0, 1, n).cumsum(), index=_dates(n))
    vol = pd.Series(rng.integers(1_000, 5_000, n).astype(float), index=close.index)

    full = detect_crossovers(compute_sma(close, 5), compute_sma(close, 20))
    cut = 250
    partial = detect_crossovers(compute_sma(close.iloc[:cut], 5), compute_sma(close.iloc[:cut], 20))
    pd.testing.assert_series_equal(full.iloc[:cut], partial)

    vr_full = volume_ratio(vol, 20)
    vr_part = volume_ratio(vol.iloc[:cut], 20)
    pd.testing.assert_series_equal(vr_full.iloc[:cut], vr_part)


def test_snapshot_flags_volume_confirmed_bullish_cross_as_buy():
    # long uptrend, a short dip, then a sharp recovery on heavy volume
    n = 260
    trend = np.linspace(100, 200, n)
    trend[-15:-3] -= 12           # dip pushes SMA5 under SMA20
    trend[-3:] += 6               # sharp recovery crosses back above
    close = pd.Series(trend, index=_dates(n))
    vol = pd.Series(1_000.0, index=close.index)

    snap_quiet = trend_snapshot(close, vol)
    cross = snap_quiet["short"]["last_cross"]
    assert cross["direction"] == "bullish"
    assert snap_quiet["long"]["trend"] == "up"
    assert snap_quiet["volume_confirmed"] is False

    # put a volume spike exactly on the crossover bar
    vol_spike = vol.copy()
    vol_spike.iloc[len(vol) - 1 - cross["bars_ago"]] = 5_000.0
    snap = trend_snapshot(close, vol_spike)
    assert snap["volume_confirmed"] is True
    assert snap["signal"] == "BUY"


def test_snapshot_trend_none_during_warmup():
    close = pd.Series(np.linspace(10, 20, 60), index=_dates(60))
    vol = pd.Series(1.0, index=close.index)
    snap = trend_snapshot(close, vol)
    assert snap["short"]["trend"] == "up"
    assert snap["long"]["trend"] is None
