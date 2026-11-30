"""Instrument universe used by the demo and the screening pipeline."""

INDEX_TICKER = "^NSEI"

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


def is_financial(sector: str) -> bool:
    return sector == "Financials"
