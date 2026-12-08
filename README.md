# Trading-Assist

[![CI](https://github.com/MaazAyoob/Trading-Assist/actions/workflows/ci.yml/badge.svg)](https://github.com/MaazAyoob/Trading-Assist/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB.svg)](https://react.dev/)

**Trading-Assist** is an open-source, deterministic quantitative crypto market research and trading intelligence platform built with **FastAPI**, **React + TypeScript**, **TradingView Lightweight Charts**, and **Tailwind CSS**.

- **Repository**: https://github.com/MaazAyoob/Trading-Assist
- **Live Frontend**: https://trading-assist-website.vercel.app
- **Mode**: `SHADOW / ANALYSIS ONLY` — zero automated execution, zero broker order routing, zero financial guarantees.

---

## 1. Project Overview

Trading-Assist ingests public cryptocurrency OHLCV market data, enforces strict data-quality validation, computes non-repainting technical indicators, market structure, and multidimensional market regimes, and synthesizes auditable multi-factor research signals, analytical trade plans, historical backtests, factor forensics, and live shadow-validation metrics.

Every computation in the pipeline is deterministic and rule-based: given the same closed-candle history and configuration, every module produces identical, inspectable mathematical outputs and score traces.

---

## 2. Problem Being Addressed

Retail and experimental trading tools often suffer from:

- **Opaque "black-box" scores** presented as win probabilities or profit guarantees without mathematical attribution.
- **Repainting and future data leakage**, where unconfirmed intrabar pivots or lookahead windows silently inflate historical backtest metrics.
- **Unvalidated data gaps**, where missing or malformed exchange candles are silently interpolated.
- **Forced directional bias**, where systems emit trades during choppy, low-liquidity, or conflicting market regimes instead of explicitly classifying `NO_TRADE` or `WAIT`.

Trading-Assist addresses these problems by separating confirmed closed candles (`CLOSED`) from forming candles (`UPDATING`), enforcing causal confirmation delays, exposing full mathematical score traces, and treating `NO_TRADE` as a first-class analytical state.

---

## 3. Key Features

- **Data Quality & Integrity Layer (`app/data/quality.py`)**: Geometric OHLC bounds verification, duplicate timestamp suppression, chronological ordering checks, gap detection, and staleness tracking without synthetic candle fabrication.
- **Non-Repainting Indicator Suite (`app/indicators/`)**: Trend (EMA 9/21/50/100/200, Rolling 24h VWAP, ADX/+DI/-DI, Supertrend), Momentum (RSI, MACD, Stochastic RSI, ROC), Volatility (ATR, Bollinger Bands), and Volume (Volume SMA, RVol, OBV).
- **Causal Market Structure Engine (`app/structure/`)**: Pivot swings (`LEFT=3, RIGHT=3`) confirmed strictly at $T_{N+3}$, close-confirmed Break of Structure (BOS), Change of Character (CHoCH) transition tracking, and ATR-relative Support & Resistance zone clustering.
- **Multidimensional Market Regime Classifier (`app/regime/`)**: Independent evaluation across direction, trend strength, rolling ATR% percentile volatility, momentum, and volume, paired with weighted rule-consistency `evidence_strength`.
- **Multi-Factor Signal Research Engine (`app/signals/`)**: Auditable scoring across 4 evidence groups (Trend, Momentum, Structure, Volume), contextual regime/volatility modifiers, conflict and S/R proximity penalties, and explicit `LONG_SETUP`, `SHORT_SETUP`, `NEUTRAL`, and `WAIT` states.
- **Deterministic Trade Decision & Risk Planner (`app/trade_decision/`)**: 11-step `DecisionEvaluator` generating `BUY`, `SELL`, or `NO_TRADE` analytical trade plans with ATR-bounded stop losses and R:R-gated targets.
- **Multi-Horizon Profiles & Independent Scalp Engines (`app/profiles/`, `app/scalp/`, `app/scalp_v2/`)**: Isolated research configurations across `1m`, `5m`, `15m`, `4h`, and `1d` horizons, including dedicated 1-minute scalp diagnostics and evaluation.
- **Causal Historical Backtesting (`app/backtesting/`)**: Dual-mode (`CAUSAL_REFERENCE` and `CAUSAL_INCREMENTAL`) forward-horizon evaluator computing MFE/MAE, subperiod breakdowns, transaction-cost sensitivity, and moving-block bootstrap confidence intervals.
- **Signal Forensics & Strategy Research (`app/forensics/`, `app/strategy_research/`)**: Pre/post-signal timing diagnostics (trend-chasing detection), signal clustering, score calibration monotonicity, and controlled Train/Validation/Test experiment registries.
- **Real-Time Shadow Validation (`app/shadow_validation/`)**: Forward-only observation sessions comparing baseline and candidate signal streams with drift monitoring and zero order execution.
- **Interactive Trading Terminal UI (`frontend/`)**: Candlestick chart with toggleable overlays, indicator matrices, regime/structure/signal panels, and dedicated Backtesting, Forensics, Strategy Lab, and Shadow Validation dashboards.

---

## 4. Technical Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                   Binance Public Market Data APIs                    │
│        REST: data-api.binance.vision   WS: data-stream.binance.vision│
└───────────────────────────────┬──────────────────────────────────────┘
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│                      FastAPI Backend (backend/)                      │
│                                                                      │
│  WebSocket Manager & Quality Validator (app/data/)                   │
│         │                                                            │
│         ▼                                                            │
│  Quantitative Pipeline:                                              │
│  Indicators ──► Structure ──► Regime ──► Signals ──► Trade Decision  │
│         │                                                            │
│         ├──► Profiles (1m/5m/15m/4h/1d) & Scalp V1 / V2              │
│         └──► Backtesting ──► Forensics ──► Strategy Research/Shadow  │
│                                                                      │
│  Persistence: Async SQLAlchemy (SQLite default / PostgreSQL optional)│
│  Interfaces:  REST (/api/v1/*)  +  WebSocket (/ws/market/{sym}/{tf}) │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ HTTP + WS (JSON)
                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│               React + TypeScript Frontend (frontend/)                │
│                                                                      │
│  Zustand Store ──► TradingView Lightweight Charts + Research Panels  │
│  (Hero Decision, Watchlist, Indicators, Regime, Structure,           │
│   Backtesting, Forensics, Shadow Validation, Strategy Lab)           │
└──────────────────────────────────────────────────────────────────────┘
```

### Repository Structure

```
Trading-Assist/
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/     # market, analysis, trade_decision, profiles, scalp, scalp_v2,
│   │   │                         # forensics, backtesting, strategy_research, shadow, health, ws
│   │   ├── backtesting/          # Dual-mode causal backtester, dataset manager, bootstrap stats
│   │   ├── core/                 # Settings, logging, timeframes, custom exceptions
│   │   ├── data/                 # Binance REST provider, Quality validator, WebSocket manager
│   │   ├── db/                   # Async SQLAlchemy engine & session management
│   │   ├── forensics/            # Factor attribution, calibration, timing & clustering forensics
│   │   ├── indicators/           # Pure deterministic technical indicators
│   │   ├── models/               # SQLAlchemy ORM models
│   │   ├── profile_validation/   # Multi-profile comparison & evaluation
│   │   ├── profiles/             # 1m, 5m, 15m, 4h, 1d profile configurations & registry
│   │   ├── regime/               # Multidimensional market regime classifier
│   │   ├── scalp/                # SCALP_STRATEGY_V1 1m deterministic engine
│   │   ├── scalp_v2/             # SCALP_STRATEGY_V2 diagnostics, evaluation & trade plan
│   │   ├── shadow_validation/    # Real-time shadow sessions, drift & outcome tracking
│   │   ├── signals/              # Multi-Factor Signal Research Engine & conflict detector
│   │   ├── strategy_research/    # Train/Val/Test candidate filter experiment framework
│   │   ├── structure/            # Pivot swings, BOS, CHoCH, S/R clustering
│   │   ├── trade_decision/       # 11-step deterministic TradePlan & risk planner
│   │   └── main.py               # FastAPI application entrypoint & CORS middleware
│   ├── data/                     # Compact research fixtures (profiles, research, forensics, 500-bar sample)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/           # chart, indicators, regime, structure, intelligence, trade-decision,
│   │   │                         # profiles, scalp, backtesting, forensics, shadow, strategy-lab, layout, market
│   │   ├── services/             # REST client (api.ts) & auto-reconnecting WebSocket client
│   │   ├── stores/               # Zustand state store (marketStore.ts)
│   │   └── types/                # TypeScript domain interfaces
│   ├── .env.example
│   ├── package.json
│   └── vite.config.ts
├── docs/                         # Detailed math specs (indicators.md, regime.md, structure.md, signals.md)
├── scratch/                      # Developer diagnostic & verification scripts
├── tests/
│   ├── unit/                     # Unit, math, causality, API & regression tests
│   └── integration/              # Live Binance public REST integration tests
├── .env.example
├── LICENSE                       # Apache License 2.0
└── README.md
```

---

## 5. Backend Architecture

The backend is built on **FastAPI** with asynchronous SQLAlchemy (`sqlite+aiosqlite` by default, `asyncpg` supported for PostgreSQL).

- **Application Lifespan (`backend/app/main.py`)**: Initializes structured logging, creates database tables via `init_db()`, and starts background WebSocket ingestion for `DEFAULT_SYMBOL` (`BTCUSDT`) on `1m`, `15m`, and `1h` timeframes.
- **CORS & Error Handling**: Configured via `BACKEND_CORS_ORIGINS` plus `VERCEL_ORIGIN_REGEX`, with fallback middleware ensuring CORS headers are attached even on 500 responses.
- **API Route Groups (`backend/app/api/v1/router.py`)**:
  - `/api/v1/market` — Historical klines, 24h ticker, order book, recent trades, connection status, supported symbols (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`) and timeframes (`1m`, `5m`, `15m`, `1h`, `4h`, `1d`).
  - `/api/v1/analysis` — Indicators, regime, structure, signal, signal explanation, historical series, and data quality.
  - `/api/v1/trade-decision` — Current analytical `TradePlan`, historical plans, and full audit trace.
  - `/api/v1/profiles` — Profile registry, multi-horizon context alignment, and profile comparison.
  - `/api/v1/scalp` & `/api/v1/scalp-v2` — V1/V2 1m scalp signals, comparison, stats, history, evaluation, and timing diagnostics.
  - `/api/v1/analysis/forensics` — Summary, factor attribution, timing, regimes, structure, conflicts, and score calibration.
  - `/api/v1/backtesting` — Trigger causal backtests, list runs, and query run metrics and signal outcomes.
  - `/api/v1/strategy-research` — Baseline and candidate experiment registry and partition comparisons.
  - `/api/v1/shadow` — Shadow validation session lifecycle (`start`, `pause`, `resume`, `stop`), signals, metrics, drift, and alerts.
  - `/api/v1/health` — Service health probe.

---

## 6. Frontend Architecture

The frontend is a **React 19 + TypeScript + Vite 8** single-page application styled with **Tailwind CSS** and managed via **Zustand** (`frontend/src/stores/marketStore.ts`).

- **Charting (`components/chart/TradingViewChart.tsx`)**: Powered by `lightweight-charts` v5, rendering candlesticks with toggleable EMA ribbons, VWAP, Bollinger Bands, Supertrend, pivot swings, Support/Resistance zones, and research signal markers.
- **Decision & Mode Awareness (`App.tsx`)**: Automatically switches the top hero view between `ScalpHero` (when `SCALP_1M_V1` is active) and `TradeDecisionHero` for multi-horizon profiles, with responsive panel toggles and a persistent `SHADOW / ANALYSIS ONLY` disclaimer footer.
- **Research Tabs (`components/layout/BottomMetricsShell.tsx`)**: Hosts Indicator Matrix, Market Regime, Market Structure, Multi-Factor Signal, Backtesting, Forensics, Shadow Validation, Profile Comparison, and Strategy Lab views.

---

## 7. Quantitative Research Pipeline

All research outputs flow strictly sequentially from validated market observations:

1. **Data Quality Gate (`MarketDataQualityValidator`)**: Validates geometric bounds ($H \ge \max(O, C)$, $L \le \min(O, C)$, positive OHLC, non-negative volume), deduplicates timestamps, verifies ordering, and classifies dataset health (`HEALTHY`, `WARNING`, `INVALID`, `INSUFFICIENT_DATA`, `OFFLINE`).
2. **Technical Indicators (`IndicatorEngine`)**: Enforces explicit warmup lengths (e.g., `EMA_200` returns `null` until bar index $\ge 199$). See [docs/indicators.md](docs/indicators.md).
3. **Market Structure (`MarketStructureEngine`)**: Separates `CONFIRMED` swings (confirmed only after 3 subsequent bars close) from `DEVELOPING` swings, detects close-confirmed BOS/CHoCH events, and clusters S/R zones. See [docs/structure.md](docs/structure.md).
4. **Market Regime (`MarketRegimeEngine`)**: Evaluates 6 independent environmental dimensions and synthesizes `overall_regime` (`TRENDING_BULLISH`, `TRENDING_BEARISH`, `HIGH_VOLATILITY`, `LOW_VOLATILITY`, `RANGING`, `TRANSITION`, `UNCERTAIN`). See [docs/regime.md](docs/regime.md).
5. **Signal Scoring (`MultiFactorSignalEngine`)**: Computes directional evidence, applies contextual multipliers and conflict penalties, and emits `ResearchSignal`. See [docs/signals.md](docs/signals.md).
6. **Analytical Trade Planning (`TradeDecisionEngine`)**: Applies the 11-step `DecisionEvaluator` to either construct an entry/stop/target `TradePlan` or explicitly output `NO_TRADE`.

---

## 8. Market Data Flow

1. **Historical Hydration**: On symbol or timeframe change, the frontend requests `/api/v1/market/klines` and analysis endpoints; `BinanceMarketDataProvider` fetches public OHLCV klines from `BINANCE_REST_BASE_URL` (`https://data-api.binance.vision`).
2. **Live Streaming (`ws_manager.py`)**: Subscribes to Binance public `@kline_<tf>` and `@ticker` streams over `BINANCE_WS_BASE_URL` (`wss://data-stream.binance.vision`).
3. **Closed vs. Forming Separation**:
   - **Live Forming Updates (`UPDATING`)**: Broadcast in real time for chart preview while keeping confirmed historical snapshots untouched.
   - **Confirmed Candle Close (`CLOSED`)**: Triggers deterministic snapshot updates for indicators, structure, regime, signals, trade decisions, and active shadow-validation sessions.
4. **Resilience**: `MarketWebSocketClient` uses exponential backoff (up to 50 attempts, capped at 15s), while `ws_manager.py` detects regional HTTP 451/403 restrictions cleanly.

---

## 9. Signal Generation Methodology

The Phase 5 `MultiFactorSignalEngine` combines four capped directional factor groups on $[-100.0, +100.0]$:

$$\text{BaseScore} = 0.30\,\text{Trend} + 0.20\,\text{Momentum} + 0.35\,\text{Structure} + 0.15\,\text{Volume}$$

$$\text{NetScore} = (\text{BaseScore} \times \text{RegimeModifier} \times \text{VolatilityModifier}) - \text{Penalties}$$

- **Modifiers & Penalties**: Regime compatibility ($0.70\times$–$1.00\times$), volatility quality ($0.60\times$–$1.00\times$), opposing structure/trend ($-25$ pts), S/R proximity within $0.25\times\text{ATR}$ ($-25$ pts), and low breakout volume ($-15$ pts).
- **Important Statistical Distinction**: `score` (e.g. `+52.7`) and `evidence_strength` (`0.0–100.0`) are **deterministic indicator-and-rule alignment scores** — they are **not** calibrated statistical win probabilities or expected returns.
- **Independent Scalp Engines**:
  - `SCALP_STRATEGY_V1` (`app/scalp/`): 1m scoring (`BUY` $\ge +45$, `SELL` $\le -45$, otherwise `NO_TRADE`).
  - `SCALP_STRATEGY_V2` (`app/scalp_v2/`): 1m multi-timeframe scoring (`BUY` $\ge +35$, `SELL` $\le -35$, `WATCH` in $\pm[20, 34.99]$, `NO_TRADE` in $[-19.99, +19.99]$) with a 2-candle cooldown.

---

## 10. Risk and Invalidation Analysis

The `TradeDecisionEngine` (`app/trade_decision/`) enforces strict gating before emitting an actionable `TradePlan`:

- **Data Quality & Minimum Score**: Unhealthy/insufficient data or alignment scores below `min_alignment_score_actionable` (`50.0`) resolve to `NO_TRADE`.
- **Stop-Loss Bounds (`stops.py`)**: Anchored structurally with a `0.50 * ATR` buffer and rejected as `NO_TRADE` if stop distance falls outside `[0.30, 3.50] ATR`.
- **Risk-Reward Gates (`targets.py`, `risk.py`)**: Canonical targets (`1.25R`, `2.00R`, `3.00R`) adjusted for nearby structural S/R barriers; setups failing minimum R:R gates (`1.20` for TP1, `1.50` for TP2, `2.00` for TP3) are rejected as `NO_TRADE`.
- **Plan Expiration**: Analytical setups carry a validity horizon (`default_max_valid_candles = 12`) and explicit invalidation price levels.

---

## 11. Historical Validation and Backtesting

- **Causal Backtest Engine (`app/backtesting/engine.py`)**: Replays closed bars sequentially without lookahead bias (`CAUSAL_REFERENCE` $O(N^2)$ oracle and bit-equivalent `CAUSAL_INCREMENTAL` $O(N)$ mode).
- **Metrics & Statistics (`metrics.py`, `statistics.py`)**: Measures forward returns across configurable horizons (default `1, 3, 5, 10, 20` bars), Maximum Favorable/Adverse Excursion (MFE/MAE), optional fee/slippage models (`fee_bps`, `slippage_bps`), and moving-block bootstrap 95% confidence intervals (accounting for overlapping-bar autocorrelation).
- **Forensics & Strategy Research**:
  - `SignalForensicsEngine` evaluates pre-signal vs. post-signal returns to flag trend chasing, measures clustering run lengths, and grades score monotonicity.
  - `StrategyResearchEngine` evaluates candidate filters strictly across chronological `TRAIN`, `VALIDATION`, and `TEST` splits (pre-computed artifacts in `backend/data/research/experiment_registry.json` show `BASELINE` marked `VALIDATION_FAILED`, demonstrating honest research reporting rather than curve-fitted claims).
- **Backtest Limitations**: Historical forward returns do not account for order-book liquidity impact, exchange outages, funding rates, or future regime shifts.

---

## 12. Installation Instructions

### Prerequisites

- **Python 3.11+** (recommended: [`uv`](https://docs.astral.sh/uv/) or standard `python -m venv`)
- **Node.js 18+** (tested with Node.js v26.13.0 and npm 11.20.0)
- **Git**

### Clone & Install

```bash
git clone https://github.com/MaazAyoob/Trading-Assist.git
cd Trading-Assist
```

**Backend (using `uv` or `pip`):**

```bash
uv venv backend/.venv --python 3.11
# Windows PowerShell:
backend\.venv\Scripts\Activate.ps1
# Linux / macOS:
source backend/.venv/bin/activate

pip install -r backend/requirements.txt
```

**Frontend:**

```bash
cd frontend
npm ci
```

---

## 13. Environment Configuration

Copy the sample environment files before running locally:

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env.local
```

### Key Variables

| Variable | Default | Description |
| --- | --- | --- |
| `PROJECT_NAME` | `"Crypto AI Trading Intelligence"` | FastAPI application title |
| `DEBUG` | `true` | Set to `false` in production |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `BACKEND_CORS_ORIGINS` | Localhost + Vercel URLs | Comma-separated or JSON array of allowed origins |
| `DATABASE_URL` | `sqlite+aiosqlite:///./crypto_trading.db` | Async SQLAlchemy connection string |
| `BINANCE_REST_BASE_URL` | `https://data-api.binance.vision` | Public Binance REST endpoint |
| `BINANCE_WS_BASE_URL` | `wss://data-stream.binance.vision` | Public Binance WebSocket endpoint |
| `BINANCE_API_KEY` / `BINANCE_API_SECRET` | `""` | Optional; **not required** for public market data |
| `ENABLE_PAPER_TRADING` / `ENABLE_LIVE_TRADING` | `false` | Safety flags (live trading disabled) |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Frontend REST API base URL |
| `VITE_WS_BASE_URL` | Derived from `VITE_API_BASE_URL` | Optional explicit WebSocket URL |

---

## 14. Development Setup

Start the backend and frontend in separate terminals:

**Terminal 1 — Backend (run from `backend/` so relative fixture paths resolve):**

```bash
cd backend
.venv\Scripts\uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
# On Linux/macOS:
# .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Interactive API docs are available at `http://localhost:8000/docs` and `http://localhost:8000/redoc`.

**Terminal 2 — Frontend:**

```bash
cd frontend
npm run dev
```

Open `http://localhost:5173`.

**CLI Backtesting (run from `backend/`):**

```bash
python -m app.backtesting.run --symbol BTCUSDT --timeframe 15m --candles 1000
```

---

## 15. Testing Instructions

Run tests from the repository root:

```bash
# Offline unit, mathematical, causality, and API test suite
backend\.venv\Scripts\pytest.exe tests/unit -v

# Full test suite (204 tests, including live Binance public REST integration tests)
backend\.venv\Scripts\pytest.exe tests -v
```

*(Note: `tests/integration/` requires outbound HTTPS access to `data-api.binance.vision`.)*

Verify frontend TypeScript compilation and production bundling:

```bash
cd frontend
npx tsc --noEmit
npm run build
```

---

## 16. Deployment Instructions

- **Frontend (Vercel)**:
  - Root directory: `frontend`
  - Build command: `npm run build` (`tsc && vite build`)
  - Output directory: `dist`
  - Environment variable: `VITE_API_BASE_URL=https://<your-backend-host>`
- **Backend (Render / Container / VM)**:
  - Working directory: `backend`
  - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
  - Environment variables: `DEBUG=false`, `BACKEND_CORS_ORIGINS=["https://your-frontend-domain"]`, and `DATABASE_URL` (PostgreSQL `postgresql+asyncpg://...` recommended for persistent production storage).

---

## 17. Project Limitations

- **Analytical Scores Are Not Probabilities**: Rule-alignment scores (`-100` to `+100`) and `evidence_strength` (`0` to `100`) do not express calibrated statistical win probabilities.
- **No Trade Execution**: There is no portfolio accounting, position sizing engine, slippage-guaranteed fill simulator, or exchange order placement.
- **Market Regime & Non-Stationarity**: Crypto market microstructure shifts across volatility regimes; historical backtest metrics and research registries do not guarantee future behavior.
- **Exchange Connectivity & Geo-Restrictions**: Public Binance REST/WS endpoints may return HTTP `451` / `403` in restricted regions; `BINANCE_REST_BASE_URL` and `BINANCE_WS_BASE_URL` are configurable when needed.
- **In-Memory Runtime Buffers**: `ShadowRegistry` active state and `ScalpV2StrategyEngine` history buffers are held in memory (with disk persistence for shadow sessions under `data/shadow/sessions/`), so multi-worker deployments should run a single worker or externalize state.

---

## 18. Contribution Guidelines

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and our [Code of Conduct](CODE_OF_CONDUCT.md) before opening an issue or submitting a pull request.

---

## 19. Security Reporting Instructions

Please do **not** report security vulnerabilities through public GitHub issues. See [SECURITY.md](SECURITY.md) for responsible disclosure instructions and self-hosting security recommendations.

---

## 20. Disclaimer

**Trading-Assist is provided strictly for educational, quantitative research, and analytical purposes.**

- Nothing in this repository, API output, backtest report, or user interface constitutes financial, investment, trading, or legal advice.
- All signals (`LONG_SETUP`, `SHORT_SETUP`, `BUY`, `SELL`, `WATCH`, `WAIT`, `NEUTRAL`, `NO_TRADE`) are deterministic rule evaluations — **never** guaranteed predictions or profitable trading recommendations.
- Cryptocurrency markets involve substantial risk of loss. Always conduct independent research and assume full responsibility for any decisions made outside this software.
