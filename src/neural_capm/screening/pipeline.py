"""
End-to-end MVP pipeline: prices + fundamentals -> 25 factors -> TOPSIS per
risk profile -> risk-capacity filter -> buy/hold/sell with timing.

Used by scripts/build_mvp.py (one-off) and scripts/serve.py (auto-refresh).
"""

import json
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from neural_capm.data.universe import INDEX_TICKER, load_nifty500
from neural_capm.finance.kalman_beta import compute_kalman_beta
from neural_capm.screening.factors import (
    FACTORS, FACTOR_KEYS, FACTOR_BY_KEY, applies, compute_factors, add_sector_relative, is_lender,
)
from neural_capm.screening.profiles import PROFILES, factor_weights, beta_criterion, risk_check
from neural_capm.screening.quality import statements_from_yfinance, quarters_from_yfinance
from neural_capm.screening.recommend import recommend, TOP_N
from neural_capm.screening.topsis import topsis, entropy_weights
from neural_capm.signals.technical import compute_rsi, compute_sma, golden_cross_outlook

ROOT = Path(__file__).resolve().parents[3]
LIVE = ROOT / "data" / "live"
FUND_DIR = LIVE / "fundamentals"
PRICE_DIR = LIVE / "prices"
OUT_DIR = ROOT / "app" / "data" / "mvp"
IST = timezone(timedelta(hours=5, minutes=30))
MIN_COVERAGE = 0.6


# ------------------------------------------------------------------ prices

def fetch_prices(tickers: list[str], period: str = "2y") -> None:
    """One batched download of daily OHLCV for all tickers; writes wide close/volume CSVs."""
    import yfinance as yf

    PRICE_DIR.mkdir(parents=True, exist_ok=True)
    data = yf.download(tickers, period=period, interval="1d", group_by="ticker",
                       auto_adjust=True, progress=False, threads=True)
    close, volume = {}, {}
    for t in tickers:
        try:
            df = data[t]
        except KeyError:
            continue
        close[t] = df["Close"]
        volume[t] = df["Volume"]
    pd.DataFrame(close).to_csv(PRICE_DIR / "close.csv")
    pd.DataFrame(volume).to_csv(PRICE_DIR / "volume.csv")
    (PRICE_DIR / "meta.json").write_text(json.dumps({"fetched_at": datetime.now(IST).isoformat(timespec="seconds")}))


def load_prices() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    close = pd.read_csv(PRICE_DIR / "close.csv", index_col=0, parse_dates=True)
    volume = pd.read_csv(PRICE_DIR / "volume.csv", index_col=0, parse_dates=True)
    meta = json.loads((PRICE_DIR / "meta.json").read_text())
    return close, volume, meta


# ------------------------------------------------------------------ fundamentals

def load_quarters(ticker: str) -> dict:
    s = ticker.replace(".", "_")

    def rd(name):
        try:
            return pd.read_csv(FUND_DIR / f"{s}_{name}.csv", index_col=0)
        except Exception:
            return pd.DataFrame()

    return quarters_from_yfinance(rd("q_financials"), rd("q_balance_sheet"))


def _history(st: dict, q: dict) -> dict:
    """Last 3 years and last 3 quarters of revenue, profit and debt, for display."""
    yrs = (st.get("years") or [])[-3:]
    n = len(yrs)
    return {
        "years": yrs,
        "revenue": (st.get("revenue") or [])[-n:] if n else [],
        "net_income": (st.get("net_income") or [])[-n:] if n else [],
        "total_debt": (st.get("total_debt") or [])[-n:] if n else [],
        "quarters": [d for d, _ in (q.get("revenue") or [])[-3:]],
        "q_revenue": [v for _, v in (q.get("revenue") or [])[-3:]],
        "q_net_income": [v for _, v in (q.get("net_income") or [])[-3:]],
        "q_debt_dates": [d for d, _ in (q.get("total_debt") or [])[-3:]],
        "q_total_debt": [v for _, v in (q.get("total_debt") or [])[-3:]],
    }


def load_fundamentals(ticker: str) -> tuple[dict, dict]:
    s = ticker.replace(".", "_")
    info_p = FUND_DIR / f"{s}_info.json"
    if not info_p.exists():
        return {"years": []}, {}
    info = json.loads(info_p.read_text())

    def rd(name):
        p = FUND_DIR / f"{s}_{name}.csv"
        try:
            return pd.read_csv(p, index_col=0)
        except Exception:
            return pd.DataFrame()

    fin, bs, cf = rd("financials"), rd("balance_sheet"), rd("cashflow")
    if fin.empty:
        return {"years": []}, info
    return statements_from_yfinance(fin, bs, cf), info


# ------------------------------------------------------------------ technicals

def technicals(close: pd.Series, volume: pd.Series, mkt_ret: pd.Series) -> dict:
    close = close.dropna()
    if len(close) < 30:
        return {}
    ret = close.pct_change().dropna()
    aligned = pd.concat([ret.rename("s"), mkt_ret.rename("m")], axis=1, join="inner").dropna()
    beta_series = compute_kalman_beta(aligned["s"], aligned["m"]) if len(aligned) > 60 else pd.Series(dtype=float)
    beta = float(beta_series.iloc[-1]) if len(beta_series) else math.nan
    beta_1y_ago = float(beta_series.iloc[-253]) if len(beta_series) > 253 else math.nan
    gc = golden_cross_outlook(close)
    sma50, sma200 = compute_sma(close, 50).iloc[-1], compute_sma(close, 200).iloc[-1]
    return {
        "price": float(close.iloc[-1]),
        "price_date": str(close.index[-1])[:10],
        "change_1d": float(close.iloc[-1] / close.iloc[-2] - 1) if len(close) > 1 else math.nan,
        "return_3m": float(close.iloc[-1] / close.iloc[-64] - 1) if len(close) > 64 else math.nan,
        "return_1y": float(close.iloc[-1] / close.iloc[-253] - 1) if len(close) > 253 else math.nan,
        "volatility": float(ret.iloc[-252:].std() * np.sqrt(252)),
        "rsi": float(compute_rsi(close).iloc[-1]),
        "sma50": float(sma50), "sma200": float(sma200),
        "beta": beta, "beta_1y_ago": beta_1y_ago,
        "golden": gc,
        "_beta_series": beta_series,
        "avg_value_20d": float((close * volume.reindex(close.index)).iloc[-20:].mean()) if volume is not None else math.nan,
    }


# ------------------------------------------------------------------ build

def _clean(x):
    """JSON-safe: NaN/inf -> None, numpy -> python, recursively."""
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items() if not k.startswith("_")}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not math.isfinite(float(x)) else round(float(x), 6)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def build(write: bool = True) -> dict:
    t0 = time.time()
    uni = load_nifty500()
    close, volume, pmeta = load_prices()
    mkt_ret = close[INDEX_TICKER].dropna().pct_change().dropna()

    rows = []
    for _, u in uni.iterrows():
        t = u["ticker"]
        if t not in close.columns or close[t].dropna().empty:
            continue
        tech = technicals(close[t], volume.get(t), mkt_ret)
        if not tech:
            continue
        st, info = load_fundamentals(t)
        lender = is_lender(info.get("industry"), u["industry"])
        qs = load_quarters(t)
        f = compute_factors(st, info, tech, lender, qs)
        ni = st["net_income"][-1] if st.get("years") else None
        rows.append({
            "symbol": u["symbol"], "ticker": t, "name": info.get("longName") or u["name"],
            "industry": u["industry"], "sub_industry": info.get("industry"), "lender": lender,
            "market_cap": info.get("marketCap"), "net_income": ni,
            "fiscal_years": st.get("years", []),
            "history": _history(st, qs),
            "debt_to_equity": f["raw"]["debt_to_equity"],
            "factors": f, **{k: v for k, v in tech.items() if k != "golden"}, "golden": tech["golden"],
        })
    add_sector_relative(rows)

    idx = [r["symbol"] for r in rows]
    base = pd.DataFrame([r["factors"]["crit"] for r in rows], index=idx)[FACTOR_KEYS].astype(float)
    benefit0 = pd.Series({f.key: f.benefit for f in FACTORS})
    applicable = pd.DataFrame([{k: applies(FACTOR_BY_KEY[k], r['lender']) for k in FACTOR_KEYS} for r in rows], index=idx)

    profiles_out, entropy = {}, None
    for pk, prof in PROFILES.items():
        X = base.copy()
        bcol, bben = zip(*[beta_criterion(b, prof.beta_mode) for b in X["beta"]]) if len(X) else ((), ())
        X["beta"] = list(bcol)
        benefit = benefit0.copy()
        benefit["beta"] = prof.beta_mode != "low"
        w = pd.Series(factor_weights(prof))
        res = topsis(X, w, benefit, applicable=applicable)
        if pk == "moderate":
            entropy = entropy_weights(X, benefit)

        scored = res[res["coverage"] >= MIN_COVERAGE].copy()
        scored["rank"] = scored["closeness"].rank(ascending=False, method="first").astype(int)
        n = len(scored)
        reasons = {r["symbol"]: risk_check(prof, r) for r in rows}
        elig = scored[[not reasons[s] for s in scored.index]].sort_values("closeness", ascending=False)
        elig_rank = {s: i + 1 for i, s in enumerate(elig.index)}

        for r in rows:
            s = r["symbol"]
            entry = {"r_beta": res.loc[s, "r_beta"], "coverage": res.loc[s, "coverage"]}
            if s in scored.index:
                rk = int(scored.loc[s, "rank"])
                entry.update({
                    "closeness": scored.loc[s, "closeness"], "rank": rk,
                    "eligible_rank": elig_rank.get(s), "risk_reasons": reasons[s],
                    "new": recommend(rk, n, elig_rank.get(s), reasons[s], False, r),
                    "held": recommend(rk, n, elig_rank.get(s), reasons[s], True, r),
                })
            else:
                entry.update({"closeness": None, "rank": None, "eligible_rank": None, "risk_reasons": reasons[s],
                              "new": {"action": "NO_DATA", "why": "Not enough fundamental data to score", "timing": None},
                              "held": {"action": "NO_DATA", "why": "Not enough fundamental data to score", "timing": None}})
            r.setdefault("profiles", {})[pk] = entry
        r_cols = [c for c in res.columns if c.startswith("r_") and c != "r_beta"]
        for r in rows:
            r["norm"] = {c[2:]: res.loc[r["symbol"], c] for c in r_cols}

        profiles_out[pk] = {
            "key": pk, "label": prof.label, "description": prof.description,
            "group_weights": prof.group_weights, "factor_weights": factor_weights(prof),
            "beta_mode": prof.beta_mode,
            "limits": {"max_beta": prof.max_beta, "max_volatility": prof.max_volatility,
                       "max_debt_to_equity": prof.max_debt_to_equity, "min_market_cap": prof.min_market_cap,
                       "require_profit": prof.require_profit},
            "scored": n, "eligible": len(elig),
            "top": list(elig.index[:TOP_N]),
        }

    fund_times = [json.loads((FUND_DIR / f"{t.replace('.', '_')}_info.json").read_text()).get("_fetched_at")
                  for t in uni["ticker"] if (FUND_DIR / f"{t.replace('.', '_')}_info.json").exists()]
    fund_times = [x for x in fund_times if x]
    now = datetime.now(IST)
    last_bar = str(close.index[-1])[:10]
    payload = {
        "generated_at": now.isoformat(timespec="seconds"),
        "prices_fetched_at": pmeta.get("fetched_at"),
        "last_bar_date": last_bar,
        "intraday": last_bar == str(now.date()) and _market_open(now),
        "fundamentals_from": min(fund_times) if fund_times else None,
        "fundamentals_to": max(fund_times) if fund_times else None,
        "universe": "NIFTY 500",
        "universe_size": len(uni),
        "covered": len(rows),
        "top_n": TOP_N,
        "min_coverage": MIN_COVERAGE,
        "index": {"name": "NIFTY 50", "close": float(close[INDEX_TICKER].dropna().iloc[-1]),
                  "change_1d": float(close[INDEX_TICKER].dropna().pct_change().iloc[-1])},
        "factors": [f.__dict__ for f in FACTORS],
        "profiles": profiles_out,
        "entropy_weights": entropy.to_dict() if entropy is not None else {},
        "companies": rows,
        "build_seconds": round(time.time() - t0, 1),
    }
    clean = _clean(payload)
    if write:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / "stocks").mkdir(exist_ok=True)
        for r in rows:
            c = close[r["ticker"]].dropna()
            bs = r.get("_beta_series")
            (OUT_DIR / "stocks" / f"{r['symbol']}.json").write_text(json.dumps(_clean({
                "symbol": r["symbol"],
                "dates": [d.strftime("%Y-%m-%d") for d in c.index],
                "close": [round(float(v), 2) for v in c],
                "beta_dates": [d.strftime("%Y-%m-%d") for d in bs.index] if bs is not None and len(bs) else [],
                "beta": [round(float(v), 4) for v in bs] if bs is not None and len(bs) else [],
            }), separators=(",", ":")))
        tmp = OUT_DIR / "screen.json.tmp"
        tmp.write_text(json.dumps(clean, separators=(",", ":")))
        tmp.replace(OUT_DIR / "screen.json")      # atomic swap: readers never see a half-written file
    return clean


def _market_open(now: datetime) -> bool:
    if now.weekday() >= 5:
        return False
    t = now.time()
    return (t.hour, t.minute) >= (9, 15) and (t.hour, t.minute) < (15, 30)


def market_open(now: datetime | None = None) -> bool:
    return _market_open(now or datetime.now(IST))
