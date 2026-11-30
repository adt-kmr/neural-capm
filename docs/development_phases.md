# Development Phases: From Research Platform to NIFTY 500 Screener

This document turns the project vision into an ordered build plan. Each phase lists what it delivers, how to build it, how to know it is done, and what can go wrong.

## The vision in one paragraph

Screen all 500 stocks in the NIFTY 500 without reading charts or annual reports. Two independent screens answer two questions:

| Question | Screen | Inputs | Update frequency |
|---|---|---|---|
| **What to buy** | Fundamental quality checklist (ROE, ROCE, margins, growth, leverage, cash flow, valuation, ownership) | Quarterly and annual financials, shareholding pattern | Quarterly |
| **When to buy** | Trend screen: 5/20 SMA crossover (short-term trend) and 50/200 SMA crossover (long-term trend), confirmed by volume, on 5m, 15m, 1h and 1D bars | Live and historical OHLCV | Every bar close |

The existing research code (Kalman and rolling beta, significance testing) becomes a **risk overlay**: it tells you how much market risk each candidate carries, which drives position size.

## Where the project stands today (Phase 0, complete)

| Area | State |
|---|---|
| Universe | 12 NIFTY 50 stocks plus the NIFTY 50 index, daily OHLCV for 2015 to 2024 (Yahoo Finance) |
| Research | Static, rolling and Kalman beta; Diebold-Mariano tests; LSTM beta model (does not beat persistence) |
| Signal core | `src/neural_capm/signals/technical.py`: SMA, crossover detection, volume ratio, trend snapshot. Timeframe-agnostic, no lookahead, 8 tests |
| Demo | `app/`: static terminal UI (overview, trend screener with as-of replay and historical signal evidence, instrument view, beta lab, market structure, research results, fundamentals checklist, roadmap). Data exported by `scripts/build_demo_data.py` |
| Gaps | No NIFTY 500 universe, no intraday data, no fundamentals, no backend, no live feed, no alerts |

## Phase map and dependencies

```
Phase 1  Universe and EOD data platform
   |
   +--> Phase 2  Intraday market data ----> Phase 3  Multi-timeframe trend engine --+
   |                                                                                 |
   +--> Phase 4  Fundamental quality screen -----------------------------------------+--> Phase 5  Ranking and risk overlay
                                                                                                    |
                                                                         Phase 6  Service layer and live UI
                                                                                                    |
                                                                         Phase 7  Validation and paper trading
                                                                                                    |
                                                                         Phase 8  Production and compliance
```

Phases 2-3 and Phase 4 are independent and can run in parallel after Phase 1. The research track (Bayesian beta, graph-temporal beta, portfolio backtest) continues on its own schedule and plugs into Phase 5.

Rough effort for one developer working part-time is shown per phase. Treat it as an order of magnitude, not a commitment.

---

## Phase 1: NIFTY 500 universe and end-of-day data platform

**Goal:** a reliable, adjusted daily history for every NIFTY 500 stock, refreshed automatically after each session.
**Effort:** 2 to 3 weeks.

### Deliverables
1. **Instrument master** (`neural_capm/data/universe.py`)
   - Load constituents from the official NIFTY 500 list published by NSE Indices (CSV with company name, industry, symbol, series, ISIN).
   - Store ISIN as the permanent key. Symbols change after renames and mergers; ISINs do not.
   - Keep membership history with `valid_from` and `valid_to` dates. The index is reconstituted twice a year (March and September), and a backtest that only uses today's members has survivorship bias.
   - Map each ISIN to the identifiers every source needs: NSE symbol, Yahoo ticker (`SYMBOL.NS`), broker instrument token (Phase 2).
2. **Storage layer**
   - Research: Parquet files partitioned by symbol, queried with DuckDB. Fast, zero setup, fits the current notebook workflow.
   - Service (from Phase 6): PostgreSQL with TimescaleDB hypertables. Use the same schema so the switch is a loader change.
   - Core tables: `instruments(isin, symbol, name, industry, sector, listing_date)`, `index_membership(index, isin, valid_from, valid_to)`, `bars_1d(isin, date, open, high, low, close, volume, adj_factor)`, `corporate_actions(isin, ex_date, type, ratio, amount)`.
3. **Daily ingestion job** (`scripts/ingest_eod.py`)
   - Primary source: NSE bhavcopy (the official end-of-day file for all listed securities). Fallback: Yahoo Finance via `yfinance`, which the project already uses.
   - Runs once a day after market close (for example 18:30 IST) using APScheduler, cron or Windows Task Scheduler.
   - Idempotent: re-running a date overwrites that date only.
4. **Corporate action adjustment**
   - Splits and bonuses change price and volume. Store raw prices and a cumulative adjustment factor; compute adjusted series on read. SMAs on unadjusted prices produce false crossovers on split dates.
5. **Data quality checks** (run after each ingest and fail loudly)
   - Missing trading days against the NSE holiday calendar.
   - Zero or negative prices, `high < low`, close outside `[low, high]`.
   - Day-over-day moves above 20% with no matching corporate action (flag for review).
   - Volume of exactly zero on a trading day for a liquid stock.

### Implementation notes
- Generalise `scripts/download_data.py` and `neural_capm/data/loaders.py` from 12 hard-coded tickers to the instrument master. Keep `load_price_series(ticker)` as a compatibility wrapper so existing notebooks and tests still pass.
- Backfill at least 3 years of daily history. The 200-day SMA needs 200 sessions of warm-up, and backtests need several market regimes.

### Done when
- All current NIFTY 500 members have adjusted daily bars with no gaps across the last 3 years.
- A historical membership table exists and a test proves a backtest on a past date uses that date's constituents.
- The daily job runs unattended for one week with all quality checks passing or producing explained flags.

### Risks
- NSE website endpoints change format and block automated clients. Keep the Yahoo fallback and cache raw files.
- Yahoo data has occasional bad ticks. Cross-check closes between the two sources and log disagreements.

---

## Phase 2: Intraday market data

**Goal:** live and historical 5-minute, 15-minute and 1-hour bars for all 500 stocks.
**Effort:** 3 to 4 weeks.

### Deliverables
1. **Broker adapter** (`neural_capm/marketdata/brokers/`)
   - A small interface with two implementations, so you are not locked to one broker:
     ```python
     class MarketDataSource(Protocol):
         def instruments(self) -> pd.DataFrame: ...
         def historical_bars(self, token, interval, start, end) -> pd.DataFrame: ...
         def subscribe(self, tokens: list[int], on_tick: Callable[[Tick], None]) -> None: ...
     ```
   - **Zerodha Kite Connect**: paid API subscription; WebSocket ticker supports thousands of instruments per connection in "quote" or "full" mode; historical candle API with per-request date-range limits for minute data.
   - **Upstox API**: WebSocket market-data feed (protobuf messages) and historical candle endpoints.
   - Check each broker's current pricing, rate limits and instrument caps before building; they change.
   - API keys and access tokens live in `.env` (already git-ignored). Broker access tokens expire daily, so the login flow must be repeated each morning. Automate the token refresh only through the broker's supported login flow.
2. **Bar builder** (`neural_capm/marketdata/bars.py`)
   - Aggregates ticks into 1-minute bars, then resamples 1m into 5m, 15m and 1h. Building every timeframe from the same 1m base keeps them consistent.
   - Volume per bar is the change in cumulative day volume between the first and last tick of the bar (the feed reports cumulative volume, not per-trade size).
   - Bar boundaries are anchored to the 09:15 IST open. Hourly bars run 09:15-10:15, ..., 14:15-15:15, and a short final bar 15:15-15:30. Document this choice; other conventions shift every crossover.
   - A bar is **final** only when its end time passes. Partial bars may be shown in the UI but must never trigger a signal (signals on partial bars repaint).
3. **Market calendar**: NSE trading holidays, special sessions (for example Muhurat trading), and pre-open (09:00-09:15), which is excluded from bars.
4. **Historical intraday backfill**: enough bars to warm up the slowest SMA on each timeframe:

   | Timeframe | Bars per session | 200 bars covers | Backfill target |
   |---|---|---|---|
   | 5m | 75 | about 3 sessions | 30 sessions |
   | 15m | 25 | about 8 sessions | 60 sessions |
   | 1h | 7 | about 29 sessions | 120 sessions |
   | 1D | 1 | about 10 months | 3 years (Phase 1) |

5. **Live state store**: Redis holding the last completed bar and the in-progress bar per `(isin, timeframe)`, plus a stream of bar-close events for Phase 3 to consume.

### Done when
- Bars rebuilt from a recorded day of ticks match the broker's own historical candles for the same day (OHLC exact, volume within a small tolerance).
- A full session runs with 500 subscribed instruments, with no dropped bars and reconnection tested by killing the socket mid-session.

### Risks
- Feed disconnects mid-session. Reconnect with backoff, then fill the gap from the historical API.
- Tick volume is noisy around auctions. Exclude the pre-open and closing-session auction prints from regular bars.

---

## Phase 3: Multi-timeframe trend engine ("when to buy")

**Goal:** on every bar close, update each stock's short- and long-term trend state on each timeframe and emit signals.
**Effort:** 3 weeks.

### Deliverables
1. **Incremental indicator state** (`neural_capm/signals/engine.py`)
   - Recomputing a 200-bar SMA from scratch on every bar is wasteful. Keep a ring buffer and running sum per `(isin, timeframe, window)`, so each update costs O(1).
   - Reuse `compute_sma`, `detect_crossovers` and `trend_snapshot` from `signals/technical.py` as the reference implementation. A test must show the incremental engine and the batch functions give identical output on the same bars.
2. **Volume confirmation that respects time of day**
   - The demo compares a bar's volume with the previous 20 bars. That works on daily bars but not intraday, because intraday volume is U-shaped: heavy at the open and close, light at midday. A 10:00 bar always looks "low" next to the 09:15 bar.
   - For intraday timeframes, compare each bar with the **average volume of the same time slot over the last N sessions** (for example the 11:15-11:30 bar against the last 20 sessions' 11:15-11:30 bars). Keep the 20-bar rule for 1D.
   - Make the multiple configurable per timeframe (default 1.5x).
3. **Signal definitions** (configurable in `configs/signals.yaml`)
   - Short-term trend: SMA 5 versus SMA 20. Long-term trend: SMA 50 versus SMA 200.
   - Events: bullish or bearish short cross, golden or death long cross, each tagged volume-confirmed or not.
   - Per-timeframe state: BUY, SELL, WATCH, NEUTRAL, using the same rules as `trend_snapshot`.
4. **Multi-timeframe confluence score**
   - Combine the four timeframes into one ranking number. For example: +1 per timeframe where both trends are up, +2 for a fresh volume-confirmed bullish cross, with higher timeframes weighted more (1D > 1h > 15m > 5m).
   - Typical use: the higher timeframe sets direction (1D long trend up) and the lower timeframe sets timing (15m confirmed bullish cross).
5. **Signal store**: table `signals(isin, timeframe, bar_end, event, volume_ratio, state, confluence)`. Every signal is stored when it fires and is never edited afterwards. This becomes the audit trail for Phase 7.
6. **Backtest harness** (`neural_capm/evaluation/signal_backtest.py`)
   - Walk-forward simulation over stored bars: enter at the **next** bar's open after a signal (never the signal bar's close), exit by rule (opposite signal, fixed horizon, or stop).
   - Include costs: brokerage, STT, exchange charges, GST, stamp duty and an assumed slippage. Intraday and delivery trades have different statutory charges.
   - Report hit rate, average return per trade, profit factor, maximum drawdown, exposure, and comparison against simply holding the NIFTY 500 index. Reuse the Diebold-Mariano and significance tooling from Phase 1 of the research track.
   - Use historical index membership (Phase 1) so stocks that later left the index are included.

### Done when
- The incremental engine matches the batch reference on recorded data for all four timeframes.
- A cost-inclusive backtest report exists for each timeframe across the NIFTY 500, with results stated honestly even if the rules do not beat the index. The demo's in-sample evidence (12 stocks, daily, no costs) is not enough.

### Risks
- **SMA crossovers whipsaw in sideways markets.** Expect many false signals. Possible filters to test, one at a time, out of sample: minimum gap between SMAs, an ADX threshold, or requiring the higher-timeframe trend to agree.
- Overfitting window lengths. Fix 5/20/50/200 as the defaults from the vision, and evaluate any change on data not used to choose it.

---

## Phase 4: Fundamental quality screen ("what to buy")

**Goal:** a quarterly pass/fail scorecard for every NIFTY 500 company on the checklist in the vision.
**Effort:** 3 to 4 weeks. Can run in parallel with Phases 2 and 3.

### Deliverables
1. **Data source decision** (decide first; it drives everything else)

   | Option | Pros | Cons |
   |---|---|---|
   | Exchange filings (NSE/BSE XBRL financial results and shareholding patterns) | Official, free, point-in-time by filing date | Messy formats, taxonomy changes, much parsing work |
   | Licensed data vendor (Indian financial data providers offering APIs) | Clean, standardised, years of history | Paid; check the licence allows your use |
   | Yahoo Finance via `yfinance` | Already a dependency | Short history (about 4 years), gaps for Indian stocks, unofficial |

   Do not scrape sites whose terms forbid it. A practical path: prototype on `yfinance` for the 12 current stocks, then move to filings or a vendor for all 500.
2. **Fundamentals store**: `financials(isin, period_end, statement, line_item, value, filed_on, consolidated)` and `shareholding(isin, quarter_end, promoter_pct, promoter_pledged_pct, fii_pct, dii_pct, public_pct, filed_on)`.
   - **Point in time:** each value is usable only from its `filed_on` date. Quarterly results arrive up to 45 days after the quarter ends (60 days for the fourth quarter). Using `period_end` instead leaks future information into backtests, the same lookahead issue the macro features in this repo already handle with publication lags.
   - Prefer consolidated statements where available; fall back to standalone and record which one was used.
3. **Metric engine** (`neural_capm/fundamentals/metrics.py`), one pure function per metric, each with tests on hand-computed examples:

   | Group | Metric | Formula | Default rule |
   |---|---|---|---|
   | Profitability | ROE | Net profit / average equity | > 15% (3Y average and latest) |
   | | ROCE | EBIT / (equity + total debt) | > 15% (strict mode 20%) |
   | | Operating margin trend | EBITDA / revenue, 5Y slope and standard deviation | Not falling |
   | | Net margin trend | PAT / revenue, 5Y slope and standard deviation | Not falling |
   | Growth | Revenue CAGR | (Rev_t / Rev_t-n)^(1/n) - 1 | > 10% over 3Y and 5Y, at most one down year |
   | | EPS growth | Diluted EPS CAGR, adjusted for splits and bonuses | > 10% |
   | Balance sheet | Debt to equity | Total debt / equity | < 1.0 (strict 0.5) |
   | | Interest coverage | EBIT / interest expense | > 3x (strict 5x) |
   | | Cash conversion | Operating cash flow / PAT | > 0.8 over 5Y |
   | | Free cash flow | Operating cash flow - capex | Positive in at least 3 of 5 years |
   | Valuation | P/E | Price / trailing 12-month EPS | Below sector median or own 5Y median |
   | | PEG | P/E / 3Y EPS CAGR (in %) | < 1.5 |
   | Ownership | Promoter holding | From shareholding pattern | High and stable; pledged share < 10% |
   | | Institutional backing | FII + DII | Stable or rising over 4 quarters |

4. **Sector-aware rules.** Banks, NBFCs and insurers do not fit the checklist: debt is their raw material, so debt-to-equity and ROCE mean nothing. Use a separate financials checklist: ROA > 1%, net interest margin, gross and net NPA, capital adequacy ratio, CASA ratio. Also skip interest coverage for companies with no debt rather than dividing by zero.
5. **Scorecard**: pass, fail or not applicable per rule; score = passed / applicable; tier labels (for example High quality at 80% or more). Show *why* a company failed. A single opaque number is less useful.
6. **UI**: replace the "Awaiting data" status in the demo's Fundamental Screen page with real per-company results, filters by score and sector, and a drill-down per company.

### Done when
- Metrics for at least 20 companies match a manual calculation from their annual reports to within rounding.
- Every NIFTY 500 company has a scorecard, or an explicit "insufficient data" reason.
- A test shows a fundamentals query as of date D never returns a value filed after D.

### Risks
- Restatements and accounting changes (for example Ind AS transitions) break 5-year trends. Flag discontinuities rather than silently mixing them.
- Thresholds such as "P/E reasonable" are judgment calls. Keep them in config with documented defaults.

---

## Phase 5: Ranking and risk overlay

**Goal:** combine "what" and "when" into one ranked shortlist, sized by risk.
**Effort:** 2 weeks.

### Deliverables
1. **Decision matrix** (already sketched in the demo):

   | | Trend BUY | Trend WATCH or NEUTRAL | Trend SELL |
   |---|---|---|---|
   | Quality pass | Candidate entry | Watchlist | Hold off |
   | Quality fail | Speculative momentum, flagged | Ignore | Avoid or exit |

2. **Ranking**: within "candidate entry", sort by confluence score, then quality score, then liquidity (20-day average traded value) so illiquid names fall down the list.
3. **Risk overlay** using the research track:
   - Current Kalman beta per stock (already implemented and validated). Higher beta means more market risk per rupee.
   - Volatility-scaled position size: size proportional to `target_risk / (stock volatility)`, capped per stock.
   - Portfolio limits: maximum weight per sector, maximum portfolio beta, and a correlation check using the co-movement matrix in the Market Structure page so you do not hold five versions of the same bet.
4. **Research hook**: when the Bayesian beta model (research track) is ready, use its uncertainty interval. Wide intervals mean lower confidence and smaller size.

### Done when
- The shortlist is reproducible for any past date from stored data (no lookahead).
- A backtest compares "trend only", "quality only" and "quality plus trend", with costs, against the index.

---

## Phase 6: Service layer and live UI

**Goal:** turn the static demo into a live application.
**Effort:** 4 to 5 weeks.

### Deliverables
1. **Backend** (FastAPI)
   - REST: `/universe`, `/instruments/{isin}`, `/bars/{isin}?tf=15m`, `/screener?tf=1d&signal=BUY&min_quality=0.8`, `/fundamentals/{isin}`, `/signals?since=...`.
   - WebSocket `/stream`: pushes bar closes and new signals to connected clients.
   - Background workers: Phase 2 feed handler, Phase 3 engine, Phase 1 and 4 scheduled ingests. Each runs as its own process and talks through Redis streams, so a crash in one does not take down the API.
2. **Frontend**
   - The demo in `app/` is plain HTML and JavaScript, which is fine for a showcase. For the live product, move to React with TypeScript, keep the same visual system (navy and white, flat colours, no emojis), and add a dedicated financial charting library for price panels.
   - Pages: live screener (auto-refreshing table, filters per timeframe), watchlists, instrument page, fundamentals scorecard, signal log, settings for thresholds.
3. **Alerts**: new BUY or SELL on a watchlist stock goes out by email, Telegram bot or browser push. De-duplicate (one alert per stock, timeframe and event) and respect quiet hours.
4. **Authentication**: user accounts, hashed passwords or OAuth, per-user watchlists and alert settings. Broker credentials are never stored in plain text.

### Done when
- During market hours, a signal reaches the UI and an alert channel within a few seconds of the bar close.
- The demo pages all work against the live API.

---

## Phase 7: Validation and paper trading

**Goal:** prove the system works on data it has never seen before any real money depends on it.
**Effort:** ongoing, at least 3 months of observation.

### Deliverables
1. **Forward test**: run the full pipeline live and record every signal as it fires. These signals are out of sample by construction.
2. **Paper trade journal**: simulated fills at the next bar's open with realistic costs; daily P&L, open positions, exposure by sector and beta.
3. **Monitoring report** (weekly): live hit rate and returns against the Phase 3 backtest. A large gap points to lookahead in the backtest or a changed market regime.
4. **Drift checks**: data-feed health, missing bars, signal counts per day (a sudden zero or spike usually means a bug, not a market event).

### Done when
- Three months of forward results are documented, including if they disappoint. The project's own standard (report negative results as clearly as positive ones, as Phase 2 of the research did) applies here too.

---

## Phase 8: Production and compliance

**Goal:** run reliably and stay within Indian regulation.
**Effort:** 2 to 3 weeks, plus legal advice if needed.

### Deliverables
1. **Deployment**: Docker images for API, workers, database and Redis; hosting in an India region for low feed latency; automated daily database backups.
2. **Observability**: structured logs (already a dependency: `python-json-logger`), metrics on feed lag and job duration, alerting on failures.
3. **Security**: secrets in a secret manager, HTTPS only, dependency scanning, rate limiting on the API.
4. **Compliance** (verify current rules with a professional before acting on them):
   - For personal use only, the screener is a private tool.
   - If you publish buy or sell recommendations to other people, paid or free, SEBI's Research Analyst and Investment Adviser regulations may apply, including registration.
   - If you connect the screener to order placement, retail algorithmic trading through brokers falls under SEBI's framework for algo trading, which routes orders through broker-approved channels.
   - Show a clear disclaimer in the UI, as the demo already does.

---

## Research track (parallel)

These continue from the existing research phases in the README and feed Phase 5:

| Item | Status | Feeds |
|---|---|---|
| Classical beta baselines with significance tests | Complete | Risk overlay (Kalman beta) |
| LSTM beta estimation | Complete (negative result) | Shows one-day beta forecasting is a weak target |
| Bayesian beta with uncertainty | Planned | Confidence-scaled position sizing |
| Graph-temporal beta over the co-movement network | Planned | Correlation-aware portfolio limits |
| Beta-aware portfolio construction and backtest | Planned | Phase 5 sizing rules |

## Engineering standards across all phases

- **No lookahead, anywhere.** Every function that produces a value at time t uses only data available at t. Each new module gets a truncation test like `test_signals_have_no_lookahead`.
- **Tests first** for every metric and rule, on small hand-computed examples.
- **Config over code** for thresholds and windows (`configs/*.yaml`).
- **Reproducibility**: every result table records its data date range, configuration and git commit.
- **Report negative results** with the same prominence as positive ones.
