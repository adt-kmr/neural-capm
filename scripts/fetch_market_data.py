"""
Downloads the latest (delayed) market data and fundamentals used by the
"What and When to Buy" decision page, into data/live/ (git-ignored).

    python scripts/fetch_market_data.py
    python scripts/build_demo_data.py

Source: Yahoo Finance via yfinance. Intraday history limits: 5m and 15m
cover about 60 days, 1h about 2 years. Bars that have not closed yet are
dropped so a signal never fires on a partial bar.

This is a stand-in for the broker feed planned in roadmap phase 2.
"""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from neural_capm.data.universe import DEMO_UNIVERSE, INDEX_TICKER  # noqa: E402

LIVE_DIR = ROOT / "data" / "live"
IST = timezone(timedelta(hours=5, minutes=30))

# timeframe -> (yfinance interval, period, bar length)
INTERVALS = {
    "5m": ("5m", "60d", timedelta(minutes=5)),
    "15m": ("15m", "60d", timedelta(minutes=15)),
    "1h": ("60m", "730d", timedelta(hours=1)),
    "1d": ("1d", "3y", None),
}
MARKET_CLOSE = (15, 30)

INFO_FIELDS = [
    "trailingPE", "returnOnEquity", "returnOnAssets", "heldPercentInsiders",
    "heldPercentInstitutions", "priceToBook", "marketCap", "currency", "longName",
]


def drop_unfinished(df: pd.DataFrame, bar: timedelta | None, now: datetime) -> pd.DataFrame:
    """df index and `now` are both naive IST times."""
    if df.empty:
        return df
    if bar is None:  # daily: today's bar is unfinished until the close
        close_time = now.replace(hour=MARKET_CLOSE[0], minute=MARKET_CLOSE[1], second=0, microsecond=0)
        if df.index[-1].date() == now.date() and now < close_time:
            return df.iloc[:-1]
        return df
    return df[(df.index + bar) <= now]


def fetch_bars(tickers: list[str], now: datetime) -> None:
    for tf, (interval, period, bar) in INTERVALS.items():
        out_dir = LIVE_DIR / "bars" / tf
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"bars {tf}")
        data = yf.download(tickers, interval=interval, period=period, group_by="ticker",
                           auto_adjust=True, progress=False, threads=True)
        for t in tickers:
            try:
                df = data[t].dropna(how="all")
            except KeyError:
                print(f"  {t}: no data")
                continue
            df = df[["Open", "High", "Low", "Close", "Volume"]]
            if df.index.tz is not None:
                df.index = df.index.tz_convert(IST).tz_localize(None)
            df = drop_unfinished(df, bar, now.replace(tzinfo=None))
            df.to_csv(out_dir / f"{t.replace('.', '_').replace('^', '')}.csv")
            print(f"  {t}: {len(df)} bars, last {df.index[-1] if len(df) else '-'}")


def fetch_fundamentals(tickers: list[str]) -> None:
    out_dir = LIVE_DIR / "fundamentals"
    out_dir.mkdir(parents=True, exist_ok=True)
    for t in tickers:
        print(f"fundamentals {t}")
        tk = yf.Ticker(t)
        stem = t.replace(".", "_")
        tk.financials.to_csv(out_dir / f"{stem}_financials.csv")
        tk.balance_sheet.to_csv(out_dir / f"{stem}_balance_sheet.csv")
        tk.cashflow.to_csv(out_dir / f"{stem}_cashflow.csv")
        info = tk.info or {}
        (out_dir / f"{stem}_info.json").write_text(json.dumps({k: info.get(k) for k in INFO_FIELDS}, indent=1))


def main() -> None:
    now = datetime.now(IST)
    tickers = list(DEMO_UNIVERSE)
    fetch_bars(tickers + [INDEX_TICKER], now)
    fetch_fundamentals(tickers)
    (LIVE_DIR / "meta.json").write_text(json.dumps({
        "fetched_at": now.isoformat(timespec="seconds"),
        "source": "Yahoo Finance (delayed)",
    }, indent=1))
    print(f"wrote {LIVE_DIR}")


if __name__ == "__main__":
    main()
