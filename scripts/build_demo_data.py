"""
Builds the JSON dataset consumed by the demo dashboard in app/.

Everything shown in the dashboard is computed here from the repository's
own modules (neural_capm.finance, neural_capm.signals) and its committed
results tables, so the demo always reflects the real state of the project.

Usage:
    python scripts/build_demo_data.py
    python -m http.server 8000 --directory app
"""

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from neural_capm.data.loaders import RAW_DIR  # noqa: E402
from neural_capm.finance.capm import compute_static_beta  # noqa: E402
from neural_capm.finance.kalman_beta import compute_kalman_beta  # noqa: E402
from neural_capm.finance.rolling_beta import compute_rolling_beta  # noqa: E402
from neural_capm.signals.technical import trend_snapshot  # noqa: E402
from neural_capm.data.universe import DEMO_UNIVERSE as UNIVERSE, INDEX_TICKER, is_financial  # noqa: E402
from neural_capm.screening import (  # noqa: E402
    TIMEFRAMES, compute_metrics, decide, evaluate_quality, statements_from_yfinance,
)

OUT_DIR = ROOT / "app" / "data"
TABLES = ROOT / "results" / "tables"
LIVE_DIR = ROOT / "data" / "live"
QUALITY_THRESHOLD = 0.65


def _trim_snapshot(snap: dict, df: pd.DataFrame) -> dict:
    def cross(c):
        if c is None:
            return None
        return {k: c[k] for k in ("direction", "bars_ago", "date", "time")} | {"volume_ratio": r(c["volume_ratio"], 3)}

    return {
        "signal": snap["signal"],
        "volume_confirmed": snap["volume_confirmed"],
        "volume_ratio": r(snap["volume_ratio"], 3),
        "volume_mode": snap["volume_mode"],
        "bars": snap["bars"],
        "last_bar": str(df.index[-1])[:16],
        "close": r(df["Close"].iloc[-1], 2),
        "short": {"trend": snap["short"]["trend"], "fast": snap["short"]["fast"], "slow": snap["short"]["slow"],
                  "fast_value": r(snap["short"]["fast_value"], 2), "slow_value": r(snap["short"]["slow_value"], 2),
                  "last_cross": cross(snap["short"]["last_cross"])},
        "long": {"trend": snap["long"]["trend"], "fast": snap["long"]["fast"], "slow": snap["long"]["slow"],
                 "fast_value": r(snap["long"]["fast_value"], 2), "slow_value": r(snap["long"]["slow_value"], 2),
                 "last_cross": cross(snap["long"]["last_cross"])},
    }


def build_decision() -> None:
    """Combines live fundamentals and multi-timeframe bars into app/data/decision.json."""
    meta_path = LIVE_DIR / "meta.json"
    if not meta_path.exists():
        print("  data/live missing - run scripts/fetch_market_data.py to enable the decision page")
        return
    meta = json.loads(meta_path.read_text())
    fdir = LIVE_DIR / "fundamentals"

    def bars(tf, ticker):
        path = LIVE_DIR / "bars" / tf / f"{ticker.replace('.', '_').replace('^', '')}.csv"
        if not path.exists():
            return None
        df = pd.read_csv(path, index_col=0, parse_dates=True).dropna()
        return df if len(df) else None

    rows = []
    for ticker, (name, sector) in UNIVERSE.items():
        print(f"  decision {ticker}")
        stem = ticker.replace(".", "_")
        st = statements_from_yfinance(
            pd.read_csv(fdir / f"{stem}_financials.csv", index_col=0),
            pd.read_csv(fdir / f"{stem}_balance_sheet.csv", index_col=0),
            pd.read_csv(fdir / f"{stem}_cashflow.csv", index_col=0),
        )
        # csv round-trip turns column dates into strings; statements_from_yfinance sorts them as text (ISO dates sort correctly)
        info = json.loads((fdir / f"{stem}_info.json").read_text())
        market = {
            "pe": info.get("trailingPE"), "roe_ttm": info.get("returnOnEquity"), "roa_ttm": info.get("returnOnAssets"),
            "promoter": info.get("heldPercentInsiders"), "institutional": info.get("heldPercentInstitutions"),
        }
        metrics = compute_metrics(st, market)
        quality = evaluate_quality(metrics, financial=is_financial(sector))

        snaps, trimmed = {}, {}
        for tf in TIMEFRAMES:
            df = bars(tf, ticker)
            if df is None:
                continue
            mode = "bars" if tf == "1d" else "time_of_day"
            snaps[tf] = trend_snapshot(df["Close"], df["Volume"], volume_mode=mode)
            trimmed[tf] = _trim_snapshot(snaps[tf], df)

        daily = bars("1d", ticker)
        intraday = bars("5m", ticker)
        last_price = intraday["Close"].iloc[-1] if intraday is not None else daily["Close"].iloc[-1]
        last_time = str((intraday if intraday is not None else daily).index[-1])[:16]
        prev_close = daily["Close"].iloc[-1] if daily is not None else None
        if daily is not None and intraday is not None and str(daily.index[-1].date()) == last_time[:10]:
            prev_close = daily["Close"].iloc[-2]

        rows.append({
            "ticker": ticker, "symbol": ticker.replace(".NS", ""), "name": name, "sector": sector,
            "last_price": r(last_price, 2), "last_time": last_time,
            "change": r(last_price / prev_close - 1) if prev_close else None,
            "quality": quality,
            "fiscal_years": st["years"],
            "timeframes": trimmed,
            "decision": decide(quality["score"], snaps, QUALITY_THRESHOLD),
            "daily": {"dates": [d.strftime("%Y-%m-%d") for d in daily.index],
                      "close": rl(daily["Close"], 2), "volume": rl(daily["Volume"], 0)} if daily is not None else None,
        })

    idx = bars("1d", INDEX_TICKER)
    out = {
        "fetched_at": meta["fetched_at"],
        "source": meta["source"],
        "quality_threshold": QUALITY_THRESHOLD,
        "index": {"name": "NIFTY 50", "last_close": r(idx["Close"].iloc[-1], 2), "date": str(idx.index[-1].date()),
                  "change": r(idx["Close"].iloc[-1] / idx["Close"].iloc[-2] - 1)} if idx is not None else None,
        "stocks": rows,
    }
    (OUT_DIR / "decision.json").write_text(json.dumps(out, separators=(",", ":")))


def load_ohlcv(ticker: str) -> pd.DataFrame:
    path = RAW_DIR / f"{ticker.replace('.', '_')}.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing - run scripts/download_data.py first")
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    return df[["Open", "High", "Low", "Close", "Volume"]].astype(float).sort_index()


def r(x, nd=6):
    """Round for JSON; NaN/inf become null."""
    if x is None:
        return None
    x = float(x)
    return None if not np.isfinite(x) else round(x, nd)


def rl(values, nd=6):
    return [r(v, nd) for v in values]


def read_table(name: str) -> pd.DataFrame | None:
    path = TABLES / name
    return pd.read_csv(path, index_col=0) if path.exists() else None


def count_tests() -> int | None:
    try:
        out = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", str(ROOT / "tests")],
            capture_output=True, text=True, cwd=ROOT, timeout=300,
        ).stdout
        for line in reversed(out.strip().splitlines()):
            if "collected" in line or "tests collected" in line or line.split()[0].isdigit():
                return int(line.split()[0])
    except Exception:
        pass
    return None


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "stocks").mkdir(exist_ok=True)

    index_df = load_ohlcv(INDEX_TICKER)
    mkt_ret = index_df["Close"].pct_change().dropna()

    rows = []
    returns_1y = {}

    for ticker, (name, sector) in UNIVERSE.items():
        print(f"  {ticker}")
        df = load_ohlcv(ticker)
        ret = df["Close"].pct_change().dropna()
        aligned = pd.concat([ret.rename("s"), mkt_ret.rename("m")], axis=1, join="inner").dropna()

        static_beta = compute_static_beta(aligned["s"], aligned["m"])
        rolling = compute_rolling_beta(aligned["s"], aligned["m"], window=250)
        kalman = compute_kalman_beta(aligned["s"], aligned["m"])
        snap = trend_snapshot(df["Close"], df["Volume"])

        close = df["Close"]
        last = close.iloc[-1]
        ret_1y = last / close.iloc[-253] - 1 if len(close) > 253 else None
        ret_1m = last / close.iloc[-22] - 1 if len(close) > 22 else None
        vol_1y = ret.iloc[-252:].std() * np.sqrt(252)
        hi_52, lo_52 = close.iloc[-252:].max(), close.iloc[-252:].min()
        returns_1y[ticker] = ret.iloc[-252:]

        rows.append({
            "ticker": ticker, "symbol": ticker.replace(".NS", ""), "name": name, "sector": sector,
            "last_close": r(last, 2), "last_date": str(close.index[-1].date()),
            "change_1d": r(close.iloc[-1] / close.iloc[-2] - 1),
            "return_1m": r(ret_1m), "return_1y": r(ret_1y), "volatility_1y": r(vol_1y),
            "high_52w": r(hi_52, 2), "low_52w": r(lo_52, 2),
            "avg_volume_20d": r(df["Volume"].iloc[-20:].mean(), 0),
            "static_beta": r(static_beta, 4),
            "rolling_beta": r(rolling.iloc[-1], 4),
            "kalman_beta": r(kalman.iloc[-1], 4),
            "kalman_beta_1y_ago": r(kalman.iloc[-253], 4) if len(kalman) > 253 else None,
            "snapshot": snap,
        })

        rolling_full = rolling.reindex(aligned.index)
        kalman_full = kalman.reindex(aligned.index)
        stock_payload = {
            "ticker": ticker,
            "price": {
                "dates": [d.strftime("%Y-%m-%d") for d in df.index],
                "close": rl(df["Close"], 2),
                "volume": rl(df["Volume"], 0),
            },
            "beta": {
                "dates": [d.strftime("%Y-%m-%d") for d in aligned.index],
                "stock_ret": rl(aligned["s"], 6),
                "mkt_ret": rl(aligned["m"], 6),
                "rolling": rl(rolling_full, 4),
                "kalman": rl(kalman_full, 4),
                "static": r(static_beta, 4),
            },
        }
        out = OUT_DIR / "stocks" / f"{ticker.replace('.', '_')}.json"
        out.write_text(json.dumps(stock_payload, separators=(",", ":")))

    corr = pd.DataFrame(returns_1y).corr()

    p1 = read_table("phase1_baseline_comparison.csv")
    dm = read_table("phase1_dm_significance.csv")
    p2 = read_table("phase2_lstm_vs_persistence.csv")

    def table(df):
        if df is None:
            return None
        df = df.copy()
        df.index.name = "ticker"
        return json.loads(df.reset_index().to_json(orient="records"))

    idx_close = index_df["Close"]
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_start": str(idx_close.index[0].date()),
        "data_end": str(idx_close.index[-1].date()),
        "n_trading_days": int(len(idx_close)),
        "test_count": count_tests(),
        "index": {
            "ticker": INDEX_TICKER, "name": "NIFTY 50",
            "dates": [d.strftime("%Y-%m-%d") for d in idx_close.index],
            "close": rl(idx_close, 2),
            "last_close": r(idx_close.iloc[-1], 2),
            "change_1d": r(idx_close.iloc[-1] / idx_close.iloc[-2] - 1),
            "return_1y": r(idx_close.iloc[-1] / idx_close.iloc[-253] - 1),
        },
        "universe": rows,
        "correlation": {"tickers": list(corr.columns), "matrix": [rl(row, 3) for row in corr.values]},
        "phase1": table(p1),
        "phase1_dm": table(dm),
        "phase2": table(p2),
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, separators=(",", ":")))
    build_decision()
    print(f"wrote {OUT_DIR}")


if __name__ == "__main__":
    main()
