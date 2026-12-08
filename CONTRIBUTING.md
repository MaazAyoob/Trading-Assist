# Contributing to Trading-Assist

Thank you for your interest in contributing to **Trading-Assist**! This project is an open-source, deterministic quantitative market research and trading intelligence platform licensed under the [Apache License 2.0](LICENSE).

---

## Core Engineering & Research Principles

Before contributing, please align with the project's foundational architecture:

1. **Deterministic & Auditable Math**: All indicators, market structure detections, regime classifications, signal scores, and trade plans must be reproducible and strictly non-repainting on confirmed closed candles.
2. **Causal Integrity (Zero Future Leakage)**: Confirmed swings, BOS/CHoCH transitions, and historical backtests must only consume observations available at or before the evaluation timestamp ($T_N$). Forming candles (`UPDATING`) must remain strictly separated from confirmed closed candles (`CLOSED`).
3. **Research Transparency**:
   - Do **not** fabricate win rates, accuracy claims, or profitability guarantees.
   - Preserve the `NO_TRADE` / `WATCH` / `NEUTRAL` / `WAIT` analytical classifications.
   - Preserve `SHADOW / ANALYSIS ONLY` boundaries — **never** add automated broker execution, real-money order placement, or private credential handling to the research engines.
4. **No Silent Data Repair**: Data quality validation must never fabricate synthetic candles or interpolate missing prices.

---

## Development Setup

### Prerequisites

- **Python 3.11+** (recommended via [`uv`](https://docs.astral.sh/uv/) or standard `venv`)
- **Node.js 18+** and **npm**
- **Git**

### Backend Setup

```bash
python -m venv backend/.venv
# Windows (PowerShell):
backend\.venv\Scripts\Activate.ps1
# Linux / macOS:
source backend/.venv/bin/activate

pip install -r backend/requirements.txt
cp .env.example .env
```

Start the FastAPI backend from the `backend/` directory:

```bash
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend Setup

```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev
```

---

## Submitting Changes

1. **Fork & Branch**: Create a descriptive branch from `main` (e.g. `fix/ws-reconnect-backoff` or `docs/update-backtest-guide`).
2. **Keep Changes Focused**: Avoid unrelated formatting churn or refactoring frozen quantitative baselines without prior discussion in an issue.
3. **Verify Tests & Builds** before opening a Pull Request:
   ```bash
   # From repository root (offline unit suite):
   pytest tests/unit -v

   # Full suite (includes live Binance public REST integration tests):
   pytest tests -v

   # Frontend typecheck and production build:
   cd frontend && npx tsc --noEmit && npm run build
   ```
4. **Sanitize Artifacts**: Never commit `.env` files, API credentials, local `.db` SQLite files, `__pycache__/`, or personal filesystem paths.
5. **Open a Pull Request**: Complete the [Pull Request Template](.github/PULL_REQUEST_TEMPLATE.md) with test evidence and an explicit description of any quantitative or behavioral impact.

---

## Code Style

- **Python**: Type annotations on public functions and Pydantic models; docstrings explaining non-obvious invariants; keep modules cleanly decoupled.
- **TypeScript / React**: Strict TypeScript (`strict: true`); keep types synchronized with backend Pydantic schemas.

By participating in this project, you agree to abide by our [Code of Conduct](CODE_OF_CONDUCT.md).
