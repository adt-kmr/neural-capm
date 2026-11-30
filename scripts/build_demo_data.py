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

OUT_DIR = ROOT / "app" / "data"
TABLES = ROOT / "results" / "tables"
INDEX_TICKER = "^NSEI"

UNIVERSE = {
    "RELIANCE.NS": ("Reliance Industries", "Energy"),
    "TCS.NS": ("Tata Consultancy Services", "Information Technology"),
    "HDFCBANK.NS": ("HDFC Bank", "Financials"),
    "INFY.NS": ("Infosys", "Information Technology"),
    "ICICIBANK.NS": ("ICICI Bank", "Financials"),
    "HINDUNILVR.NS": ("Hindustan Unilever", "Consumer Staples"),
    "ITC.NS": ("ITC", "Consumer Staples"),
    "LT.NS": ("Larsen & Toubro", "Industrials"),
    "SBIN.NS": ("State Bank of India", "Financials"),
    "BHARTIARTL.NS": ("Bharti Airtel", "Communication Services"),
    "MARUTI.NS": ("Maruti Suzuki", "Consumer Discretionary"),
    "SUNPHARMA.NS": ("Sun Pharmaceutical", "Health Care"),
}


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
    print(f"wrote {OUT_DIR}")


if __name__ == "__main__":
    main()
