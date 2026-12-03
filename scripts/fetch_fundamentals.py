"""
Downloads annual and quarterly statements and company snapshot data for every NIFTY 500
constituent into data/live/fundamentals/ (git-ignored).

    python scripts/fetch_fundamentals.py              # skip files younger than 7 days
    python scripts/fetch_fundamentals.py --max-age 0  # refetch everything
    python scripts/fetch_fundamentals.py --workers 4

Source: Yahoo Finance via yfinance (unofficial; about four annual reports
per company). Fundamentals change quarterly, so a weekly refresh is enough.
Prices are refreshed separately and much more often (scripts/serve.py).
"""

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from neural_capm.data.universe import load_nifty500, DEMO_UNIVERSE  # noqa: E402

OUT_DIR = ROOT / "data" / "live" / "fundamentals"

INFO_FIELDS = [
    "longName", "sector", "industry", "currency", "marketCap", "enterpriseValue", "currentPrice",
    "trailingPE", "forwardPE", "priceToBook", "enterpriseToEbitda", "trailingPegRatio",
    "returnOnEquity", "returnOnAssets", "currentRatio", "debtToEquity",
    "dividendRate", "dividendYield", "trailingAnnualDividendYield", "payoutRatio",
    "heldPercentInsiders", "heldPercentInstitutions", "beta", "trailingEps", "bookValue",
]


def stem(ticker: str) -> str:
    return ticker.replace(".", "_")


def is_fresh(ticker: str, max_age_days: float) -> bool:
    p = OUT_DIR / f"{stem(ticker)}_info.json"
    q = OUT_DIR / f"{stem(ticker)}_q_financials.csv"     # older caches have no quarterly files
    return p.exists() and q.exists() and (time.time() - p.stat().st_mtime) < max_age_days * 86400


def fetch_one(ticker: str, retries: int = 4) -> str:
    delay = 5.0
    for attempt in range(retries):
        try:
            tk = yf.Ticker(ticker)
            info = tk.info or {}
            fin, bs, cf = tk.financials, tk.balance_sheet, tk.cashflow
            s = stem(ticker)
            fin.to_csv(OUT_DIR / f"{s}_financials.csv")
            bs.to_csv(OUT_DIR / f"{s}_balance_sheet.csv")
            cf.to_csv(OUT_DIR / f"{s}_cashflow.csv")
            tk.quarterly_financials.to_csv(OUT_DIR / f"{s}_q_financials.csv")
            tk.quarterly_balance_sheet.to_csv(OUT_DIR / f"{s}_q_balance_sheet.csv")
            payload = {k: info.get(k) for k in INFO_FIELDS}
            payload["_fetched_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            (OUT_DIR / f"{s}_info.json").write_text(json.dumps(payload, indent=1))
            return "ok" if not fin.empty else "ok (no statements)"
        except Exception as e:  # rate limits and transient network errors
            msg = str(e)
            if attempt == retries - 1:
                return f"error: {msg[:120]}"
            time.sleep(delay)
            delay *= 2
    return "error"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age", type=float, default=7.0, help="days before a cached file is refetched")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tickers = list(dict.fromkeys(load_nifty500()["ticker"].tolist() + list(DEMO_UNIVERSE)))
    todo = [t for t in tickers if not is_fresh(t, args.max_age)]
    print(f"{len(tickers)} tickers, {len(todo)} to fetch")

    done = errors = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(fetch_one, t): t for t in todo}
        for f in as_completed(futures):
            t, res = futures[f], f.result()
            done += 1
            if res.startswith("error"):
                errors += 1
                print(f"  {t}: {res}")
            if done % 25 == 0 or done == len(todo):
                print(f"  {done}/{len(todo)} done, {errors} errors", flush=True)
    print("finished")


if __name__ == "__main__":
    main()
