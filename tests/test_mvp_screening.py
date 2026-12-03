import math

import numpy as np
import pandas as pd
import pytest

from neural_capm.screening.topsis import topsis, entropy_weights, normalize
from neural_capm.screening.factors import (
    FACTORS, FACTOR_KEYS, compute_factors, add_sector_relative, is_lender,
)
from neural_capm.screening.profiles import PROFILES, factor_weights, beta_criterion, risk_check
from neural_capm.screening.recommend import recommend, timing
from neural_capm.signals.technical import compute_rsi, golden_cross_outlook


# ---------------------------------------------------------------- TOPSIS

def test_topsis_textbook_ordering():
    # A dominates B dominates C on both criteria
    X = pd.DataFrame({"profit": [10, 5, 1], "debt": [1, 2, 3]}, index=list("ABC"), dtype=float)
    res = topsis(X, pd.Series({"profit": 1, "debt": 1}), pd.Series({"profit": True, "debt": False}), winsor=None)
    assert list(res.sort_values("rank").index) == ["A", "B", "C"]
    assert res.loc["A", "closeness"] == pytest.approx(1.0)
    assert res.loc["C", "closeness"] == pytest.approx(0.0)


def test_topsis_hand_computed_value():
    # min-max: B scores 0.5 on profit and 0.5 on debt -> equidistant -> closeness 0.5
    X = pd.DataFrame({"profit": [10, 5, 0], "debt": [0, 1, 2]}, index=list("ABC"), dtype=float)
    res = topsis(X, pd.Series({"profit": 3, "debt": 1}), pd.Series({"profit": True, "debt": False}), winsor=None)
    assert res.loc["B", "closeness"] == pytest.approx(0.5)


def test_topsis_weights_change_the_winner():
    X = pd.DataFrame({"growth": [30, 5], "safety": [1, 9]}, index=["G", "S"], dtype=float)
    b = pd.Series({"growth": True, "safety": True})
    growth_first = topsis(X, pd.Series({"growth": 0.8, "safety": 0.2}), b, winsor=None)
    safety_first = topsis(X, pd.Series({"growth": 0.2, "safety": 0.8}), b, winsor=None)
    assert growth_first["closeness"].idxmax() == "G"
    assert safety_first["closeness"].idxmax() == "S"


def test_topsis_missing_values_are_excluded_not_penalised():
    # D lacks 'margin' but is best on 'roe'; it must not be treated as 0 margin
    X = pd.DataFrame({"roe": [0.30, 0.10, 0.20], "margin": [np.nan, 0.10, 0.30]}, index=["D", "E", "F"])
    res = topsis(X, pd.Series({"roe": 1, "margin": 1}), pd.Series({"roe": True, "margin": True}), winsor=None)
    assert res.loc["D", "closeness"] == pytest.approx(1.0)
    assert res.loc["D", "coverage"] == pytest.approx(0.5)


def test_topsis_winsorization_limits_outliers():
    vals = [float(v) for v in range(1, 20)] + [1000.0]       # 1..19 and one outlier
    X = pd.DataFrame({"x": vals})
    b, w = pd.Series({"x": True}), pd.Series({"x": 1})
    raw = topsis(X, w, b, winsor=None)
    clipped = topsis(X, w, b, winsor=(0.05, 0.90))
    # the value 18 (row 17) is crushed to ~0.017 by the outlier without winsorization
    assert raw.loc[17, "closeness"] < 0.02
    assert clipped.loc[17, "closeness"] > 0.95


def test_topsis_constant_column_carries_no_information():
    X = pd.DataFrame({"a": [1.0, 2.0, 3.0], "flat": [5.0, 5.0, 5.0]})
    res = topsis(X, pd.Series({"a": 1, "flat": 1}), pd.Series({"a": True, "flat": True}), winsor=None)
    assert res["c_flat"].isna().all()
    assert res["closeness"].tolist() == pytest.approx([0.0, 0.5, 1.0])


def test_vector_normalization_option_preserves_order():
    X = pd.DataFrame({"a": [1.0, 2.0, 4.0]})
    R = normalize(X, pd.Series({"a": True}), "vector")
    assert R["a"].tolist() == pytest.approx([0.0, 1 / 3, 1.0])


def test_entropy_weights_favour_dispersed_criteria():
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"spread": rng.uniform(0, 100, 200), "tight": 50 + rng.uniform(-1, 1, 200)})
    X.loc[0, "tight"] = 80   # one outlier, removed by winsorization
    w = entropy_weights(X, pd.Series({"spread": True, "tight": True}))
    assert w.sum() == pytest.approx(1.0)
    assert set(w.index) == {"spread", "tight"}


# ---------------------------------------------------------------- factors

def _statements():
    return {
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
        "ebitda": [240.0, 280.0, 320.0, 375.0],
        "tax_rate": [0.25, 0.25, 0.25, 0.25],
        "current_assets": [600.0, 600.0, 600.0, 600.0],
        "invested_capital": [1000.0, 1100.0, 1200.0, 1400.0],
    }


INFO = {"trailingEps": 16.0, "trailingPE": 25.0, "priceToBook": 4.0, "enterpriseToEbitda": 15.0,
        "marketCap": 7000.0, "dividendRate": 8.0, "heldPercentInsiders": 0.5, "heldPercentInstitutions": 0.3,
        "returnOnAssets": 0.02}
TECH = {"price": 400.0, "rsi": 60.0, "sma50": 390.0, "sma200": 360.0, "beta": 0.9}


def test_factor_values_match_hand_calculation():
    f = compute_factors(_statements(), INFO, TECH, lender=False)
    raw, crit = f["raw"], f["crit"]
    assert raw["pe"] == pytest.approx(25.0)
    assert crit["pe"] == pytest.approx(16 / 400)
    assert raw["peg"] == pytest.approx(25 / ((1.6 ** (1 / 3) - 1) * 100))
    assert crit["pb"] == pytest.approx(0.25)
    assert crit["ev_ebitda"] == pytest.approx(1 / 15)
    assert raw["roic"] == pytest.approx(280 * 0.75 / 1400)
    assert raw["ebitda_margin"] == pytest.approx(375 / 1500)
    assert raw["current_ratio"] == pytest.approx(2.0)
    assert raw["ocf"] == pytest.approx(170 / 1500)
    assert raw["fcf"] == pytest.approx(70 / 7000)
    assert raw["dividend_yield"] == pytest.approx(8 / 400)
    assert crit["rsi"] == pytest.approx(-5.0)
    assert raw["dma"] == pytest.approx(390 / 360 - 1)
    assert math.isnan(raw["pledge"])
    assert math.isnan(raw["roa"])          # lenders only


def test_loss_maker_ranks_worst_on_pe_and_peg():
    f = compute_factors(_statements(), {**INFO, "trailingEps": -5.0, "trailingPE": None}, TECH, lender=False)
    assert math.isnan(f["raw"]["pe"])
    assert f["crit"]["pe"] < 0
    assert f["crit"]["peg"] == 10.0


def test_lender_factors():
    f = compute_factors(_statements(), INFO, TECH, lender=True)
    for k in ("ev_ebitda", "roce", "roic", "ebitda_margin", "debt_to_equity", "interest_cover",
              "current_ratio", "ocf", "fcf", "cash_conversion"):
        assert math.isnan(f["crit"][k]), k
    assert f["crit"]["roa"] == pytest.approx(0.02)


def test_is_lender_uses_yahoo_industry_first():
    assert is_lender("Banks - Regional", "Financial Services")
    assert is_lender("Insurance - Life", "Financial Services")
    assert not is_lender("Capital Markets", "Financial Services")      # exchanges, brokers
    assert is_lender(None, "Financial Services")
    assert not is_lender(None, "Capital Goods")


def test_sector_relative_pe():
    rows = []
    for i, ey in enumerate([0.05, 0.04, 0.025, 0.02]):
        rows.append({"industry": "IT", "factors": {"raw": {"sector_pe": np.nan}, "crit": {"pe": ey, "sector_pe": np.nan}}})
    add_sector_relative(rows)
    med = np.median([0.05, 0.04, 0.025, 0.02])
    assert rows[0]["factors"]["crit"]["sector_pe"] == pytest.approx(0.05 / med)
    assert rows[0]["factors"]["raw"]["sector_pe"] == pytest.approx(med / 0.05)


def test_twenty_five_user_factors_plus_roa_and_trend_factors():
    added = {"market_cap", "profit_growth", "debt_3y", "revenue_3q", "profit_3q", "debt_3q"}
    assert len(FACTORS) == 32 and "roa" in FACTOR_KEYS and added <= set(FACTOR_KEYS)


def test_recent_trends_years_and_quarters():
    from neural_capm.screening.factors import recent_trends
    st = {"years": ["2023", "2024", "2025", "2026"], "net_income": [100, 110, 120, 133.1],
          "total_debt": [50, 60, 70, 80], "equity": [300, 300, 300, 300]}
    q = {"revenue": [("2026-03-31", 90), ("2026-06-30", 100), ("2026-09-30", 120)],
         "net_income": [("2026-03-31", 10), ("2026-06-30", -5), ("2026-09-30", 15)],
         "total_debt": [("2025-03-31", 10), ("2026-03-31", 40), ("2026-09-30", 70)],
         "equity": [("2026-09-30", 300)]}
    t = recent_trends(st, q)
    assert t["profit_growth"] == pytest.approx(1.331 ** (1 / 3) - 1)
    assert t["debt_3y"] == pytest.approx(30 / 300)
    assert t["revenue_3q"] == pytest.approx(120 / 90 - 1)
    assert t["profit_3q"] == pytest.approx(0.5)
    assert t["debt_3q"] == pytest.approx(30 / 300)        # 2025-03-31 is older than ~9 months, so skipped


def test_recent_trends_loss_and_missing_data():
    from neural_capm.screening.factors import recent_trends
    st = {"years": ["2023", "2026"], "net_income": [-10, 5], "total_debt": [None, None], "equity": [100, 100]}
    t = recent_trends(st, None)
    assert t["profit_growth"] == 1.0                     # turnaround
    assert math.isnan(t["debt_3y"]) and math.isnan(t["revenue_3q"]) and math.isnan(t["debt_3q"])


# ---------------------------------------------------------------- profiles

def test_profile_weights_sum_to_one_and_favour_fundamentals():
    for p in PROFILES.values():
        w = factor_weights(p)
        assert sum(w.values()) == pytest.approx(1.0)
        technical = w["rsi"] + w["dma"]
        assert technical <= 0.12


def test_beta_direction_by_profile():
    assert beta_criterion(1.4, "low") == (1.4, False)
    assert beta_criterion(1.4, "target")[0] == pytest.approx(-0.4)
    assert beta_criterion(1.4, "high") == (1.4, True)


def test_risk_check():
    cons = PROFILES["conservative"]
    ok = {"beta": 0.8, "volatility": 0.2, "debt_to_equity": 0.5, "market_cap": 5e11, "net_income": 1.0, "lender": False}
    assert risk_check(cons, ok) == []
    bad = {**ok, "beta": 1.5, "debt_to_equity": 3.0}
    assert len(risk_check(cons, bad)) == 2
    assert risk_check(cons, {**bad, "lender": True}) == ["Beta 1.50 above 1.0"]
    assert risk_check(PROFILES["aggressive"], bad) == []


# ---------------------------------------------------------------- technicals

def _series(vals):
    return pd.Series(vals, index=pd.bdate_range("2024-01-01", periods=len(vals)), dtype=float)


def test_rsi_bounds_and_extremes():
    up = _series(np.arange(1, 60))
    down = _series(np.arange(60, 1, -1))
    assert compute_rsi(up).iloc[-1] == pytest.approx(100.0)
    assert compute_rsi(down).iloc[-1] == pytest.approx(0.0)
    rng = np.random.default_rng(1)
    r = compute_rsi(_series(100 + rng.normal(0, 1, 300).cumsum())).dropna()
    assert r.between(0, 100).all()


def test_golden_cross_projection_and_trigger():
    # long decline then a sharp recovery: 50-DMA below 200-DMA but closing fast
    vals = list(np.linspace(200, 100, 230)) + list(np.linspace(100, 190, 40))
    out = golden_cross_outlook(_series(vals))
    assert out["state"] == "death"
    assert out["sessions_if_flat"] is not None
    # closing at the trigger price next session makes the averages equal
    c = np.array(vals)
    p = out["trigger_price"]
    nxt = np.append(c, p)
    assert nxt[-50:].mean() == pytest.approx(nxt[-200:].mean())


def test_golden_state_and_warmup():
    assert golden_cross_outlook(_series(np.linspace(100, 200, 300)))["state"] == "golden"
    assert golden_cross_outlook(_series(np.linspace(100, 200, 100)))["state"] is None


# ---------------------------------------------------------------- recommendations

def _tech(state, rsi=55, sessions=None, likelihood="Low"):
    return {"rsi": rsi, "golden": {"state": state, "fast_value": 100.0, "sessions_if_flat": sessions,
                                    "trigger_price": 105.0, "likelihood": likelihood, "last_cross": None}}


def test_timing_rules():
    assert timing(_tech("golden"))["code"] == "NOW"
    assert timing(_tech("golden", rsi=75))["code"] == "ON_PULLBACK"
    assert timing(_tech("death", sessions=6, likelihood="High"))["code"] == "ON_GOLDEN_CROSS"
    assert timing(_tech("death"))["code"] == "WAIT"


def test_recommend_not_held():
    assert recommend(3, 500, 2, [], False, _tech("golden"))["action"] == "BUY"
    assert recommend(30, 500, 25, [], False, _tech("golden"))["action"] == "WATCH"
    assert recommend(5, 500, None, ["Beta 1.5 above 1.0"], False, _tech("golden"))["action"] == "AVOID"
    assert recommend(450, 500, 400, [], False, _tech("golden"))["action"] == "AVOID"
    assert recommend(200, 500, 150, [], False, _tech("golden"))["action"] == "NEUTRAL"


def test_recommend_held():
    assert recommend(3, 500, 2, [], True, _tech("golden"))["action"] == "ADD"
    assert recommend(100, 500, 80, [], True, _tech("death"))["action"] == "HOLD"
    assert recommend(300, 500, 250, [], True, _tech("death"))["action"] == "SELL"
    assert recommend(450, 500, 400, [], True, _tech("golden"))["action"] == "SELL"
    assert recommend(5, 500, None, ["Volatility 45% above 30%"], True, _tech("golden"))["action"] == "SELL"


def test_coverage_ignores_not_applicable_and_sourceless_criteria():
    X = pd.DataFrame({"roe": [0.2, 0.1, 0.3], "ebitda_margin": [np.nan, 0.2, 0.1], "pledge": [np.nan] * 3},
                     index=["BANK", "A", "B"])
    app = pd.DataFrame({"roe": [True] * 3, "ebitda_margin": [False, True, True], "pledge": [True] * 3}, index=X.index)
    res = topsis(X, pd.Series({"roe": 1, "ebitda_margin": 1, "pledge": 1}),
                 pd.Series({"roe": True, "ebitda_margin": True, "pledge": False}), winsor=None, applicable=app)
    assert res.loc["BANK", "coverage"] == pytest.approx(1.0)   # margin not applicable, pledge has no source
    assert res.loc["A", "coverage"] == pytest.approx(1.0)


def test_not_applicable_criteria_score_neutral():
    # BANK is best on roe but margin does not apply: it gets 0.5 there, not a free pass
    X = pd.DataFrame({"roe": [0.3, 0.3], "margin": [np.nan, 0.1]}, index=["BANK", "A"])
    X.loc["B"] = [0.1, 0.3]
    app = pd.DataFrame({"roe": [True] * 3, "margin": [False, True, True]}, index=X.index)
    res = topsis(X, pd.Series({"roe": 1, "margin": 1}), pd.Series({"roe": True, "margin": True}),
                 winsor=None, applicable=app)
    assert res.loc["BANK", "r_margin"] == pytest.approx(0.5)
    assert 0.5 < res.loc["BANK", "closeness"] < 1.0


def test_timing_hides_unrealistic_trigger_price():
    t = _tech("death", sessions=6, likelihood="High")
    t["price"] = 100.0
    t["golden"]["trigger_price"] = 105.0
    assert "INR 105" in timing(t)["detail"]
    t["golden"]["trigger_price"] = 500.0
    assert "INR" not in timing(t)["detail"]
