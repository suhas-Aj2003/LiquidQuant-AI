# LiquidQuant AI — Stock Market Investment Planning & Predictive Analysis

An intelligent, production-oriented **NSE/BSE Stock Market Investment Planning and Predictive Analysis Platform** featuring a **FastAPI + PostgreSQL + SQLAlchemy + Alembic** backend, **4 trained ML forecasting models** (Random Forest, XGBoost, LSTM, Linear Regression), **graph-based shock & arbitration engines**, and an original **Apple iPhone Liquid Glass-inspired React + TypeScript UI**.

---

## Architecture Overview

```
┌────────────────────────────────────────────────────────────────────┐
│        React 19 + TypeScript + Vite + Tailwind + Framer Motion     │
│   Liquid Glass UI • Beginner Mode • Recharts • WebSocket Pulse     │
└───────────────────────────────┬────────────────────────────────────┘
                                │ HTTPS REST (/api/v1/*) + WSS (/ws/market)
┌───────────────────────────────▼────────────────────────────────────┐
│                    FastAPI Backend (Python 3.12+)                  │
│  • Auth (JWT + bcrypt) • Rate Limiting (slowapi) • APScheduler     │
│  • 22 Dedicated Feature Services (Core 1–16 + Priority 17–22)      │
│  • Trained ML Bundle: RF, XGBoost, LSTM (Keras), Linear Regression │
└───────────────────────────────┬────────────────────────────────────┘
                                │ SQLAlchemy 2.0 + Alembic Migrations
┌───────────────────────────────▼────────────────────────────────────┐
│               PostgreSQL 16 (SQLite fallback for dev)              │
│   29 Normalized Tables • SHA-256 Provenance • Hash-Chain Audit     │
└────────────────────────────────────────────────────────────────────┘
```

---

## All 22 Implemented Features

| # | Feature | Backend Module | API Endpoint |
|---|---------|---------------|--------------|
| 1 | Market-Data Acquisition & Processing (NSE/BSE, OHLCV validation, dedup, delayed/historical honesty) | `app/services/market_data.py` | `GET /api/v1/market/overview`, `/history/{symbol}`, `/quote/{symbol}` |
| 2 | Market & Asset Forecasting (RF, XGBoost, LSTM, Linear Regression) | `app/services/forecasting.py` | `GET /api/v1/market/forecast/{symbol}` |
| 3 | News Sentiment in Stock Analysis | `app/services/news_sentiment.py` | `GET /api/v1/market/news/{symbol}` |
| 4 | Technical-Indicator Feature Engineering (SMA, EMA, RSI, MACD, BB, ATR, OBV, VWAP) | `app/services/technical_indicators.py` | `GET /api/v1/market/indicators/{symbol}` |
| 5 | Investor Risk-Profile Assessment | `app/services/risk_profile.py` | `POST /api/v1/portfolio/risk-profile` |
| 6 | Personalized Portfolio Construction | `app/services/portfolio_builder.py` | `POST /api/v1/portfolio/construct` |
| 7 | Portfolio Optimization & Allocation (SciPy SLSQP) | `app/services/portfolio_optimizer.py` | `POST /api/v1/portfolio/optimize` |
| 8 | Virtual-Capital Market Simulation (Paper Trading) | `app/services/virtual_trading.py` | `GET/POST /api/v1/portfolio/virtual*` |
| 9 | Inter-Asset Dependency Network (NetworkX) | `app/services/dependency_network.py` | `GET /api/v1/risk/dependency-network` |
| 10 | Market-Regime Classification & Detection (GMM + Trend/Vol) | `app/services/market_regime.py` | `GET /api/v1/risk/market-regime` |
| 11 | Regime-Conditioned Risk & Action Controls | `app/services/regime_controls.py` | `GET /api/v1/risk/regime-controls` |
| 12 | Graph-Based Shock Propagation Simulation | `app/services/shock_propagation.py` | `POST /api/v1/risk/shock-propagation` |
| 13 | Counterfactual Portfolio Stress Scenarios | `app/services/stress_testing.py` | `POST /api/v1/risk/stress-test` |
| 14 | Data Provenance & Integrity Verification | `app/services/provenance.py` | `GET /api/v1/governance/provenance` |
| 15 | Tamper-Evident Audit & Human Oversight (SHA-256 Hash Chain) | `app/services/audit_log.py` | `GET /api/v1/governance/audit-logs` |
| 16 | Scenario-Error Feedback Recalibration | `app/services/recalibration.py` | `POST /api/v1/governance/recalibrate` |
| **17** | **Error-Attributed Edge Re-Weighting (Priority)** | `app/services/edge_reweighting.py` | `POST /api/v1/priority/edge-reweighting` |
| **18** | **Conformal Shock-Loss Bands with Gated Actions (Priority)** | `app/services/conformal_shock.py` | `POST /api/v1/priority/conformal-shock` |
| **19** | **Behavioral Reaction Simulation with Capitulation Threshold (Priority)** | `app/services/behavioral_sim.py` | `POST /api/v1/priority/behavioral-sim` |
| **20** | **Learned Propagation-Delay Windows (Priority)** | `app/services/propagation_delay.py` | `GET /api/v1/priority/propagation-delay` |
| **21** | **Error-Driven Multi-Layer Graph Arbitration (Priority)** | `app/services/graph_arbitration.py` | `GET /api/v1/priority/graph-arbitration` |
| **22** | **Simulation-in-the-Loop Action Ranking with Friction (Priority)** | `app/services/action_ranking.py` | `POST /api/v1/priority/action-ranking` |

---

## Local Setup & Installation

### 1. Backend
```bash
cd backend
cp .env.example .env
pip install -r requirements.txt
# Train / refresh the 4 ML models on NSE market history (artifacts already included in app/ml/artifacts/)
python -m app.ml.train_models
# Apply database migrations (PostgreSQL or dev SQLite fallback)
alembic upgrade head
# Start FastAPI server
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```
Open `http://localhost:5173`.

### 3. Production Stack via Docker Compose (PostgreSQL 16 + Backend + Frontend)
```bash
docker compose up --build -d
```

---

## Running Tests
```bash
# Backend unit, ML, DB & 22-feature API integration suite
cd backend && python -m pytest -v

# Frontend unit & UI tests + TypeScript production build
cd frontend && npm test && npm run build
```

See [docs/PRIORITY_FEATURES_DEEP_DIVE.md](docs/PRIORITY_FEATURES_DEEP_DIVE.md), [docs/DEPLOYMENT_AND_DATABASE.md](docs/DEPLOYMENT_AND_DATABASE.md), and [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md) for full technical documentation.
