"""Instrument universes: the 12-stock research set and the NIFTY 500."""

from pathlib import Path

import pandas as pd

INDEX_TICKER = "^NSEI"
NIFTY500_CSV = Path(__file__).resolve().parents[3] / "configs" / "universe" / "nifty500.csv"

# ticker -> (company name, sector). Financials are screened with a
# bank-specific checklist (leverage and cash-flow rules do not apply).
DEMO_UNIVERSE: dict[str, tuple[str, str]] = {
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

FINANCIAL_INDUSTRIES = {"Financial Services"}


def is_financial(sector: str) -> bool:
    return sector in ("Financials", *FINANCIAL_INDUSTRIES)


def load_nifty500(path: Path = NIFTY500_CSV) -> pd.DataFrame:
    """
    Official NIFTY 500 constituent list (NSE Indices CSV) with an added
    Yahoo ticker column. Columns: name, industry, symbol, isin, ticker.
    """
    df = pd.read_csv(path)
    df = df.rename(columns={"Company Name": "name", "Industry": "industry", "Symbol": "symbol",
                            "Series": "series", "ISIN Code": "isin"})
    df["symbol"] = df["symbol"].str.strip()
    df["ticker"] = df["symbol"] + ".NS"
    return df[["name", "industry", "symbol", "isin", "ticker"]].reset_index(drop=True)
