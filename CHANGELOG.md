# Changelog

All notable changes to **Trading-Assist** are documented in this file.

## [1.0.0] — 2026-12-08

### Added
- **GitHub Actions CI (`.github/workflows/ci.yml`)**: Automated CI pipeline running on pushes and pull requests to `main` with least-privilege permissions (`contents: read`), Python 3.11 offline unit tests (`pytest tests/unit -v`), and Node.js 22 LTS TypeScript typecheck + Vite production build (`npx tsc --noEmit && npm run build`).
- **Licensing & Governance**: Apache License 2.0 ([LICENSE](LICENSE)), [NOTICE](NOTICE), [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and `.github/` issue/PR templates.
- **Documentation & Configuration**: Comprehensive [README.md](README.md) covering architecture, quantitative research pipeline, risk gating, backtesting, forensics, deployment, limitations, and disclaimers; root [.gitignore](.gitignore), updated [.env.example](.env.example), and [frontend/.env.example](frontend/.env.example).

### Changed
- **Offline Unit Test Isolation**: Mocked `BinanceMarketDataProvider` and FastAPI dependency overrides in [test_analysis_api.py](tests/unit/test_analysis_api.py), [test_backtest_engine.py](tests/unit/test_backtest_engine.py), and [test_signal_api.py](tests/unit/test_signal_api.py) so `tests/unit/` runs deterministically without live exchange connectivity.
- **Repository Hygiene**: Untracked local SQLite databases (`*.db`), compiled Python bytecode (`__pycache__/`), generated shadow session outputs, and bulk historical JSON dumps while preserving compact research fixtures and registries; sanitized relative paths in `backend/data/manifest.json`.

### Verified Platform Capabilities (v1.0.0 Baseline)
- **FastAPI Backend (`backend/app/`)**: Public Binance REST & WebSocket ingestion, `MarketDataQualityValidator`, pure technical indicators, causal market structure (swings, BOS, CHoCH, S/R), multidimensional regime classifier, multi-factor signal research engine, 11-step `TradeDecisionEngine` (`BUY`/`SELL`/`NO_TRADE`), multi-horizon profiles (`1m`, `5m`, `15m`, `4h`, `1d`), `SCALP_STRATEGY_V1` & `SCALP_STRATEGY_V2`, causal dual-mode backtesting, signal forensics, strategy research registry, and `SHADOW / ANALYSIS ONLY` validation.
- **React + TypeScript Frontend (`frontend/`)**: TradingView Lightweight Charts terminal UI, Watchlist, TickerBar, ProfileSelector, `TradeDecisionHero` / `ScalpHero`, Indicator/Regime/Structure/Signal panels, and Backtesting, Forensics, Shadow Validation, and Strategy Lab dashboards.

---

## Earlier Milestone History (from Git Log)

- `29ddbdd` — `ci: add GitHub Actions workflow and isolate unit tests from live exchange`
- `09770d7` — `chore: prepare Trading-Assist for open-source development`
- `fbfb708` — `feat: add scalp v2 diagnostics and timing analysis`
- `6a79623` — `fix mobile UI and responsive chart`
- `6bd7ab6` / `887f668` / `99e4e5d` / `40ab61e` — `Fix production frontend backend connection`
- `23be31a` — `fix: Binance live market data connectivity`
- `cbef4c0` — `Phase 12.1 scalp strategy`
