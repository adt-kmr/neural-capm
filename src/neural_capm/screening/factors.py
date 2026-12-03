"""
The screening factors: the original 25, return on assets for lenders, and
six added for size and recent trend (market cap, 3-year profit and debt,
last-3-quarter revenue, profit and debt).

Each factor has:
- a display value (`raw`), e.g. P/E = 24.3, shown to the user as-is;
- a criterion value (`crit`), the number TOPSIS ranks on, transformed so
  that it is monotonic and safe with negative inputs. Example: P/E is
  ranked through its inverse, the earnings yield E/P, so a loss-making
  company (negative E/P) ranks worst instead of looking "cheapest".

Lenders (banks, NBFCs, insurers) borrow as their business, so leverage,
liquidity, EBITDA and cash-flow factors are not applicable to them and
return on assets is added instead. Missing data is NaN, never zero.
"""

from dataclasses import dataclass
import math

import numpy as np
import pandas as pd

from neural_capm.screening.quality import compute_metrics


@dataclass(frozen=True)
class Factor:
    key: str
    label: str
    group: str
    meaning: str
    benefit: bool = True          # higher crit is better
    lenders: bool = True          # applies to lenders
    non_lenders: bool = True      # applies to everyone else
    unit: str = ""                # display hint: "x", "%", "ratio"
    note: str = ""


VAL, PROF, GROW, QTR, BAL, CASH, SHR, OWN, TECH, RISK = (
    "Valuation", "Profitability", "Growth", "Recent quarters", "Balance sheet", "Cash flow",
    "Shareholder return", "Ownership", "Technical", "Risk",
)

FACTORS: list[Factor] = [
    Factor("pe", "P/E ratio", VAL, "Valuation", unit="x", note="Ranked by earnings yield (E/P), so losses rank last"),
    Factor("peg", "PEG ratio", VAL, "Growth-adjusted valuation", benefit=False, unit="x", note="P/E over 3Y EPS CAGR; no growth scores worst"),
    Factor("pb", "P/B ratio", VAL, "Book valuation", unit="x", note="Ranked by book yield (B/P)"),
    Factor("ev_ebitda", "EV/EBITDA", VAL, "Operating valuation", lenders=False, unit="x", note="Ranked by EBITDA/EV"),
    Factor("sector_pe", "Relative P/E vs sector", VAL, "Relative valuation", unit="x", note="P/E divided by the industry median P/E"),
    Factor("roe", "ROE", PROF, "Shareholder profitability", unit="%"),
    Factor("roce", "ROCE", PROF, "Capital efficiency", lenders=False, unit="%", note="EBIT / (total assets - current liabilities)"),
    Factor("roic", "ROIC", PROF, "Return on invested capital", lenders=False, unit="%", note="EBIT x (1 - tax rate) / invested capital"),
    Factor("roa", "ROA", PROF, "Asset profitability (lenders)", non_lenders=False, unit="%", note="Replaces ROCE and ROIC for lenders"),
    Factor("ebitda_margin", "EBITDA margin", PROF, "Operating profitability", lenders=False, unit="%"),
    Factor("net_margin", "Net profit margin", PROF, "Net profitability", unit="%"),
    Factor("revenue_growth", "Revenue growth", GROW, "Business growth", unit="%", note="3Y CAGR"),
    Factor("eps_growth", "EPS growth", GROW, "Earnings growth", unit="%", note="3Y CAGR"),
    Factor("profit_growth", "Net profit growth", GROW, "Profit trend, last 3 years", unit="%", note="3Y CAGR of net profit; a turnaround from loss counts as +100%, a current loss as -100%"),
    Factor("revenue_3q", "Revenue, last 3 quarters", QTR, "Recent sales momentum", unit="%", note="Change from 3 quarters ago to the latest quarter"),
    Factor("profit_3q", "Profit, last 3 quarters", QTR, "Recent profit momentum", unit="%", note="Change in quarterly net profit over 3 quarters, capped at -100% to +200%"),
    Factor("debt_3q", "Debt, last 3 quarters", QTR, "Recent borrowing", benefit=False, lenders=False, unit="%", note="Change in debt over about 9 months as % of equity; balance sheets are half-yearly in India"),
    Factor("debt_to_equity", "Debt to equity", BAL, "Financial leverage", benefit=False, lenders=False, unit="x"),
    Factor("interest_cover", "Interest coverage", BAL, "Debt servicing ability", lenders=False, unit="x", note="Capped at 50x; debt-free counts as 50x"),
    Factor("current_ratio", "Current ratio (liquidity)", BAL, "Short-term liquidity", lenders=False, unit="x", note="Capped at 4x"),
    Factor("debt_3y", "Debt, last 3 years", BAL, "Borrowing trend", benefit=False, lenders=False, unit="%", note="Change in debt over 3 years as % of current equity"),
    Factor("ocf", "Operating cash flow", CASH, "Cash generation", lenders=False, unit="%", note="Operating cash flow / revenue, so firms of any size compare"),
    Factor("fcf", "Free cash flow", CASH, "Cash remaining after capex", lenders=False, unit="%", note="Free cash flow yield: FCF / market cap"),
    Factor("cash_conversion", "Cash conversion", CASH, "Earnings quality", lenders=False, unit="x", note="Operating cash flow / net income over 4 years"),
    Factor("dividend_yield", "Dividend yield", SHR, "Dividend return", unit="%"),
    Factor("promoter", "Promoter holding", OWN, "Ownership", unit="%", note="Yahoo insider holding used as a proxy"),
    Factor("pledge", "Promoter pledging", OWN, "Ownership-related risk", benefit=False, unit="%", note="Not available from the current data source"),
    Factor("institutional", "FII/DII holding", OWN, "Institutional participation", unit="%"),
    Factor("rsi", "RSI (14)", TECH, "Momentum", unit="", note="Best near 55: positive momentum without being overbought"),
    Factor("dma", "50/200 DMA", TECH, "Trend", unit="%", note="Gap between the 50- and 200-day averages"),
    Factor("beta", "Beta", RISK, "Market sensitivity", unit="", note="Dynamic Kalman beta vs NIFTY 50; direction depends on risk profile"),
    Factor("market_cap", "Market capitalization", RISK, "Company size", unit="cr", note="Ranked on log size: larger companies are steadier"),
]
FACTOR_KEYS = [f.key for f in FACTORS]
FACTOR_BY_KEY = {f.key: f for f in FACTORS}

LENDER_PREFIXES = ("Banks", "Credit Services", "Mortgage Finance", "Insurance -", "Financial Conglomerates")
RSI_SWEET_SPOT = 55.0


def is_lender(yahoo_industry: str | None, nse_industry: str | None) -> bool:
    if yahoo_industry:
        return yahoo_industry.startswith(LENDER_PREFIXES)
    return nse_industry == "Financial Services"


def applies(factor: Factor, lender: bool) -> bool:
    return factor.lenders if lender else factor.non_lenders


def _f(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return math.nan
    return x if math.isfinite(x) else math.nan


def _div(a, b):
    a, b = _f(a), _f(b)
    return a / b if not (math.isnan(a) or math.isnan(b) or b == 0) else math.nan


def _pick_back(points: list, days: int):
    """Latest (date, value) and the oldest point at most `days` before it."""
    if len(points) < 2:
        return None, None
    end = pd.Timestamp(points[-1][0])
    older = [p for p in points[:-1] if (end - pd.Timestamp(p[0])).days <= days]
    return points[-1], (older[0] if older else None)


def _change(a, b, lo=-1.0, hi=2.0):
    """(b - a) / |a|, clipped; NaN when a is missing or zero."""
    a, b = _f(a), _f(b)
    if math.isnan(a) or math.isnan(b) or a == 0:
        return math.nan
    return float(np.clip((b - a) / abs(a), lo, hi))


def recent_trends(statements: dict, quarters: dict | None) -> dict:
    """3-year profit and debt trend, and last-3-quarter revenue, profit and debt change."""
    s, q = statements, quarters or {}
    out = {k: math.nan for k in ("profit_growth", "debt_3y", "revenue_3q", "profit_3q", "debt_3q")}
    yrs = s.get("years") or []
    if len(yrs) >= 2:
        i0 = max(0, len(yrs) - 4)                # 3 years back when four reports exist
        n = len(yrs) - 1 - i0
        a, b = _f(s["net_income"][i0]), _f(s["net_income"][-1])
        if not (math.isnan(a) or math.isnan(b)):
            if b <= 0:
                out["profit_growth"] = -1.0
            elif a <= 0:
                out["profit_growth"] = 1.0
            else:
                out["profit_growth"] = (b / a) ** (1 / n) - 1
        d0, d1, eq = _f(s["total_debt"][i0]), _f(s["total_debt"][-1]), _f(s["equity"][-1])
        if not (math.isnan(d0) and math.isnan(d1)) and not math.isnan(eq) and eq > 0:
            d0, d1 = (0.0 if math.isnan(d0) else d0), (0.0 if math.isnan(d1) else d1)
            out["debt_3y"] = (d1 - d0) / eq
    for key, item in (("revenue_3q", "revenue"), ("profit_3q", "net_income")):
        pts = q.get(item) or []
        if len(pts) >= 3:
            out[key] = _change(pts[-3][1], pts[-1][1])
    last, first = _pick_back(q.get("total_debt") or [], 280)
    eqs = q.get("equity") or []
    eq = _f(eqs[-1][1]) if eqs else (_f(s["equity"][-1]) if yrs else math.nan)
    if last and first and not math.isnan(eq) and eq > 0:
        out["debt_3q"] = (_f(last[1]) - _f(first[1])) / eq
    return out


def compute_factors(statements: dict, info: dict, tech: dict, lender: bool, quarters: dict | None = None) -> dict:
    """
    statements: from quality.statements_from_yfinance (oldest year first)
    quarters:   from quality.quarters_from_yfinance (optional)
    info:       Yahoo snapshot fields (trailingPE, priceToBook, ...)
    tech:       {"price", "rsi", "sma50", "sma200", "beta"}
    Returns {"raw": {key: value}, "crit": {key: value}} (NaN when missing or not applicable).
    """
    s = statements
    m = compute_metrics(s, {
        "pe": info.get("trailingPE"), "roe_ttm": info.get("returnOnEquity"),
        "roa_ttm": info.get("returnOnAssets"), "promoter": info.get("heldPercentInsiders"),
        "institutional": info.get("heldPercentInstitutions"),
    })
    last = (lambda k: _f(s[k][-1]) if s.get("years") else math.nan)
    price = _f(tech.get("price")) if not math.isnan(_f(tech.get("price"))) else _f(info.get("currentPrice"))
    raw, crit = {}, {}

    # --- valuation
    eps = _f(info.get("trailingEps"))
    pe = _f(info.get("trailingPE"))
    if math.isnan(eps) and not math.isnan(pe) and pe != 0 and not math.isnan(price):
        eps = price / pe
    ey = _div(eps, price)                       # earnings yield; negative when loss-making
    if math.isnan(eps):
        raw["pe"] = pe
    elif eps > 0 and not math.isnan(price):
        raw["pe"] = price / eps
    else:
        raw["pe"] = math.nan                    # loss-making: no meaningful P/E
    crit["pe"] = ey

    # PEG: inf means "no earnings growth or losses" and ranks worst (capped at 10)
    g = _f(m.get("eps_cagr"))
    if not math.isnan(ey) and ey <= 0:
        peg = math.inf
    elif not math.isnan(raw["pe"]) and not math.isnan(g):
        peg = raw["pe"] / (g * 100) if g > 0 else math.inf
    else:
        peg = math.nan
    raw["peg"] = peg
    crit["peg"] = min(peg, 10.0) if not math.isnan(peg) else math.nan

    pb = _f(info.get("priceToBook"))
    raw["pb"] = pb
    crit["pb"] = (1 / pb if pb > 0 else 0.0) if not math.isnan(pb) else math.nan

    eve = _f(info.get("enterpriseToEbitda"))
    raw["ev_ebitda"] = eve
    crit["ev_ebitda"] = 1 / eve if not math.isnan(eve) and eve != 0 else math.nan

    raw["sector_pe"] = math.nan                 # filled in by add_sector_relative()
    crit["sector_pe"] = math.nan

    # --- profitability
    raw["roe"] = crit["roe"] = _f(m.get("roe"))
    raw["roce"] = crit["roce"] = _f(m.get("roce"))
    tax = _f(last("tax_rate"))
    tax = 0.25 if math.isnan(tax) or not (0 <= tax <= 0.6) else tax
    raw["roic"] = crit["roic"] = _div(_f(last("ebit")) * (1 - tax), last("invested_capital"))
    raw["roa"] = crit["roa"] = _f(m.get("roa"))
    raw["ebitda_margin"] = crit["ebitda_margin"] = _div(last("ebitda"), last("revenue"))
    raw["net_margin"] = crit["net_margin"] = _f(m.get("net_margin_latest"))

    # --- growth
    raw["revenue_growth"] = crit["revenue_growth"] = _f(m.get("revenue_cagr"))
    raw["eps_growth"] = crit["eps_growth"] = g
    for k, v in recent_trends(s, quarters).items():
        raw[k] = v
        crit[k] = float(np.clip(v, -2.0, 2.0)) if k in ("debt_3y", "debt_3q") and not math.isnan(v) else v

    # --- balance sheet
    de = _f(m.get("debt_to_equity"))
    eq = last("equity")
    if not math.isnan(eq) and eq <= 0:
        de = 10.0                               # negative equity: treat as maximally levered
    raw["debt_to_equity"] = de
    crit["debt_to_equity"] = min(de, 10.0) if not math.isnan(de) else math.nan
    ic = _f(m.get("interest_cover")) if m.get("interest_cover") is not None else math.nan
    raw["interest_cover"] = ic
    crit["interest_cover"] = min(ic, 50.0) if not math.isnan(ic) else math.nan
    cr = _div(last("current_assets"), last("current_liabilities"))
    if math.isnan(cr):
        cr = _f(info.get("currentRatio"))
    raw["current_ratio"] = cr
    crit["current_ratio"] = min(cr, 4.0) if not math.isnan(cr) else math.nan

    # --- cash flow
    raw["ocf"] = crit["ocf"] = _div(last("operating_cf"), last("revenue"))
    raw["fcf"] = crit["fcf"] = _div(last("free_cf"), info.get("marketCap"))
    cc = _f(m.get("cash_conversion"))
    ni_sum = sum(v for v in s.get("net_income", []) if v is not None) if s.get("years") else math.nan
    if not math.isnan(cc) and ni_sum <= 0:
        cc = math.nan
    raw["cash_conversion"] = cc
    crit["cash_conversion"] = float(np.clip(cc, -2, 3)) if not math.isnan(cc) else math.nan

    # --- shareholder return
    dy = _div(info.get("dividendRate"), price)
    if math.isnan(dy):
        dy = _f(info.get("trailingAnnualDividendYield"))
    if math.isnan(dy):
        dy = 0.0                                # Yahoo omits the field for non-payers
    raw["dividend_yield"] = crit["dividend_yield"] = dy

    # --- ownership
    raw["promoter"] = crit["promoter"] = _f(info.get("heldPercentInsiders"))
    raw["pledge"] = crit["pledge"] = math.nan   # not in the data source
    raw["institutional"] = crit["institutional"] = _f(info.get("heldPercentInstitutions"))

    # --- technical and risk
    rsi = _f(tech.get("rsi"))
    raw["rsi"] = rsi
    crit["rsi"] = -abs(rsi - RSI_SWEET_SPOT) if not math.isnan(rsi) else math.nan
    gap = _div(tech.get("sma50"), tech.get("sma200"))
    raw["dma"] = crit["dma"] = gap - 1 if not math.isnan(gap) else math.nan
    raw["beta"] = crit["beta"] = _f(tech.get("beta"))   # transformed per risk profile
    mc = _f(info.get("marketCap"))
    raw["market_cap"] = mc
    crit["market_cap"] = math.log(mc) if not math.isnan(mc) and mc > 0 else math.nan

    for k in FACTOR_KEYS:                       # not-applicable factors are blank
        if not applies(FACTOR_BY_KEY[k], lender):
            raw[k] = crit[k] = math.nan
    return {"raw": raw, "crit": crit}


def add_sector_relative(rows: list[dict], industry_key: str = "industry") -> None:
    """
    Fills raw["sector_pe"] = P/E / industry median P/E and crit = E/P
    relative to the industry median E/P (in place). Medians use profitable
    companies only; industries with fewer than 3 of them use the universe median.
    """
    def ey(r):
        return r["factors"]["crit"]["pe"]

    all_ey = [ey(r) for r in rows if not math.isnan(ey(r)) and ey(r) > 0]
    uni_med = float(np.median(all_ey)) if all_ey else math.nan
    by_ind: dict[str, list[float]] = {}
    for r in rows:
        if not math.isnan(ey(r)) and ey(r) > 0:
            by_ind.setdefault(r[industry_key], []).append(ey(r))
    for r in rows:
        vals = by_ind.get(r[industry_key], [])
        med = float(np.median(vals)) if len(vals) >= 3 else uni_med
        r["sector_median_pe"] = 1 / med if med and not math.isnan(med) else math.nan
        e = ey(r)
        if math.isnan(e) or math.isnan(med):
            continue
        r["factors"]["crit"]["sector_pe"] = e / med
        r["factors"]["raw"]["sector_pe"] = (med / e) if e > 0 else math.nan
