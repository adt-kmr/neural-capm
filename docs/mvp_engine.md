# Investment Engine MVP: NIFTY 500 TOPSIS Screener

Sorts every NIFTY 500 company on 32 factors, returns the top 10 for the user's risk capacity, and says what to buy, hold or sell and when. Fundamentals drive the ranking (about 90% of the weight); the trend decides the timing.

## Run it

```bash
python scripts/fetch_fundamentals.py   # weekly: annual statements + snapshot for ~500 companies (about 15 minutes, cached)
python scripts/serve.py                # http://localhost:8765, refreshes prices every 15 min in market hours
```

`python scripts/build_mvp.py` does a single build without the server. Output goes to `app/data/mvp/` (git-ignored).

## Pipeline

| Step | Module |
|---|---|
| Universe: official NIFTY 500 list | `configs/universe/nifty500.csv`, `data/universe.py` |
| Prices: one batched daily download, 2 years | `screening/pipeline.py: fetch_prices` |
| Technicals: RSI(14), 50/200 DMA, golden-cross outlook, volatility, Kalman beta vs NIFTY 50 | `signals/technical.py`, `finance/kalman_beta.py` |
| Fundamentals: 4 annual reports, about 5 quarterly results + snapshot fields | `scripts/fetch_fundamentals.py`, `screening/quality.py` |
| 32 factors (25 original, ROA for lenders, 6 size and trend factors) | `screening/factors.py` |
| TOPSIS ranking per risk profile | `screening/topsis.py`, `screening/profiles.py` |
| Risk-capacity filter, buy/hold/sell, timing | `screening/profiles.py`, `screening/recommend.py` |

## Factors

| Group | Factors | Notes |
|---|---|---|
| Valuation | P/E, PEG, P/B, EV/EBITDA, P/E relative to industry | Ranked through yields (E/P, B/P, EBITDA/EV) so losses rank last; no EPS growth makes PEG worst |
| Profitability | ROE, ROCE, ROIC, EBITDA margin, net margin, ROA (lenders only) | |
| Growth | Revenue CAGR, EPS CAGR, net profit CAGR (3 years) | Turnaround from a loss counts as +100%; a current loss as -100% |
| Recent quarters | Revenue, profit and debt over the last 3 quarters | Debt uses half-yearly balance sheets (about 9 months back) |
| Balance sheet | Debt/equity, interest coverage, current ratio (liquidity), debt change over 3 years | Debt change is scaled by equity; not applied to lenders |
| Cash flow | Operating cash flow / revenue, free cash flow yield, cash conversion | Absolute cash flow is scaled so companies of any size compare; not applied to lenders |
| Shareholder return | Dividend yield | |
| Ownership | Promoter holding, promoter pledging, FII/DII holding | Pledging has no data source yet; Yahoo insider share is a proxy for promoter holding |
| Technical | RSI (best near 55), 50/200 DMA gap | |
| Risk | Dynamic (Kalman) beta, market capitalization (log size, larger is better) | Lower is better (Conservative), closest to 1 (Moderate), higher is better (Aggressive) |

Changes from the original list: absolute operating and free cash flow became cash-flow margin and FCF yield (absolute values only reward size); "Sector P/E" became P/E relative to the industry median; ROA was added so lenders are judged on a profitability measure that fits them.

## Coverage of the 20-factor checklist

All 20 are in the engine. Promoter pledging is defined but has no data source yet, so it is skipped in scoring.

| Checklist factor | Engine factor |
|---|---|
| Market capitalization | `market_cap` (also a risk-profile limit) |
| P/E, Sector P/E, P/B, PEG, Dividend yield | `pe`, `sector_pe`, `pb`, `peg`, `dividend_yield` |
| ROE, ROCE, Debt-to-equity, Interest coverage | `roe`, `roce`, `debt_to_equity`, `interest_cover` |
| Liquidity ratio | `current_ratio` |
| Revenue / Profit / Debt, last 3 years | `revenue_growth`, `profit_growth`, `debt_3y` |
| Revenue / Profit / Debt, last 3 quarters | `revenue_3q`, `profit_3q`, `debt_3q` |
| Promoter holding, Promoter pledged % | `promoter` (Yahoo insider proxy), `pledge` (no data) |
| Beta | `beta` (dynamic Kalman beta) |

Used by the engine but not in the checklist: EV/EBITDA, ROIC, ROA (lenders), EBITDA margin, net margin, EPS growth, operating cash flow margin, free cash flow yield, cash conversion, FII/DII holding, RSI, 50/200 DMA gap.

The company page also shows the raw revenue, net profit and debt for the last 3 years and last 3 quarters.

## TOPSIS

1. Winsorize each factor at the 5th and 95th percentiles.
2. Min-max normalize to 0-1 with 1 = best (cost factors flipped). Chosen over vector normalization so stated weights are the weights actually applied.
3. Weighted distances to the ideal (all 1) and anti-ideal (all 0); score = D- / (D+ + D-).
4. Not-applicable factors (EBITDA margin for a bank) score a neutral 0.5; missing data is skipped and weights renormalized. Companies with under 60% of their applicable weight available are not ranked.

Entropy weights (data-driven) are computed alongside as a cross-check and shown on the Weightage Analysis page. The browser re-implements TOPSIS for custom weights; it matches the Python scores to within 0.000002.

## Risk profiles

| | Conservative | Moderate | Aggressive |
|---|---|---|---|
| Max beta | 1.0 | 1.3 | none |
| Max volatility (1Y) | 30% | 40% | none |
| Max debt/equity (non-lenders) | 1.0 | 2.0 | none |
| Min market cap | INR 20,000 Cr | INR 5,000 Cr | none |
| Profitable in latest year | required | required | required |
| Recent quarters weight | 5.5% | 8.9% | 10.6% |
| Heaviest weights | balance sheet, cash flow, valuation | profitability, valuation, growth | growth, profitability, momentum |

## Actions

| Not held | | Held | |
|---|---|---|---|
| Top 10 within risk limits | BUY | Outside risk limits | SELL |
| Top 20%, outside top 10 | WATCH | Bottom 30% | SELL |
| Outside risk limits or bottom 30% | AVOID | Below median and below 200-DMA | SELL |
| Otherwise | NEUTRAL | Top 10 and in an uptrend | ADD |
| | | Otherwise | HOLD |

Timing ("when"): **Now** (50-DMA above 200-DMA, RSI under 70), **On a pullback** (uptrend but RSI 70+), **On golden cross** (cross expected within 30 sessions if the price holds; trigger price shown when within 15%), **Wait for uptrend** otherwise.

## Known limitations

- Yahoo Finance data is delayed and unofficial; about four annual reports per company.
- No bank asset-quality data (NPA, capital adequacy), so lenders are judged on valuation, ROE, ROA, growth and ownership only. Low-base effects can inflate growth (for example YES Bank).
- Promoter pledging is not available from the source.
- Rankings are not backtested yet; this is a screening aid, not investment advice.
