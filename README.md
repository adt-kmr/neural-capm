<div align="center">

# Neural CAPM

### Estimate Time-Varying Systematic Risk with Neural Networks

<p align="center">
An empirical and statistical research platform that learns CAPM beta as a time-varying, uncertainty-aware quantity — conditioned on macroeconomic, fundamental, technical, and market-relationship data — instead of assuming it is constant.
</p>

<p align="center">
  <a href="docs/methodology.md"><b>Methodology</b></a> •
  <a href="docs/architecture.md"><b>Architecture</b></a> •
  <a href="docs/results_summary.md"><b>Results</b></a> •
  <a href="notebooks/02_baseline_capm.ipynb"><b>Reproduce Phase 1</b></a>
</p>

---

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-2.x-EE4C2C?logo=pytorch&logoColor=white)
![Kalman Filter](https://img.shields.io/badge/Kalman-Filter-blue)
![LSTM](https://img.shields.io/badge/Neural-LSTM-orange)
![Statistical Rigor](https://img.shields.io/badge/Statistical-Rigor-success)
![NIFTY 50](https://img.shields.io/badge/Universe-NIFTY%2050-blueviolet)
![Open Source](https://img.shields.io/badge/Open-Source-brightgreen)

</div>

---

# What is Neural CAPM?

Classical CAPM assumes a stock's beta — its sensitivity to systematic market risk — is a single constant:

```
E(R_i) = R_f + β_i(E(R_m) − R_f)
```

In reality, beta drifts with macroeconomic conditions, volatility regimes, and company fundamentals — visibly so during events like COVID-19. Neural CAPM builds toward a graph-temporal neural model that treats beta as a dynamic, learnable quantity.

Instead of choosing one estimator and trusting it, Neural CAPM:

1. **Proves beta is time-varying empirically**, using rigorously validated classical adaptive estimators (rolling-window, Kalman filter) benchmarked against static CAPM across a 12-stock NIFTY 50 universe.
2. **Learns beta as a function of data**, via neural models (LSTM first) conditioned on macro, technical, and lagged-beta features — with every claim backed by statistical significance testing, not lower error numbers.
3. **Adds calibrated uncertainty**, producing P(β), not just β — a probability distribution over systematic risk rather than a point estimate.
4. **Extends to a graph-temporal model**, where a stock's beta depends not just on its own history but on its position in a company relationship network (sector, correlation structure) — the project's core research contribution.

The result is a complete, phase-by-phase research pipeline:

```mermaid
flowchart TD
    A[📊 Market Data] --> B[🔍 Classical Baselines]
    B --> C[🧠 Neural Beta Estimation]
    C --> D[🎲 Uncertainty Quantification]
    D --> E[🕸️ Graph-Temporal Model]
    E --> F[📈 Portfolio Construction]

    style A fill:#e1f5fe,stroke:#03a9f4,stroke-width:2px,color:#000
    style F fill:#e8f5e9,stroke:#4caf50,stroke-width:2px,color:#000
```

Every stage is documented as it is completed — not reconstructed after the fact — in [`docs/methodology.md`](docs/methodology.md).

---

# Table of Contents

- [Overview](#what-is-neural-capm)
- [Why Neural CAPM?](#why-neural-capm)
- [Project Vision](#project-vision)
- [Key Features](#key-features)
- [System Architecture](#high-level-system-architecture)
- [Complete Pipeline](#complete-end-to-end-pipeline)
- [What Makes Neural CAPM Different?](#what-makes-neural-capm-different)
- [Research Contributions](#research-contributions)
- [Design Principles](#design-principles)
- [Repository Structure](#repository-structure)
- [Software Architecture](#software-architecture)
- [Technology Stack](#technology-stack)
- [Status-Quo Implementation](#status-quo-implementation)
- [Experimental Reports & Analysis](#experimental-reports--analysis)
- [Known Issues Log](#known-issues-log)
- [Installation](#installation)
- [Getting the Data](#getting-the-data)
- [Running the Project](#running-the-project)
- [Configuration](#configuration)
- [Testing](#testing)
- [Reproducing Results](#reproducing-results)
- [Troubleshooting](#troubleshooting)
- [Frequently Asked Questions](#frequently-asked-questions)
- [Continuous Integration](#continuous-integration)
- [Contributing](#contributing)
- [Security](#security)
- [Roadmap](#roadmap)
- [Open Source Philosophy](#open-source-philosophy)
- [References](#references)
- [Citation](#citation)
- [License](#license)
- [Acknowledgements](#acknowledgements)

---

# Why Neural CAPM?

Estimating risk with a single, static number is a deliberate simplification — and one the data rejects.

Traditional risk estimation usually involves:

- assuming beta is constant for the entire sample
- picking one window length with no statistical justification
- trusting a lower error number without testing whether it could be noise
- ignoring macro and cross-company information entirely
- reporting a point estimate with no sense of uncertainty

This process leaves real, exploitable structure on the table — and worse, it cannot tell you *when* it is wrong.

Neural CAPM replaces this with a disciplined pipeline:

- validate that beta *is* time-varying before modeling it
- benchmark every adaptive estimator against static CAPM
- back every comparison with a significance test (Diebold-Mariano)
- condition the model on macro, technical, and fundamental data
- predict a distribution over beta, not a point
- finally, learn cross-company structure with a graph-temporal model

The data itself becomes the argument for the model.

---

# Project Vision

Neural CAPM aims to become a rigorous, reproducible reference for dynamic systematic-risk estimation.

Rather than claiming neural networks are "better" in the abstract, Neural CAPM builds the case phase by phase:

> **Establish that beta varies. Then learn to predict it. Then quantify the uncertainty. Then exploit cross-company structure.**

No hand-waving. No unreported failures. No lookahead bias. Just scan, train, and deploy — with every finding, including negative ones, documented.

---

# Key Features

## Rigorous Classical Baselines

- Static CAPM beta (covariance formula, OLS cross-checked)
- Rolling-window beta (250-day, no-lookahead verified)
- **Kalman-filtered beta** — state-space model with tunable drift
- Diebold-Mariano significance testing on every comparison

---

## Time-Varying Evidence

Neural CAPM does not assert that beta changes — it demonstrates it.

Kalman-filtered beta beats static CAPM on **12 of 12 stocks**, statistically significant (p < 0.05) for **6 of 12**, with the Q-sensitivity tradeoff documented (`results/figures/kalman_q_sensitivity.png`).

---

## Leakage-Safe Feature Engineering

- Publication-lag-aware macro alignment (CPI +30–40 days, rates same-day)
- Chronological train/val/test splits with no-overlap guarantees
- Training-set-only feature scaling
- Exact sequence-window alignment tests

---

## Neural Beta Estimation

- LSTM beta predictor conditioned on macro + technical + lagged-beta features
- Delta-target sequencing to defeat persistence baselines (documented failure mode)
- Full, reusable training pipeline with early stopping (`src/neural_capm/models/train.py`)
- Reusable evaluation reused across phases (`src/neural_capm/evaluation/backtest.py`)

---

## Statistical Rigor First

Every "method A beats method B" claim is backed by a Diebold-Mariano test, not a lower RMSE. Negative results are reported as prominently as positive ones — the Phase 2 finding (an LSTM failing to beat persistence on all 12 stocks) is a headline result, not a footnote.

---

# High-Level System Architecture

```mermaid
flowchart TD
    subgraph Data["📊 Data Layer"]
        A["OHLCV Loader<br/><i>yfinance / FRED</i>"]
        B["Macro Features<br/><i>CPI, 10Y Yield</i>"]
        C["Technical Features<br/><i>Momentum, Volatility</i>"]
    end

    subgraph Estimators["📐 Classical Estimators"]
        D["Static CAPM"]
        E["Rolling-Window Beta"]
        F["Kalman-Filtered Beta"]
    end

    subgraph Neural["🧠 Neural Models"]
        G["LSTM Beta Predictor"]
        H["Transformer Predictor<br/><i>(Planned)</i>"]
        I["Bayesian NN<br/><i>(Planned)</i>"]
        J["GNN-Temporal<br/><i>(Planned)</i>"]
    end

    subgraph Eval["📏 Evaluation & Analysis"]
        K["Diebold-Mariano Test"]
        L["Walk-Forward Backtest"]
        M["Uncertainty Calibration"]
        N["Explainability<br/><i>SHAP / IG</i>"]
    end

    A --> B
    A --> C
    B --> G
    C --> G
    A --> D
    A --> E
    A --> F
    D --> K
    E --> K
    F --> K
    G --> L
    L --> M

    style D fill:#e3f2fd,stroke:#2196f3,color:#000
    style J fill:#e8f5e9,stroke:#4caf50,color:#000
```

---

# Complete End-to-End Pipeline

Neural CAPM progresses through six research phases, each producing deliverables before the next begins.

## Phase 0 - Foundations

Repository structure, pinned environment, and the full test-first engineering discipline that carries through every later phase.

---

## Phase 1 - Classical Baselines

Static, rolling-window, and Kalman-filtered beta are implemented, cross-validated, and benchmarked across the full universe with Diebold-Mariano significance testing. *Status: complete.*

---

## Phase 2 - Neural Beta Estimation

Macro, technical, and lagged-beta features are assembled into leakage-safe model matrices; an LSTM is trained and honestly evaluated against naive baselines. *Status: complete — including a documented negative finding.*

---

## Phase 3 - Uncertainty Quantification

A Bayesian Neural Network / MC-Dropout model produces a calibrated distribution over beta, P(β), with reliability diagrams and coverage tests. *Status: planned.*

---

## Phase 4 - Graph-Temporal Model

A GNN + temporal layer conditions beta on cross-company relationship structure (sector, correlation-based lead-lag). The project's core research contribution. *Status: planned.*

---

## Phase 5 - Portfolio Construction & Explainability

Mean-variance portfolio construction, Sharpe/Sortino/IR/MDD metrics, SHAP and Integrated Gradients analysis, and the final writeup. *Status: planned.*

---

# What Makes Neural CAPM Different?

Most financial-machine-learning projects solve only one piece of the problem — and quietly omit what failed.

| Existing Approach | Limitation |
|-------------------|------------|
| Static CAPM | Assumes constant beta, demonstrably false |
| Rolling-window estimators | Arbitrary window, weaker adaptivity (58% win rate here) |
| Kalman filter alone | Structurally blind to cross-company and macro information |
| "LSTM beats X" claims | Often no significance test, no persistence baseline, no negative results |
| Off-the-shelf ML pipelines | Frequently leak future data through scaling/splitting |

Neural CAPM unifies every stage into one disciplined workflow:

- Time-Varying Risk Estimator
- Leakage-Safe Feature Engineering
- Neural Beta Prediction
- Uncertainty Quantification
- Cross-Company Graph Learning
- Statistically Validated Evaluation

---

# Research Contributions

Neural CAPM sits at the intersection of several research areas:

- Time-Varying Systematic Risk Estimation
- State-Space (Kalman) Filtering
- Recurrent Neural Networks for Financial Forecasting
- Bayesian Deep Learning
- Graph Neural Networks
- Statistical Forecast Evaluation
- Emerging-Market Equity Analysis (NIFTY 50)

While each domain has existing tools, Neural CAPM focuses on the *honest integration* of the full lifecycle — including a rigorous treatment of the failure modes each stage exposes.

---

# Design Principles

Neural CAPM is designed around five engineering principles.

### No Lookahead Bias

Every time-varying estimator is explicitly tested to guarantee that beta at date *t* uses only data available up to and including *t*.

### Statistical Rigor over Visual Impression

Every "method A beats method B" claim is backed by a significance test (Diebold-Mariano), not a lower error number.

### Reproducibility

Pinned Python version, editable local install, deterministic data pipeline, and all results regenerable from raw data via committed scripts and notebooks.

### Honest Limitations, Documented

Known caveats — survivorship bias in the universe, static beta's full-sample advantage, and a Phase 2 model failing to beat persistence — are stated explicitly rather than glossed over.

### Test-First Engineering

Every finance and data function ships with a test. The suite is currently **47/47 passing**, including mathematical correctness checks and no-lookahead guarantees.

---

# Repository Structure

The repository is organized to keep every subsystem modular, independently testable, and easy to extend.

```text
neural-capm/
│
├── README.md
├── LICENSE
├── CITATION.cff
├── pyproject.toml
├── requirements.txt
├── environment.yml
├── .gitignore
├── .pre-commit-config.yaml
│
├── configs/                  # Hydra-style configs (data / models / experiments)
│
├── data/
│   ├── raw/                  # gitignored, regenerable via scripts
│   ├── interim/
│   ├── processed/
│   └── DATA.md
│
├── src/neural_capm/
│   ├── data/                 # loaders, macro/fundamental features, graph builder, preprocessing
│   ├── finance/              # static / rolling / Kalman beta, Fama-French, portfolio math
│   ├── models/               # LSTM (done), Transformer / BNN / GNN (planned), losses
│   ├── evaluation/           # metrics (RMSE, MAE, DM), backtest engine, calibration
│   ├── explainability/       # (Phase 5) SHAP, Integrated Gradients
│   └── utils/                # seed, logging, IO
│
├── notebooks/                # phase-by-phase exploration and analysis
├── scripts/                  # data download, training, evaluation entrypoints
├── tests/                    # pytest suite — 47 tests, all passing
├── results/
│   ├── figures/              # generated plots
│   ├── tables/               # generated comparison tables (CSV)
│   └── model_checkpoints/    # gitignored
│
├── paper/                    # research-grade writeup (LaTeX)
└── docs/
    ├── architecture.md
    ├── methodology.md        # full technical writeup, phase by phase
    └── results_summary.md
```

---

# Software Architecture

Neural CAPM follows a modular layered architecture.

```
Data Layer
│
├── yfinance Loader
├── FRED Macro Loader
└── Feature Engineering (publication-lag aware)
        │
        ▼
Estimation Layer
│
├── Static CAPM
├── Rolling-Window Beta
└── Kalman-Filtered Beta
        │
        ▼
Model Layer
│
├── LSTM Beta Predictor          (complete)
├── Transformer Beta             (planned)
├── Bayesian NN / MC-Dropout     (planned)
└── GNN-Temporal                 (planned — core contribution)
        │
        ▼
Evaluation Layer
│
├── RMSE / MAE / Sharpe / Sortino / IR / MDD
├── Diebold-Mariano Significance Test
├── Walk-Forward Backtest
└── Calibration & Coverage Tests
        │
        ▼
Analysis Layer
│
├── SHAP
└── Integrated Gradients
```

---

# Technology Stack

## Classical Statistics & Finance

| Technology | Purpose |
|------------|---------|
| [pandas](https://pandas.pydata.org) | Data manipulation |
| [numpy](https://numpy.org) | Numerical computation |
| [scipy](https://scipy.org) | Statistical functions |
| [statsmodels](https://www.statsmodels.org) | OLS cross-checks |
| [yfinance](https://github.com/ranaroussi/yfinance) | Market data |
| [fredapi](https://github.com/mortada/fredapi) | Macro data (CPI, 10Y yield) |

---

## Machine Learning

| Technology | Purpose |
|------------|---------|
| [PyTorch](https://pytorch.org) | Deep learning |
| [PyTorch Geometric](https://www.pyg.org) | (Planned) Graph-temporal model |
| Bayesian / MC-Dropout libs | (Planned) Uncertainty quantification |
| [SHAP](https://shap.readthedocs.io) | (Planned) Feature attribution |

---

## Engineering

| Technology | Purpose |
|------------|---------|
| [pytest](https://pytest.org) | Testing — 47/47 passing |
| [Jupyter](https://jupyter.org) | Phase-by-phase notebooks |
| [black](https://black.readthedocs.io) / [isort](https://pycqa.github.io/isort/) / [ruff](https://docs.astral.sh/ruff/) | Formatting and linting |

---

# Status-Quo Implementation

Current project state as of the latest commit. Everything below is implemented, tested, and documented — not aspirational.

## Completed

- **Phase 0** — Foundations, repo setup, environment
- **Phase 1** — Classical baselines: static, rolling-window, and Kalman-filtered beta, with full statistical validation
- **Phase 2** — Neural beta: LSTM/Transformer predicting β_t from macro + fundamental + technical features
  - Full feature-matrix pipeline (macro + technical + Kalman beta target) for all 12 stocks
  - Publication-lag-aware macro alignment (CPI, 10Y yield)
  - Chronological train/val/test split with no-overlap guarantee
  - Delta-target sequencing with shift-correctness verification
  - Lagged-beta input feature
  - Leakage-safe train-only feature scaler
  - Reusable LSTM training pipeline with end-to-end smoke test

## In Progress

- **Phase 3** — Uncertainty-aware beta: Bayesian Neural Network / MC-Dropout producing calibrated P(β)

## Planned

- **Phase 4** — Graph-temporal beta: GNN + temporal layer conditioning beta on company relationship structure (novel contribution)
- **Phase 5** — Portfolio construction, explainability (SHAP / Integrated Gradients), final writeup

---

# Experimental Reports & Analysis

## Phase 1 Report — Classical Baselines

**Question:** Does a simple adaptive beta estimator produce measurably better return predictions than static CAPM beta, in real equity data?

**Universe:** 12 NIFTY 50 stocks across 6 sectors (RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK, HINDUNILVR, ITC, LT, SBIN, BHARTIARTL, MARUTI, SUNPHARMA) vs. NIFTY 50 index, 2015–2024 (~2,457 trading days).

| Method | Beats Static CAPM (RMSE) | Statistically Significant (DM test, p<0.05) |
|---|---|---|
| Rolling-window beta (250d) | 7 / 12 stocks | — |
| **Kalman-filtered beta** | **12 / 12 stocks** | **6 / 12 stocks** (4 more at p<0.10) |

**Observation:** Kalman-filtered beta produced lower out-of-sample return prediction error than static beta on every stock tested, with the improvement statistically significant (Diebold-Mariano) for half the universe and approaching significance for most of the rest.

**Analysis:** This is direct, real-data evidence that systematic risk is time-varying — and that a properly adaptive estimator can exploit this. Rolling-window beta is a substantially weaker adaptive method (58% vs. 100% win rate), attributed to its fixed, non-adaptive weighting versus the Kalman filter's gain mechanism, which automatically becomes more responsive during high-volatility periods (visually confirmed around the COVID-19 crash).

Full tables: [`results/tables/`](results/tables/) · Figures: [`results/figures/`](results/figures/) · Writeup: [`docs/methodology.md`](docs/methodology.md)

![Kalman vs Rolling Beta — Reliance](results/figures/kalman_vs_rolling_reliance.png)

---

## Phase 2 Report — Neural Beta Estimation

**Question:** Can an LSTM conditioned on macro, technical, and lagged-beta features predict changes in Kalman beta better than a naive "no change" (persistence) baseline?

| Result | Outcome |
|---|---|
| Stocks where LSTM beats persistence | **0 / 12** |
| LSTM : persistence MSE ratio | 1.3x – 6.4x worse |
| LSTM vs. naive-mean baseline | Won on every stock (learned something real) |

**Observation:** The LSTM did not beat persistence on any of the 12 stocks.

**Analysis (structural finding, not a tuning failure):** The Kalman filter's state equation models beta's increments as return-driven noise:

```
beta_t = beta_(t-1) + w_t,   w_t ~ N(0, Q)
```

Macro conditions, technical indicators, and cross-company information have **no mechanism to enter the target's own generative process** at all. For a series whose increments are close to a driftless random walk, the theoretically optimal one-step-ahead forecast of the increment is zero — exactly what the persistence baseline computes. A univariate filter has already extracted nearly all learnable signal from its own inputs.

**Implication for Phase 4:** The one channel a neural model *could* exploit that the Kalman filter structurally cannot is cross-company information — lead-lag and spillover effects where a sector-mate's or correlated company's behavior carries predictive signal about a stock's own beta innovations. Phase 4's graph-temporal model is reframed around this specific, defensible hypothesis rather than a generic "graphs might help" claim.

Full results: [`results/tables/phase2_lstm_vs_persistence.csv`](results/tables/phase2_lstm_vs_persistence.csv)

---

# Known Issues Log

Documented bugs and methodological lessons encountered and fixed — treated as genuine findings, not implementation trivia.

1. **ddof mismatch in static beta.** `np.cov` defaults to `ddof=1`, `np.var` to `ddof=0`; using both with defaults introduced a systematic ~1/N bias. Fixed by explicitly setting `ddof=1` in both; caught by the `test_beta_of_series_with_itself_is_one` test.

2. **Multi-index CSV headers.** `yfinance` batch downloads return multi-level columns even for single tickers; saving them without flattening corrupted the `Close` column into string dtype on reload. Fixed by flattening `df.columns` before saving.

3. **Diebold-Mariano zero-variance edge case.** Comparing two identical (or near-identical) forecast series causes a 0/0 division (NaN) in the DM statistic. Fixed by explicitly returning `dm_statistic=0.0, p_value=1.0` when loss-differential variance is zero.

4. **Persistence dominating the level target.** Predicting raw beta levels let a trivial persistence baseline dominate. Fixed by switching to delta-target sequencing — and the negative result that followed is itself documented as the Phase 2 finding.

---

# Installation

## System Requirements

### Minimum

- Python 3.12 (pinned in `pyproject.toml`)
- Git
- 8 GB RAM (CPU-only training is supported)

---

### Recommended

- Python 3.12
- NVIDIA GPU for faster training (CPU training works)
- FRED API key for macro data (`FRED_API_KEY` in `.env`)

---

# Clone Repository

```bash
git clone https://github.com/adt-kmr/neural-capm.git
cd neural-capm
```

---

# Create Python Environment

Using Conda

```bash
conda env create -f environment.yml
conda activate neural-capm
```

or

Using venv

```bash
python -m venv venv
source venv/bin/activate
```

Windows

```powershell
venv\Scripts\Activate.ps1
```

---

# Install Dependencies

```bash
pip install --upgrade pip setuptools wheel
pip install -e .
```

---

# Getting the Data

```bash
python scripts\download_data.py
```

Downloads daily OHLCV for the 12-stock universe + NIFTY 50 index (2015–2024) into `data/raw/`. Safe to re-run at any time — it fully regenerates the raw dataset.

Macro data (India CPI, 10Y bond yield) requires a FRED API key:

```powershell
# create a .env at the repo root
FRED_API_KEY=your_key_here

# then download macro series
python -m neural_capm.data.macro_features
```

---

# Running the Project

## Investment Engine (MVP)

Ranks all NIFTY 500 companies on 25 fundamental, technical and risk factors with TOPSIS, filters them by the user's risk capacity (Conservative, Moderate, Aggressive), and gives the top 10 with buy, hold or sell and when (50/200-DMA trend, golden-cross outlook, RSI). Prices refresh automatically during market hours.

```bash
python scripts/fetch_fundamentals.py   # weekly, cached in data/live/fundamentals
python scripts/serve.py                # http://localhost:8765
```

Method, factors, weights and limitations: [`docs/mvp_engine.md`](docs/mvp_engine.md).

## Demo Terminal

A static web dashboard in `app/` showcases the current state of the project: market overview, a trend screener (5/20 and 50/200 SMA crossovers with volume confirmation, replayable on any past date), instrument pages, an interactive Kalman beta lab, the co-movement network, Phase 1 and 2 results, the fundamental checklist, and the roadmap.

```bash
python scripts/fetch_market_data.py      # optional: latest delayed bars (5m, 15m, 1h, 1d) and fundamentals into data/live
python scripts/build_demo_data.py        # regenerate app/data from data/raw, data/live and results/tables
python -m http.server 8000 --directory app
```

Then open http://localhost:8000. A prebuilt dataset is committed in `app/data`, so the last command alone is enough to view the demo.

The **What and When to Buy** page combines a 15-rule fundamental quality checklist (`neural_capm.screening.quality`, with a separate rule set for banks) and the SMA 5/20 and 50/200 trend screen on four timeframes (`neural_capm.signals`) into one verdict per stock (`neural_capm.screening.decision`). It runs on delayed Yahoo Finance data, not a live feed. A full write-up of the system is in [`docs/implementation_report.md`](docs/implementation_report.md). The plan for turning this into a live NIFTY 500 screener is in [`docs/development_phases.md`](docs/development_phases.md).

## Reproduce Phase 1 Results

```bash
jupyter notebook notebooks/02_baseline_capm.ipynb
```

Runs static, rolling, and Kalman beta across the full universe, generates the comparison and significance tables, and saves all figures to `results/`.

---

## Run the Full Test Suite

```bash
pytest tests/ -v
```

Current status: **47/47 tests passing.**

---

# Configuration

Configuration files are stored under `configs/`. Hydra-style experiment configs (`experiment_*.yaml`) will drive the Phase 2+ training entrypoint.

```yaml
# configs/model_lstm.yaml
model:
  type: LSTM
  hidden_size: 32
  num_layers: 1
  sequence_length: 30
  n_epochs: 200
  patience: 20
```

---

# Testing

| Test Suite | Description |
|------------|-------------|
| `test_capm.py` | Static beta math correctness, OLS cross-check |
| `test_kalman.py` | Filter convergence, regime-shift responsiveness |
| `test_rolling_beta.py` | No-lookahead guarantee |
| `test_data_pipeline.py` | Loaders, macro alignment, leakage checks |
| `test_lstm_beta.py` | Model shapes, forward pass, delta sequences |
| `test_train_pipeline.py` | End-to-end training smoke test |
| `test_metrics.py` | RMSE/MAE/DM correctness, edge cases |

**Running all tests:**

```bash
pytest tests/
```

---

# Troubleshooting

## Backend won't start / imports fail

Ensure `pip install -e .` was completed in the active environment.

---

## FRED macro download fails

Verify `.env` contains a valid `FRED_API_KEY`. The script raises a clear error if it is missing.

---

## Data files not found

Run `python scripts\download_data.py` first. Raw data is gitignored by design and fully regenerable.

---

## Python version mismatch

Neural CAPM requires Python 3.12 (pinned in `pyproject.toml`). Check with `python --version`.

---

# Frequently Asked Questions

## Does Neural CAPM require a GPU?

No. The current LSTM pipeline trains on CPU. A GPU speeds up larger experiments (Phase 3/4) but is not required.

---

## Does Neural CAPM trade or provide financial advice?

No. This is a research project for estimating systematic risk. It does not execute trades and is not investment advice.

---

## Why did the LSTM fail to beat persistence?

The Kalman filter's target increments are near a driftless random walk — the theoretically optimal forecast is "no change." A single-stock feature set cannot out-predict that floor unless it uncovers genuine exploitable structure; the LSTM did not. This is documented as a structural finding, and Phase 4 is designed around the one channel that *can* add signal: cross-company information.

---

## Can I add my own universe?

Yes. Update the `UNIVERSE` list in `scripts/download_data.py` and the configs. The pipeline is data-driven.

---

## How are results validated?

Every comparison is backed by a Diebold-Mariano significance test, no-lookahead guarantees are unit-tested, and negative results are reported alongside positive ones.

---

# Continuous Integration

Recommended GitHub Actions workflow:

- Linting (black, isort, ruff via pre-commit)
- Unit Tests (`pytest tests/`)
- Documentation Checks

Every pull request should pass automated validation before merging.

---

# Contributing

Contributions of all sizes are welcome.

To contribute:

1. Fork the repository.
2. Create a feature branch.

```bash
git checkout -b feature/amazing-feature
```

3. Commit changes.

```bash
git commit -m "Add amazing feature"
```

4. Push.

```bash
git push origin feature/amazing-feature
```

5. Open a Pull Request.

---

## Contribution Guidelines

Please ensure:

- Code is documented.
- New features include tests.
- Existing functionality is not broken (47/47 must stay green).
- Pull requests remain focused.
- Follow black / isort / ruff style.

---

# Security

If you discover a security vulnerability, **please do not disclose it publicly immediately**. Instead, report it privately to the maintainers. Responsible disclosure helps protect users while fixes are prepared.

---

# Roadmap

## Completed

- Environment and package scaffolding
- Classical baselines (static, rolling, Kalman) with DM validation
- Leakage-safe macro/technical feature pipeline
- LSTM beta training pipeline with honest evaluation

---

## In Progress

- Phase 3: Bayesian uncertainty quantification (P(β))

---

## Planned

- Phase 4: Graph-temporal model (GNN + temporal layer) exploiting cross-company structure
- Phase 5: Portfolio construction, explainability (SHAP / Integrated Gradients), final writeup
- Extended universe (larger NIFTY / cross-market)
- Fama-French factor integration
- Publication-grade paper (`paper/`)

---

# Open Source Philosophy

Neural CAPM is built on the belief that quantitative research should be reproducible, transparent, and accessible.

Accordingly:

- No proprietary algorithms are required.
- Source code is publicly available.
- Dependencies are openly documented.
- Installation is reproducible from scratch.
- Results, including negative findings, are independently verifiable.

---

# References

This project builds upon classical and modern research in financial econometrics and machine learning, including:

- Sharpe, W. F. (1964). *Capital Asset Prices: A Theory of Market Equilibrium under Conditions of Risk.*
- Lintner, J. (1965). *The Valuation of Risk Assets and the Selection of Risky Investments in Stock Portfolios and Capital Budgets.*
- Kalman, R. E. (1960). *A New Approach to Linear Filtering and Prediction Problems.*
- Diebold, F. X. & Mariano, R. S. (1995). *Comparing Predictive Accuracy.*
- Fama, E. F. & French, K. R. (1993). *Common Risk Factors in the Returns on Stocks and Bonds.*
- Hochreiter, S. & Schmidhuber, J. (1997). *Long Short-Term Memory.*
- Kipf, T. N. & Welling, M. (2017). *Semi-Supervised Classification with Graph Convolutional Networks.*
- Gal, Y. & Ghahramani, Z. (2016). *Dropout as a Bayesian Approximation.*

Full bibliography: [`paper/references.bib`](paper/references.bib)

---

# Citation

If Neural CAPM contributes to your research, please cite it.

```bibtex
@software{NeuralCAPM2026,
  title={Neural CAPM: Time-Varying Systematic Risk Estimation with Neural Networks},
  author={Kumar, Aditya},
  year={2026},
  url={https://github.com/adt-kmr/neural-capm}
}
```

---

# License

This repository is released under the **MIT License**.

See the accompanying **LICENSE** file for details.

---

# Acknowledgements

We gratefully acknowledge the open-source tools and research communities that made Neural CAPM possible:

- The maintainers of [pandas](https://pandas.pydata.org), [numpy](https://numpy.org), [scipy](https://scipy.org), and [statsmodels](https://www.statsmodels.org)
- [PyTorch](https://pytorch.org) Contributors
- [yfinance](https://github.com/ranaroussi/yfinance) and FRED (Federal Reserve Bank of St. Louis)
- The [pytest](https://pytest.org) and [Jupyter](https://jupyter.org) ecosystems

---

# Support the Project

If you find Neural CAPM useful:

- Star this repository
- Fork the project
- Contribute improvements
- Report issues
- Suggest new features

Every contribution, large or small, helps improve the project.

---

<div align="center">

# Neural CAPM

### Establish - Learn - Quantify - Generalize

**Building statistically rigorous, data-driven estimates of systematic risk through neural networks and classical econometrics.**

</div>
