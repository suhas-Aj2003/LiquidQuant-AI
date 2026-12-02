# Feature & System Validation Report

**Date:** 2026-12-02  
**Project:** LiquidQuant AI — AI-Based Stock Market Investment Planning and Predictive Analysis

## 1. Automated Test Results
- **Backend (`pytest -v tests/test_all_22_features.py`):** **15 passed, 0 failed** in `8.70s` (with `TestClient` running outside sandbox socket restrictions).
  - Covers `/health`, all 22 feature endpoints, OHLCV deduplication/cleaning math, Wilder RSI edge case (`avg_loss == 0 -> 100.0`), 4-model ML inference (`Random Forest`, `XGBoost`, `LSTM`, `Linear Regression`), portfolio optimization, virtual trading ledger, SHA-256 provenance, append-only hash-chain audit verification, WebSocket `/ws/market`, PostgreSQL URL normalization (`postgres://` & `postgresql://` -> `postgresql+psycopg://`), and DB persistence across all 6 priority tables.
- **Frontend (`vitest run`):** **2 passed, 0 failed**.
- **Frontend Production Build (`tsc -b && vite build`):** **Passed** (`dist/index.html`, `dist/assets/index-*.css`, `dist/assets/index-*.js`).

## 2. Live Runtime Verification (`uvicorn` + `yfinance` + Priority 17–22)
Probed live against `http://127.0.0.1:8011`:
- `GET /health` -> `200 OK` (`database_backend: sqlite` locally because no local PostgreSQL instance is installed; `ml_models_ready: true`, `scheduler_running: true`)
- `GET /api/v1/market/overview` -> `200 OK` (`NIFTY=25670.0`, `data_mode=historical`, `is_open=False` at 23:53 IST)
- `POST /api/v1/priority/edge-reweighting` -> `200 OK` (`v2`, `modified=24`)
- `POST /api/v1/priority/conformal-shock` -> `200 OK` (`band=[-11.54, -3.46]`, `holdout_coverage=45.9%`, `gate=Action restricted`)
- `POST /api/v1/priority/behavioral-sim` -> `200 OK` (`stress=54.0`, `threshold=68.0`, `is_simulated_estimate=True`)
- `GET /api/v1/priority/propagation-delay` -> `200 OK` (`estimates=7`, `regime=Bullish`)
- `GET /api/v1/priority/graph-arbitration` -> `200 OK` (`layers=5`, `score=49.9`, `decision=Balanced Posture — Diversify & Monitor`)
- `POST /api/v1/priority/action-ranking` -> `200 OK` (`recommended_action=Increase diversification`, `options=6`)

## 3. Deployment Status & Remaining Gaps
- **Cloud Deployment:** Not yet live online because no cloud hosting CLIs (`render`, `vercel`, `railway`, `flyctl`, `gh`) or account credentials/tokens are present on this machine.
- **PostgreSQL:** `psql` / PostgreSQL server and Docker are not installed locally, so local verification ran against the SQLite dev fallback while `alembic` migrations and `postgresql+psycopg` URL normalization are verified and ready for cloud PostgreSQL (`render.yaml`, `docker-compose.yml`).
