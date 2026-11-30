import math

import numpy as np
import pandas as pd
import pytest

from neural_capm.signals.technical import volume_ratio_time_of_day, trend_snapshot
from neural_capm.screening.quality import (
    QualityThresholds, compute_metrics, evaluate_quality, statements_from_yfinance,
)
from neural_capm.screening.decision import decide, timing_score


# ---------------------------------------------------------------- time-of-day volume

def _intraday_index(sessions, slots=("09:15", "12:00", "15:15")):
    days = pd.bdate_range("2026-01-05", periods=sessions)
    return pd.DatetimeIndex([pd.Timestamp(f"{d.date()} {s}") for d in days for s in slots])


def test_time_of_day_ratio_compares_same_slot_only():
    idx = _intraday_index(6)
    # open slot always 1000, midday always 100: a U-shaped day with no anomaly
    vol = pd.Series([1000.0, 100.0, 800.0] * 6, index=idx)
    vr = volume_ratio_time_of_day(vol, sessions=3)
    assert vr.iloc[:9].isna().all()                # 3 sessions of warm-up
    assert np.allclose(vr.iloc[9:], 1.0)           # every bar is normal for its slot


def test_time_of_day_ratio_flags_midday_spike():
    idx = _intraday_index(5)
    vol = pd.Series([1000.0, 100.0, 800.0] * 5, index=idx)
    vol.iloc[-2] = 300.0                            # last midday bar, 3x its usual slot
    vr = volume_ratio_time_of_day(vol, sessions=3)
    assert vr.iloc[-2] == pytest.approx(3.0)


def test_time_of_day_ratio_has_no_lookahead():
    idx = _intraday_index(30)
    rng = np.random.default_rng(3)
    vol = pd.Series(rng.integers(100, 1000, len(idx)).astype(float), index=idx)
    full = volume_ratio_time_of_day(vol, 10)
    part = volume_ratio_time_of_day(vol.iloc[:50], 10)
    pd.testing.assert_series_equal(full.iloc[:50], part)


def test_snapshot_rejects_unknown_volume_mode():
    s = pd.Series(np.linspace(1, 2, 30), index=pd.bdate_range("2026-01-01", periods=30))
    with pytest.raises(ValueError):
        trend_snapshot(s, s, volume_mode="nope")


# ---------------------------------------------------------------- quality metrics

def _statements(**overrides):
    base = {
        "years": ["2023-03-31", "2024-03-31", "2025-03-31", "2026-03-31"],
        "revenue": [1000.0, 1150.0, 1300.0, 1500.0],
        "operating_income": [200.0, 235.0, 270.0, 315.0],
        "net_income": [100.0, 120.0, 140.0, 165.0],
        "ebit": [180.0, 210.0, 240.0, 280.0],
        "interest_expense": [10.0, 10.0, 10.0, 20.0],
        "diluted_eps": [10.0, 12.0, 14.0, 16.0],
        "total_debt": [200.0, 200.0, 200.0, 300.0],
        "equity": [800.0, 900.0, 1000.0, 1100.0],
        "total_assets": [1500.0, 1600.0, 1700.0, 1900.0],
        "current_liabilities": [300.0, 300.0, 300.0, 300.0],
        "operating_cf": [110.0, 130.0, 150.0, 170.0],
        "free_cf": [50.0, -10.0, 60.0, 70.0],
    }
    base.update(overrides)
    return base


MARKET = {"pe": 25.0, "roe_ttm": 0.2, "roa_ttm": 0.015, "promoter": 0.55, "institutional": 0.30}


def test_metrics_match_hand_calculation():
    m = compute_metrics(_statements(), MARKET)
    assert m["roe"] == pytest.approx(165 / 1050)                 # NI / average of last two equity values
    assert m["roce"] == pytest.approx(280 / (1900 - 300))
    assert m["revenue_cagr"] == pytest.approx(1.5 ** (1 / 3) - 1)
    assert m["eps_cagr"] == pytest.approx(1.6 ** (1 / 3) - 1)
    assert m["debt_to_equity"] == pytest.approx(300 / 1100)
    assert m["interest_cover"] == pytest.approx(14.0)
    assert m["cash_conversion"] == pytest.approx(560 / 525)
    assert m["fcf_positive_years"] == 3 and m["fcf_years"] == 4
    assert m["op_margin_change"] == pytest.approx(0.21 - 0.20)
    assert m["peg"] == pytest.approx(25 / ((1.6 ** (1 / 3) - 1) * 100))


def test_quality_scores_strong_company_as_pass():
    q = evaluate_quality(compute_metrics(_statements(), MARKET), financial=False)
    status = {r["key"]: r["status"] for r in q["rules"]}
    assert status["roe"] == "pass" and status["roce"] == "pass"
    assert status["revenue_cagr"] == "pass" and status["eps_cagr"] == "pass"
    assert status["debt_to_equity"] == "pass" and status["fcf"] == "pass"
    assert q["applicable"] == len(q["rules"])
    assert q["score"] == pytest.approx(q["passed"] / q["applicable"])


def test_financials_skip_leverage_and_cashflow_rules():
    q = evaluate_quality(compute_metrics(_statements(), MARKET), financial=True)
    keys = {r["key"] for r in q["rules"]}
    assert "roa" in keys
    assert not keys & {"roce", "debt_to_equity", "interest_cover", "cash_conversion", "fcf"}


def test_missing_data_is_not_applicable_not_fail():
    q = evaluate_quality(compute_metrics(_statements(), {**MARKET, "promoter": None}), financial=False)
    promoter = next(r for r in q["rules"] if r["key"] == "promoter")
    assert promoter["status"] == "na"
    assert q["applicable"] == len(q["rules"]) - 1


def test_debt_free_company_passes_interest_cover():
    st = _statements(interest_expense=[0.0, 0.0, 0.0, 0.0])
    q = evaluate_quality(compute_metrics(st, MARKET), financial=False)
    ic = next(r for r in q["rules"] if r["key"] == "interest_cover")
    assert ic["status"] == "pass" and ic["display"] == "No interest"


def test_shrinking_eps_fails_peg():
    st = _statements(diluted_eps=[16.0, 14.0, 12.0, 10.0])
    q = evaluate_quality(compute_metrics(st, MARKET), financial=False)
    peg = next(r for r in q["rules"] if r["key"] == "peg")
    assert peg["status"] == "fail" and peg["value"] is None


def test_thresholds_are_configurable():
    m = compute_metrics(_statements(), MARKET)
    strict = evaluate_quality(m, False, QualityThresholds(roe_min=0.5))
    assert next(r for r in strict["rules"] if r["key"] == "roe")["status"] == "fail"


def test_statements_from_yfinance_orders_oldest_first_and_drops_empty_years():
    cols = [pd.Timestamp("2026-03-31"), pd.Timestamp("2025-03-31"), pd.Timestamp("2022-03-31")]
    fin = pd.DataFrame({cols[0]: [200.0, 20.0], cols[1]: [100.0, 10.0], cols[2]: [np.nan, np.nan]},
                       index=["Total Revenue", "Net Income"])
    bs = pd.DataFrame({cols[0]: [50.0], cols[1]: [40.0]}, index=["Stockholders Equity"])
    cf = pd.DataFrame({cols[0]: [25.0], cols[1]: [12.0]}, index=["Operating Cash Flow"])
    st = statements_from_yfinance(fin, bs, cf)
    assert st["years"] == ["2025-03-31", "2026-03-31"]
    assert st["revenue"] == [100.0, 200.0]
    assert st["equity"] == [40.0, 50.0]
    assert st["ebit"] == [None, None]


# ---------------------------------------------------------------- decision

def _snap(short, long, signal):
    return {"short": {"trend": short}, "long": {"trend": long}, "signal": signal}


def test_decision_buy_needs_quality_daily_trend_and_trigger():
    snaps = {"1d": _snap("up", "up", "WATCH"), "1h": _snap("up", "up", "WATCH"),
             "15m": _snap("up", "up", "BUY"), "5m": _snap("down", "up", "NEUTRAL")}
    d = decide(0.8, snaps)
    assert d["verdict"] == "BUY" and d["triggers"] == ["15m"]
    assert decide(0.5, snaps)["verdict"] == "SPECULATIVE"


def test_decision_watchlist_and_wait():
    up = {"1d": _snap("up", "up", "WATCH")}
    down = {"1d": _snap("down", "down", "WATCH")}
    assert decide(0.8, up)["verdict"] == "WATCHLIST"
    assert decide(0.8, down)["verdict"] == "WAIT"
    assert decide(0.3, down)["verdict"] == "AVOID"
    assert decide(0.3, up)["verdict"] == "IGNORE"
    assert decide(None, up)["verdict"] == "IGNORE"


def test_timing_score_bounds():
    best = {tf: _snap("up", "up", "BUY") for tf in ("1d", "1h", "15m", "5m")}
    worst = {tf: _snap("down", "down", "SELL") for tf in ("1d", "1h", "15m", "5m")}
    assert timing_score(best) == 100
    assert timing_score(worst) == -100
    assert timing_score({}) is None
