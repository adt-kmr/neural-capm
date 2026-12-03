"""
Fundamental quality checklist ("what to buy").

Input is a small, source-independent dict of annual line items (oldest
year first) plus a few market snapshot values, so the same rules work
whether the numbers come from Yahoo Finance, exchange filings or a vendor.

Each rule returns "pass", "fail" or "na" (not applicable or missing data).
The quality score is passes / applicable rules.

Banks and other financials use a separate rule set: debt is their raw
material, so leverage, ROCE, interest coverage and cash-flow rules are
replaced by return on assets.
"""

from dataclasses import dataclass, asdict
import math

import pandas as pd

LINE_ITEMS = {
    # key: (statement, candidate row names in priority order)
    "revenue": ("financials", ["Total Revenue", "Operating Revenue"]),
    "operating_income": ("financials", ["Operating Income"]),
    "net_income": ("financials", ["Net Income Common Stockholders", "Net Income"]),
    "ebit": ("financials", ["EBIT"]),
    "interest_expense": ("financials", ["Interest Expense", "Interest Expense Non Operating"]),
    "diluted_eps": ("financials", ["Diluted EPS", "Basic EPS"]),
    "total_debt": ("balance_sheet", ["Total Debt"]),
    "equity": ("balance_sheet", ["Stockholders Equity", "Common Stock Equity"]),
    "total_assets": ("balance_sheet", ["Total Assets"]),
    "current_liabilities": ("balance_sheet", ["Current Liabilities"]),
    "operating_cf": ("cashflow", ["Operating Cash Flow"]),
    "free_cf": ("cashflow", ["Free Cash Flow"]),
    "ebitda": ("financials", ["EBITDA", "Normalized EBITDA"]),
    "tax_rate": ("financials", ["Tax Rate For Calcs"]),
    "current_assets": ("balance_sheet", ["Current Assets"]),
    "invested_capital": ("balance_sheet", ["Invested Capital"]),
}


@dataclass
class QualityThresholds:
    roe_min: float = 0.15
    roce_min: float = 0.15
    margin_drop_max: float = 0.01       # margin may not fall more than 1 percentage point over the window
    revenue_cagr_min: float = 0.10
    eps_cagr_min: float = 0.10
    debt_to_equity_max: float = 1.0
    interest_cover_min: float = 3.0
    cash_conversion_min: float = 0.8    # operating cash flow / net income, summed over the window
    fcf_positive_share_min: float = 0.6  # e.g. 3 of 4 years
    pe_max: float = 40.0
    peg_max: float = 1.5
    promoter_min: float = 0.40
    institutional_min: float = 0.25
    roa_min: float = 0.01               # financials only


def _clean(x):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def statements_from_yfinance(financials: pd.DataFrame, balance_sheet: pd.DataFrame, cashflow: pd.DataFrame) -> dict:
    """
    Converts yfinance annual statements (rows = line items, columns = fiscal
    year ends, newest first) to {"years": [...], item: [values oldest->newest]}.
    Years with no revenue are dropped.
    """
    frames = {"financials": financials, "balance_sheet": balance_sheet, "cashflow": cashflow}
    cols = sorted(financials.columns)
    out = {"years": [], **{k: [] for k in LINE_ITEMS}}
    for col in cols:
        row = {}
        for key, (stmt, names) in LINE_ITEMS.items():
            df = frames[stmt]
            val = None
            for name in names:
                if name in df.index and col in df.columns:
                    val = _clean(df.at[name, col])
                    if val is not None:
                        break
            row[key] = val
        if row["revenue"] is None:
            continue
        out["years"].append(str(pd.Timestamp(col).date()))
        for k in LINE_ITEMS:
            out[k].append(row[k])
    return out


def _series(df: pd.DataFrame, names: list[str]) -> list[tuple[str, float]]:
    """[(date, value)] oldest first for the first row name present, skipping blanks."""
    if df is None or df.empty:
        return []
    for name in names:
        if name in df.index:
            out = [(str(pd.Timestamp(c).date()), _clean(df.at[name, c])) for c in sorted(df.columns)]
            out = [(d, v) for d, v in out if v is not None]
            if out:
                return out
    return []


def quarters_from_yfinance(q_financials: pd.DataFrame, q_balance_sheet: pd.DataFrame) -> dict:
    """
    Quarterly revenue and net profit, plus balance-sheet debt and equity.
    Indian companies publish balance sheets half-yearly, so the quarterly
    balance sheet usually has one point per six months.
    Returns {item: [(date, value), ...]} oldest first.
    """
    return {
        "revenue": _series(q_financials, LINE_ITEMS["revenue"][1]),
        "net_income": _series(q_financials, LINE_ITEMS["net_income"][1]),
        "total_debt": _series(q_balance_sheet, LINE_ITEMS["total_debt"][1]),
        "equity": _series(q_balance_sheet, LINE_ITEMS["equity"][1]),
    }


def _cagr(first, last, years):
    if first is None or last is None or years <= 0 or first <= 0 or last <= 0:
        return None
    return (last / first) ** (1 / years) - 1


def _ratio(a, b):
    return None if a is None or b is None or b == 0 else a / b


def compute_metrics(statements: dict, market: dict) -> dict:
    """
    statements: output of statements_from_yfinance (oldest year first).
    market: {"pe", "roe_ttm", "roa_ttm", "promoter", "institutional"} (fractions; any may be None).
    """
    s = statements
    n = len(s["years"])
    last = lambda k: s[k][-1] if n else None  # noqa: E731
    span = n - 1

    eq = [e for e in s["equity"][-2:] if e is not None]
    avg_equity = sum(eq) / len(eq) if eq else None
    roe = _ratio(last("net_income"), avg_equity)
    if roe is None:
        roe = _clean(market.get("roe_ttm"))

    cap_employed = None
    if last("total_assets") is not None and last("current_liabilities") is not None:
        cap_employed = last("total_assets") - last("current_liabilities")
    roce = _ratio(last("ebit"), cap_employed)

    def margins(num_key):
        return [_ratio(a, b) for a, b in zip(s[num_key], s["revenue"])]

    op_m, net_m = margins("operating_income"), margins("net_income")

    def change(series):
        vals = [v for v in series if v is not None]
        return vals[-1] - vals[0] if len(vals) >= 2 else None

    eps_cagr = _cagr(s["diluted_eps"][0], s["diluted_eps"][-1], span) if n >= 2 else None
    pe = _clean(market.get("pe"))
    peg = None
    if pe is not None and eps_cagr is not None and eps_cagr > 0:
        peg = pe / (eps_cagr * 100)

    interest = last("interest_expense")
    interest = abs(interest) if interest is not None else None
    if interest == 0:
        interest_cover = math.inf
    else:
        interest_cover = _ratio(last("ebit"), interest)

    ocf = [v for v in s["operating_cf"] if v is not None]
    ni = [v for v, o in zip(s["net_income"], s["operating_cf"]) if v is not None and o is not None]
    cash_conv = _ratio(sum(ocf), sum(ni)) if ocf and ni and len(ocf) == len(ni) else None

    fcf = [v for v in s["free_cf"] if v is not None]
    fcf_share = sum(1 for v in fcf if v > 0) / len(fcf) if fcf else None

    return {
        "years": s["years"],
        "roe": roe,
        "roce": roce,
        "op_margin_latest": op_m[-1] if n else None,
        "op_margin_change": change(op_m),
        "net_margin_latest": net_m[-1] if n else None,
        "net_margin_change": change(net_m),
        "revenue_cagr": _cagr(s["revenue"][0], s["revenue"][-1], span) if n >= 2 else None,
        "eps_cagr": eps_cagr,
        "debt_to_equity": _ratio(last("total_debt"), last("equity")),
        "interest_cover": interest_cover,
        "cash_conversion": cash_conv,
        "fcf_positive_share": fcf_share,
        "fcf_positive_years": sum(1 for v in fcf if v > 0) if fcf else None,
        "fcf_years": len(fcf),
        "pe": pe,
        "peg": peg,
        "roa": _clean(market.get("roa_ttm")),
        "promoter": _clean(market.get("promoter")),
        "institutional": _clean(market.get("institutional")),
    }


def _rule(key, group, label, value, threshold_text, ok, display=None):
    if value is None or ok is None:
        status = "na"
    else:
        status = "pass" if ok else "fail"
    return {"key": key, "group": group, "label": label, "value": value,
            "display": display, "threshold": threshold_text, "status": status}


def _pct(v, d=1):
    return None if v is None else f"{v * 100:.{d}f}%"


def _pp(v):
    return None if v is None else f"{v * 100:+.1f} pp"


def evaluate_quality(metrics: dict, financial: bool, t: QualityThresholds | None = None) -> dict:
    """Applies the checklist; returns {"rules": [...], "passed", "applicable", "score"}."""
    t = t or QualityThresholds()
    m = metrics
    n_years = len(m["years"])
    window = f"{n_years - 1}Y" if n_years >= 2 else "n/a"
    P, G, B, V = "Profitability", "Growth", "Balance sheet and cash flow", "Valuation and ownership"
    R = []

    def ge(v, x):
        return None if v is None else v >= x

    def le(v, x):
        return None if v is None else v <= x

    R.append(_rule("roe", P, "Return on equity", m["roe"], f"> {t.roe_min:.0%}", ge(m["roe"], t.roe_min), _pct(m["roe"])))
    if financial:
        R.append(_rule("roa", P, "Return on assets", m["roa"], f"> {t.roa_min:.0%}", ge(m["roa"], t.roa_min), _pct(m["roa"], 2)))
    else:
        R.append(_rule("roce", P, "Return on capital employed", m["roce"], f"> {t.roce_min:.0%}", ge(m["roce"], t.roce_min), _pct(m["roce"])))
        R.append(_rule("op_margin", P, f"Operating margin trend ({window})", m["op_margin_change"],
                       f"Not down > {t.margin_drop_max * 100:.0f} pp", ge(m["op_margin_change"], -t.margin_drop_max),
                       None if m["op_margin_latest"] is None else f"{_pct(m['op_margin_latest'])} ({_pp(m['op_margin_change'])})"))
    R.append(_rule("net_margin", P, f"Net margin trend ({window})", m["net_margin_change"],
                   f"Not down > {t.margin_drop_max * 100:.0f} pp", ge(m["net_margin_change"], -t.margin_drop_max),
                   None if m["net_margin_latest"] is None else f"{_pct(m['net_margin_latest'])} ({_pp(m['net_margin_change'])})"))

    R.append(_rule("revenue_cagr", G, f"Revenue CAGR ({window})", m["revenue_cagr"], f"> {t.revenue_cagr_min:.0%}",
                   ge(m["revenue_cagr"], t.revenue_cagr_min), _pct(m["revenue_cagr"])))
    R.append(_rule("eps_cagr", G, f"EPS CAGR ({window})", m["eps_cagr"], f"> {t.eps_cagr_min:.0%}",
                   ge(m["eps_cagr"], t.eps_cagr_min), _pct(m["eps_cagr"])))

    if not financial:
        R.append(_rule("debt_to_equity", B, "Debt to equity", m["debt_to_equity"], f"< {t.debt_to_equity_max:.1f}",
                       le(m["debt_to_equity"], t.debt_to_equity_max),
                       None if m["debt_to_equity"] is None else f"{m['debt_to_equity']:.2f}"))
        ic = m["interest_cover"]
        R.append(_rule("interest_cover", B, "Interest coverage", None if ic is None else (1e9 if math.isinf(ic) else ic),
                       f"> {t.interest_cover_min:.0f}x", ge(ic, t.interest_cover_min),
                       None if ic is None else ("No interest" if math.isinf(ic) else f"{ic:.1f}x")))
        R.append(_rule("cash_conversion", B, "Operating cash flow / net income", m["cash_conversion"],
                       f"> {t.cash_conversion_min:.1f}", ge(m["cash_conversion"], t.cash_conversion_min),
                       None if m["cash_conversion"] is None else f"{m['cash_conversion']:.2f}"))
        R.append(_rule("fcf", B, "Free cash flow positive", m["fcf_positive_share"],
                       f"In {t.fcf_positive_share_min:.0%} of years", ge(m["fcf_positive_share"], t.fcf_positive_share_min),
                       None if m["fcf_positive_years"] is None else f"{m['fcf_positive_years']} of {m['fcf_years']} years"))

    R.append(_rule("pe", V, "Price to earnings", m["pe"], f"< {t.pe_max:.0f}", le(m["pe"], t.pe_max),
                   None if m["pe"] is None else f"{m['pe']:.1f}"))
    peg_ok = le(m["peg"], t.peg_max)
    peg_val = m["peg"]
    if peg_val is None and m["pe"] is not None and m["eps_cagr"] is not None and m["eps_cagr"] <= 0:
        peg_ok, peg_val = False, float("nan")   # no earnings growth: PEG undefined, counts as a fail
    R.append(_rule("peg", V, "PEG ratio", None if peg_val is None else peg_val, f"< {t.peg_max:.1f}", peg_ok,
                   "No EPS growth" if peg_val is not None and math.isnan(peg_val) else (None if m["peg"] is None else f"{m['peg']:.2f}")))
    R.append(_rule("promoter", V, "Promoter / insider holding", m["promoter"], f"> {t.promoter_min:.0%}",
                   ge(m["promoter"], t.promoter_min), _pct(m["promoter"])))
    R.append(_rule("institutional", V, "Institutional holding", m["institutional"], f"> {t.institutional_min:.0%}",
                   ge(m["institutional"], t.institutional_min), _pct(m["institutional"])))

    for r in R:  # JSON-safe values
        if isinstance(r["value"], float) and (math.isnan(r["value"]) or math.isinf(r["value"])):
            r["value"] = None

    applicable = [r for r in R if r["status"] != "na"]
    passed = sum(1 for r in applicable if r["status"] == "pass")
    return {
        "rules": R,
        "passed": passed,
        "applicable": len(applicable),
        "score": passed / len(applicable) if applicable else None,
        "ruleset": "financials" if financial else "standard",
        "thresholds": asdict(t),
    }
