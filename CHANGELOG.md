# Changelog

All notable changes to **Trading-Assist** are documented in this file.

## [Unreleased] — Open-Source Release Preparation

### Added
- **Licensing**: Added Apache License 2.0 ([LICENSE](LICENSE)) and [NOTICE](NOTICE).
- **Open-Source Documentation**: Expanded [README.md](README.md) to document the full architecture, quantitative research pipeline, backtesting, forensics, shadow validation, trade decision planning, multi-horizon profiles, and scalp engines.
- **Community & Governance Files**: Added [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [CHANGELOG.md](CHANGELOG.md), and GitHub issue/PR templates under `.github/`.
- **Environment & Hygiene**: Added root [.gitignore](.gitignore) and [frontend/.env.example](frontend/.env.example); updated [.env.example](.env.example).

### Changed
- **Repository Hygiene**: Untracked local SQLite databases (`*.db`), compiled Python bytecode (`__pycache__/`), generated shadow session logs, and bulk historical JSON dumps while preserving compact research fixtures and registries.
- **Manifest Sanitization**: Replaced local machine paths in `backend/data/manifest.json` with sanitized relative paths referencing the bundled 500-candle sample dataset.

---

## Existing Milestone History (from Git Log)

- `fbfb708` — `feat: add scalp v2 diagnostics and timing analysis`
- `6a79623` — `fix mobile UI and responsive chart`
- `6bd7ab6` / `887f668` / `99e4e5d` / `40ab61e` — `Fix production frontend backend connection`
- `23be31a` — `fix: Binance live market data connectivity`
- `cbef4c0` — `Phase 12.1 scalp strategy` (includes Data Quality, Indicators, Structure, Regime, Multi-Factor Signals, Backtesting, Forensics, Strategy Research, Shadow Validation, Trade Decision Engine, and Multi-Horizon Profiles)
