# Neural CAPM: Implementation Report

*Status as of 30 November 2026. Covers the research code, the demo terminal and the "What and When to Buy" decision layer.*

---

## 1. What the project is

Neural CAPM started as a research platform with one question: is a stock's market risk (its CAPM beta) constant, as textbook finance assumes, or does it change over time in a way that can be measured and predicted? It has since grown a second purpose: a stock screener for Indian equities that answers two practical questions without reading charts or annual reports:

| Question | Approach | Changes |
|---|---|---|
| **What to buy** | A rule-based quality checklist on company financials: profitability, growth, balance sheet, cash flow, valuation and ownership | Quarterly |
| **When to buy** | Moving-average trend signals (5/20 and 50/200 SMA crossovers) confirmed by volume, on 5-minute, 15-minute, 1-hour and daily bars | Every bar |

The research side supplies a **risk view** on top: a time-varying beta per stock, which says how much a position moves with the market.

The project is not a price-prediction model in the sense of "the stock will be at X tomorrow". It is a **screening and decision-support system**: it filters a large universe down to a short list of good businesses in confirmed uptrends, explains why each stock is on or off the list, and measures how much market risk each one carries. The ultimate target is all 500 stocks in the NIFTY 500 on a live feed. Today it covers 12 NIFTY 50 large caps on stored and delayed data.

---

## 2. Architecture

```
            +-------------------------+        +---------------------------+
            | Research data (stored)  |        | Delayed market data       |
            | Yahoo daily OHLCV,      |        | Yahoo: 5m, 15m, 1h, 1d    |
            | 2015-2024, 12 stocks    |        | bars + annual statements  |
            | + NIFTY 50, CPI, 10Y    |        | + ownership (fetch script)|
            +-----------+-------------+        +-------------+-------------+
                        |                                    |
      +-----------------+------------------+        +--------+---------+
      | finance/   static, rolling,        |        | screening/       |
      |            Kalman beta             |        |  quality.py      |  what to buy
      | evaluation/ RMSE, Diebold-Mariano, |        | signals/         |
      |            backtest, splits        |        |  technical.py    |  when to buy
      | models/    LSTM beta predictor     |        | screening/       |
      +-----------------+------------------+        |  decision.py     |  verdict
                        |                           +--------+---------+
                        +---------------+-------------------+
                                        |
                          scripts/build_demo_data.py  (JSON export)
                                        |
                          app/  static web terminal (HTML, JS, Chart.js)
```

**Code layout** (`src/neural_capm/`):

| Package | Implemented | Placeholder (empty file) |
|---|---|---|
| `data/` | price loaders, macro alignment with publication lag, technical features, universe | `fundamentals.py`, `graph_builder.py` |
| `finance/` | static CAPM beta, rolling beta, Kalman beta | `fama_french.py`, `portfolio.py` |
| `evaluation/` | RMSE, MAE, Diebold-Mariano test, beta method comparison, chronological split | `calibration.py` |
| `models/` | LSTM beta predictor, sequence builder, leakage-safe scaler, training pipeline | `bayesian_nn.py`, `gnn_temporal.py`, `transformer_beta.py`, `losses.py`, `base.py` |
| `signals/` | SMA, crossover detection, volume ratio (bar-based and time-of-day), trend snapshot | |
| `screening/` | 15-rule quality checklist with bank variant, verdict engine, timing score | |
| `explainability/` | | `shap_analysis.py`, `integrated_gradients.py` |

There are 70 automated tests. Most guard against **lookahead bias** (using information that would not have been available at the time), which is the most common way financial models look good on paper and fail in practice.

---

## 3. Models and methods

### 3.1 Static CAPM beta

The Capital Asset Pricing Model says a stock's expected excess return is proportional to the market's:

```
E(R_i) - R_f = beta_i * (E(R_m) - R_f)
beta_i = Cov(R_i, R_m) / Var(R_m)
```

Implemented by the covariance formula and cross-checked with OLS regression (`finance/capm.py`). One number for the whole sample: the baseline every other method must beat.

### 3.2 Rolling-window beta

The same formula over the trailing 250 trading days (about one year), recomputed daily (`finance/rolling_beta.py`). The value on day *t* uses only data up to *t*. It adapts to change but is noisy and lags by roughly half the window.

### 3.3 Kalman-filtered beta

Beta is treated as a hidden state that drifts as a random walk, observed through noisy daily returns (`finance/kalman_beta.py`):

```
State:        beta_t = beta_(t-1) + w_t,          w_t ~ N(0, Q)
Observation:  r_stock,t = beta_t * r_market,t + v_t,  v_t ~ N(0, R)
```

Each day the filter predicts beta, sees the actual return, and corrects in proportion to the Kalman gain. *Q* controls how fast beta may move (default 1e-5); *R* is estimated from the residual variance. Unlike a rolling window, the Kalman filter weights information optimally under its assumptions and carries an explicit uncertainty *P_t*. The Beta Lab page re-runs this filter in the browser as *Q* changes.

### 3.4 Diebold-Mariano significance test

A lower error number can be luck. The Diebold-Mariano test (`evaluation/metrics.py`) checks whether the difference in squared prediction errors between two methods is statistically different from zero. Every "method A beats method B" claim in this project is backed by it.

### 3.5 LSTM beta predictor

A recurrent neural network (`models/lstm_beta.py`, `models/train.py`) that predicts tomorrow's Kalman beta from a 30-day window of features:

| Item | Setting |
|---|---|
| Inputs (5) | India CPI (shifted 40 days for publication lag), India 10-year yield, 20-day momentum, 20-day volatility, lagged beta |
| Architecture | 1-layer LSTM, 32 hidden units, linear output head |
| Target | Day-over-day **change** in beta (delta target), added back to yesterday's beta |
| Training | Adam (learning rate 0.001), batch 64, up to 200 epochs, early stopping (patience 20) |
| Splits | Chronological: train to 2021, validation 2022, test 2023-2024; scaler fitted on train only |
| Baselines | Training-set mean, and persistence ("tomorrow's beta equals today's") |

### 3.6 Trend signals ("when to buy")

Implemented in `signals/technical.py`, independent of bar size:

- **Simple moving averages** of closing price over 5, 20, 50 and 200 bars.
- **Crossover detection**: a bullish cross is the bar where the fast average moves from at or below the slow one to above it; bearish is the mirror case.
- **Short-term trend** = SMA 5 versus SMA 20. **Long-term trend** = SMA 50 versus SMA 200 (the golden cross and death cross).
- **Volume confirmation**: the crossover bar's volume must be at least 1.5 times normal. On daily bars, "normal" is the previous 20 days. On intraday bars it is **the same time of day over the previous 20 sessions**, because intraday volume is U-shaped: heavy at the open and close, light at midday. Without this correction a perfectly normal 12:00 bar looks weak next to the 09:15 bar.
- **State per timeframe**: BUY (fresh, volume-confirmed bullish cross within 5 bars while the long trend is up), SELL (mirror), WATCH (both trends agree, no fresh trigger) or NEUTRAL.

Incomplete bars are dropped before any signal is computed, so a signal never appears and then disappears within a bar.

### 3.7 Quality checklist ("what to buy")

Implemented in `screening/quality.py`. Fifteen pass-or-fail rules, computed from four annual reports (FY2023 to FY2026) and current market data:

| Group | Rules (default thresholds) |
|---|---|
| Profitability | ROE > 15%; ROCE > 15%; operating and net margin not down more than 1 percentage point over 3 years |
| Growth | Revenue CAGR > 10%; EPS CAGR > 10% (3 years) |
| Balance sheet and cash flow | Debt/equity < 1.0; interest coverage > 3x (debt-free passes); operating cash flow / net income > 0.8; free cash flow positive in 60% of years |
| Valuation and ownership | P/E < 40; PEG < 1.5 (no earnings growth fails); promoter or insider holding > 40%; institutional holding > 25% |

**Banks use a different rule set.** Borrowed money is a bank's raw material, so debt/equity, ROCE, interest coverage and cash-flow rules are replaced by return on assets > 1%. Missing data counts as "not applicable", never as a fail. The score is passed rules divided by applicable rules. All thresholds are configurable.

### 3.8 Decision engine

`screening/decision.py` combines the two screens into a verdict:

| | Daily 50/200 up, entry trigger on any timeframe | Daily 50/200 up, no trigger | Daily 50/200 not up |
|---|---|---|---|
| **Quality passes** | BUY | WATCHLIST | WAIT |
| **Quality below the pass mark** | SPECULATIVE | IGNORE | AVOID (if the trend is down) |

The daily long-term trend acts as a filter ("only buy good businesses in an uptrend"), and the shorter timeframes provide the entry timing. A **timing score** from -100 to +100 summarises trend agreement across the four timeframes, weighted 4:3:2:1 from daily down to 5-minute. Each verdict carries a plain-language reason.

---

## 4. How it works end to end

1. **Research pipeline** (offline). Download daily prices for 2015-2024, compute returns, estimate static, rolling and Kalman beta per stock, score each by one-day-ahead return prediction error, and test the differences with Diebold-Mariano. Build the leakage-safe feature matrix and train the LSTM per stock. Results are written to `results/tables/`.
2. **Market data fetch** (on demand). `scripts/fetch_market_data.py` pulls delayed 5m, 15m, 1h and daily bars plus annual statements and ownership for the 12 stocks into `data/live/`, dropping incomplete bars.
3. **Export**. `scripts/build_demo_data.py` runs the project's own Python modules on both datasets and writes compact JSON to `app/data/`.
4. **Terminal**. A static web app reads the JSON. It mirrors the signal, Kalman and verdict logic in JavaScript so parameters can be changed interactively. The browser output is verified to match Python exactly, for example 60 of 60 verdicts across five pass marks.

Pages: **What and When to Buy** (the conclusion), Overview, Trend Screener (replayable on any past date), Fundamental Screen (company scorecard), Beta Lab, Market Structure (return-correlation network), Research Results and Roadmap.

---

## 5. Results so far

**Beta is time-varying.** The Kalman beta predicts daily returns better than static CAPM on **12 of 12** stocks, significantly so (p < 0.05) on **6 of 12**. Rolling beta beats static on only 7 of 12. Adaptive beta estimation is justified.

**The LSTM does not beat persistence.** On the 2023-2024 test set the LSTM's error is 1.1 to 38 times that of simply carrying yesterday's beta forward, on **all 12** stocks. This is expected in hindsight: the Kalman target is close to a random walk by construction, so at a one-day horizon persistence is almost optimal. The finding is reported as a headline result. It redirects the neural work toward longer horizons and cross-sectional structure rather than day-ahead beta.

**Trend rules show a small, unproven edge.** Across 2015-2024 on daily bars, the default rules fired 121 BUY signals. The average 20-day return after a BUY was +1.94%, against +1.38% for an average day, and 61% of BUY signals were followed by a positive 20-day return. This is in-sample, before costs, on 12 stocks that survived in the index. It is a reason to test properly, not evidence of profit.

**Current snapshot (delayed data, 30 November 2026, pass mark 65%).** 8 of 12 stocks pass the quality checklist. Only 2 are in a daily long-term uptrend, and none has a fresh, volume-confirmed entry trigger. The conclusion is therefore **no BUY today**: ICICI Bank and Bharti Airtel are on the watchlist, 6 quality stocks are WAIT (good business, wrong time), and 4 are AVOID. A system that says "nothing to do" most of the time is behaving correctly.

---

## 6. Limitations

- **Coverage.** 12 stocks, not 500. No historical index membership, so backtests carry survivorship bias.
- **Data quality.** Yahoo Finance is unofficial. Bank balance sheets in particular can differ from filings (HDFC Bank's reported equity looks inflated, and its 2023 merger distorts 3-year growth). Only four annual reports are available, so "5-year" checks are 3-year checks. Promoter pledge data is missing, and Yahoo's insider share is only a proxy for promoter holding.
- **Not live.** Bars are delayed and fetched on demand. There is no streaming feed, alerting or order management.
- **No cost-aware backtest** of the trend rules, and no out-of-sample paper-trading record yet.
- **SMA crossovers whipsaw** in sideways markets and lag at turning points by design.
- **Research gaps.** The uncertainty (Bayesian), graph-temporal and portfolio modules are placeholders.

---

## 7. How it can become best in class

An honest framing comes first. No system reliably predicts stock prices; markets are competitive and most apparent patterns are noise. Best in class in this domain means **the most trustworthy decision process**: broad coverage, clean point-in-time data, signals with a measured and published track record, calibrated uncertainty, and every recommendation explained. Most retail tools fail on exactly these points, which is the opportunity.

### 7.1 Data: the main edge

1. **Point-in-time fundamentals for all 500 stocks** from exchange filings or a licensed vendor, each value usable only from its filing date. Add quarterly results, promoter pledging and changes in shareholding over time.
2. **India-specific market data** that free tools ignore: delivery percentage (the share of volume actually taken to delivery), F&O open interest and put-call ratios, bulk and block deals, and daily FII and DII flows. These carry information about conviction that price and volume alone do not.
3. **A historical constituent list** for the NIFTY 500, removing survivorship bias from every backtest.

### 7.2 Models: from rules to learned ranking

1. **Keep the rules as the first filter, then learn on top of them (meta-labeling).** Train a model, gradient-boosted trees first and not a deep network, to predict which rule-generated BUY signals actually work. Inputs can include volatility regime, sector momentum, delivery percentage, distance from the 200-day average and market breadth. This keeps explanations simple while learning when the rules fail.
2. **Cross-sectional ranking instead of price forecasting.** Predicting "which of these 500 stocks will outperform the others over the next month" is far more tractable than predicting price levels, and it is what institutional factor models do. Quality, momentum, value and low-volatility factors fit naturally on top of the existing checklist.
3. **Regime detection.** A hidden Markov model or volatility-based regime classifier that switches rules off in sideways, high-volatility markets, where crossovers are weakest.
4. **Uncertainty everywhere.** The planned Bayesian beta and conformal prediction intervals turn every score into a range. Position size then shrinks when the model is unsure.
5. **Graph-temporal model.** The co-movement network already shown on the Market Structure page can feed a graph neural network that learns how shocks propagate across sectors and suppliers. This is the project's research contribution and could become a real differentiator.

### 7.3 Validation: the credibility moat

1. Walk-forward backtests with full Indian transaction costs (brokerage, STT, exchange fees, GST, stamp duty) and slippage.
2. Multiple-testing control: every rule and threshold variant tried is counted, and results are judged with tools such as the deflated Sharpe ratio, so lucky configurations are not mistaken for skill.
3. A **public, timestamped signal log** and paper-trading record, with negative results published the same way the LSTM result was. A verifiable live track record is the one thing competitors cannot copy.

### 7.4 Product

1. A live feed from a broker API with signals on bar close and alerts by email, Telegram or push.
2. Every verdict explained: which rules passed, which timeframe triggered, how risky the position is.
3. User-adjustable thresholds with immediate feedback on how the shortlist and historical evidence change, as the pass-mark slider and screener replay already do.
4. Compliance from day one. Publishing recommendations to others in India may require SEBI Research Analyst registration, and automated order placement falls under SEBI's retail algo-trading framework.

### 7.5 Priority order

1. NIFTY 500 data platform with point-in-time fundamentals and historical membership.
2. Cost-aware walk-forward backtest of the current rules. If they do not beat the index after costs, change the rules before building more product.
3. Live intraday feed, then alerts.
4. Meta-labeling and cross-sectional ranking models.
5. Uncertainty and graph-temporal research, feeding position sizing.

Detailed tasks, data models and acceptance criteria for each step are in [`development_phases.md`](development_phases.md).
