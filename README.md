# LiquidQuant AI — Stock Market Investment Planning & Predictive Analysis

An intelligent **NSE/BSE Stock Market Investment Planning and Predictive Analysis Platform** powered by **Streamlit** (primary UI), **Python Quantitative & ML Services**, **4 trained ML models** (Random Forest, XGBoost, Keras LSTM, Linear Regression), **22 preserved core & priority intelligence features**, **SQLAlchemy 2.0 + Alembic + PostgreSQL 16** (with local SQLite dev fallback), and an optional preserved **FastAPI** backend layer.

---

## Architecture Overview (Streamlit Community Cloud Ready)

```text
┌──────────────────────────────────────────────────────────────────────┐
│           Streamlit Frontend (streamlit_app.py + 23 pages/)          │
│  Dark Financial Theme • Plotly Charts • Beginner Guide • Auth UI     │
│  Controlled Market Polling (@st.fragment + TTL Cache)                │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │ Direct Python Service Calls
┌──────────────────────────────────▼───────────────────────────────────┐
│        Shared Python Application Services (backend/app/services)     │
│  • 22 Feature Engines (Core 1–16 + Highest-Priority 17–22)           │
│  • Auth (bcrypt + PyJWT) • SHA-256 Provenance & Audit Hash Chain     │
│  • 4 Trained ML Artifacts: RF, XGBoost, LSTM (Keras), Linear Reg.    │
│  • Optional FastAPI REST + WebSocket preserved in backend/app/main.py│
└──────────────────────────────────┬───────────────────────────────────┘
                                   │ SQLAlchemy 2.0 + Alembic Migrations
┌──────────────────────────────────▼───────────────────────────────────┐
│     Managed External PostgreSQL 16 (Production / Streamlit Cloud)    │
│   29 Normalized Tables • Strict Prod Mode (No Silent SQLite Fallback)│
└──────────────────────────────────────────────────────────────────────┘
```

---

## Repository Structure

```text
2_demo_project/
├── streamlit_app.py              # Primary Streamlit Community Cloud entrypoint
├── pages/                        # 23 dedicated Streamlit pages (Dashboard + 22 features + Settings)
├── ui/                           # Streamlit theme, Plotly charts, sidebar, runtime/caching/secrets bridge
├── backend/                      # Preserved FastAPI, SQLAlchemy models, Alembic, ML artifacts & 22 services
│   ├── app/
│   │   ├── api/                  # Optional FastAPI routes + /ws/market
│   │   ├── core/                 # Config (env + st.secrets), logging, JWT/bcrypt security
│   │   ├── db/                   # 29 ORM models + session pooling & strict Postgres guards
│   │   ├── ml/artifacts/         # scaler.joblib, random_forest.joblib, xgboost.joblib, linear_regression.joblib, lstm_model.keras, metadata.json
│   │   ├── schemas/              # Pydantic request validation schemas
│   │   └── services/             # All 22 feature engines + auth & governance services
│   ├── alembic/                  # Database schema migrations
│   └── tests/                    # Backend pytest suite (test_all_22_features.py)
├── scripts/
│   └── init_db.py                # Controlled one-time Alembic migration & seed script
├── tests/
│   └── test_streamlit_app.py     # Streamlit AppTest + ML parity + strict DB + E2E suite
├── .streamlit/
│   ├── config.toml               # Dark financial theme & headless server settings
│   └── secrets.toml.example      # Secrets template for Streamlit Cloud
├── requirements.txt              # Root-level deployment dependencies
└── frontend/                     # Original React 19 + Vite project (preserved, not run on Streamlit Cloud)
```

---

## All 22 Preserved Features & Sidebar Pages

| # | Feature | Streamlit Page | Underlying Service Module |
|---|---|---|---|
| — | Executive Dashboard (NIFTY, SENSEX, Regime, Sentiment, Forecast, Portfolio, Priority Status, 22-Feature Matrix) | `pages/dashboard.py` | Aggregated real services & DB |
| 1 | Market-Data Acquisition & Processing (NSE/BSE OHLCV, validation, dedup, delayed/historical honesty) | `pages/market_overview.py` | `backend/app/services/market_data.py` |
| 2 | Market & Asset Forecasting (Random Forest, XGBoost, LSTM, Linear Regression) | `pages/stock_prediction.py` | `backend/app/services/forecasting.py` |
| 3 | News Sentiment in Stock Analysis (YF + Google News RSS, SHA-256 dedup, lexicon + relevance) | `pages/news_sentiment.py` | `backend/app/services/news_sentiment.py` |
| 4 | Technical Indicator Feature Engineering (SMA, EMA, RSI, MACD, BB, ATR, OBV, VWAP) | `pages/technical_indicators.py` | `backend/app/services/technical_indicators.py` |
| 5 | Investor Risk-Profile Assessment | `pages/risk_assessment.py` | `backend/app/services/risk_profile.py` |
| 6 | Personalized Portfolio Construction | `pages/portfolio_construction.py` | `backend/app/services/portfolio_builder.py` |
| 7 | Portfolio Optimization & Allocation (SciPy SLSQP) | `pages/portfolio_optimization.py` | `backend/app/services/portfolio_optimizer.py` |
| 8 | Virtual-Capital Market Simulation (Paper Trading) | `pages/virtual_trading.py` | `backend/app/services/virtual_trading.py` |
| 9 | Inter-Asset Dependency Network (NetworkX) | `pages/dependency_network.py` | `backend/app/services/dependency_network.py` |
| 10 | Market-Regime Classification & Detection (GMM + Trend/Vol) | `pages/market_regime.py` | `backend/app/services/market_regime.py` |
| 11 | Regime-Conditioned Risk & Action Controls | `pages/market_regime.py` | `backend/app/services/regime_controls.py` |
| 12 | Graph-Based Shock Propagation Simulation | `pages/shock_propagation.py` | `backend/app/services/shock_propagation.py` |
| 13 | Counterfactual Portfolio Stress Scenarios | `pages/stress_testing.py` | `backend/app/services/stress_testing.py` |
| 14 | Data Provenance & Integrity Verification | `pages/data_provenance.py` | `backend/app/services/provenance.py` |
| 15 | Tamper-Evident Audit & Human Oversight (SHA-256 Hash Chain) | `pages/audit_governance.py` | `backend/app/services/audit_log.py` |
| 16 | Scenario-Error Feedback Recalibration | `pages/scenario_recalibration.py` | `backend/app/services/recalibration.py` |
| **17** | **Error-Attributed Edge Re-Weighting (Priority)** | `pages/edge_reweighting.py` | `backend/app/services/edge_reweighting.py` |
| **18** | **Conformal Shock-Loss Bands with Gated Actions (Priority)** | `pages/conformal_shock.py` | `backend/app/services/conformal_shock.py` |
| **19** | **Behavioral Reaction Simulation with Capitulation Threshold (Priority)** | `pages/behavioral_simulation.py` | `backend/app/services/behavioral_sim.py` |
| **20** | **Learned Propagation-Delay Windows (Priority)** | `pages/propagation_delay.py` | `backend/app/services/propagation_delay.py` |
| **21** | **Error-Driven Multi-Layer Graph Arbitration (Priority)** | `pages/graph_arbitration.py` | `backend/app/services/graph_arbitration.py` |
| **22** | **Simulation-in-the-Loop Action Ranking with Friction (Priority)** | `pages/action_ranking.py` | `backend/app/services/action_ranking.py` |
| — | Settings, Auth (Register/Login/Logout), Admin Authorization & DB Diagnostics | `pages/settings_account.py` | `backend/app/services/auth_service.py` |

---

## Local Setup & Running the Streamlit Application

```bash
# 1. Create and activate virtual environment (Python 3.12 recommended; 3.13 also supported; 3.14 NOT supported)
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate

# 2. Install root deployment dependencies
pip install -r requirements.txt

# 3. Initialize database schema (uses PostgreSQL if DATABASE_URL is reachable, or local SQLite dev fallback)
python scripts/init_db.py

# 4. Run the Streamlit application
streamlit run streamlit_app.py
```

Optional preserved FastAPI backend (if external REST/WebSocket access is needed):
```bash
cd backend && uvicorn app.main:app --reload --port 8000
```

---

## Deploying to Streamlit Community Cloud (Step-by-Step)

### 1. Provision an External Managed PostgreSQL Database
Streamlit Community Cloud storage is ephemeral; never rely on SQLite in production.
1. Create a managed PostgreSQL 16 database on **Neon**, **Supabase**, **Render PostgreSQL**, or **AWS RDS**.
2. Copy the connection string and format it for `psycopg` v3:
   `postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require`
3. Run the controlled one-time Alembic migration from your local machine against that cloud database before or right after deployment:
   ```bash
   # Linux/macOS:
   DATABASE_URL="postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require" python scripts/init_db.py
   # Windows PowerShell:
   $env:DATABASE_URL="postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"; python scripts/init_db.py
   ```
   *(Alternatively, deploy first and click **Run Controlled Alembic Upgrade** in **Settings and Account -> Admin Oversight & DB Setup** using your `API_ADMIN_KEY`.)*

### 2. Upload the Project to GitHub
1. Verify `.gitignore` excludes `.env`, `.streamlit/secrets.toml`, `*.db`, `.venv/`, and `frontend/node_modules/`.
2. Verify `backend/app/ml/artifacts/` (`scaler.joblib`, `linear_regression.joblib`, `random_forest.joblib`, `xgboost.joblib`, `lstm_model.keras`, `metadata.json`) is committed to the repository.
3. Push to a GitHub repository:
   ```bash
   git add .
   git commit -m "Migrate LiquidQuant AI to Streamlit Community Cloud"
   git push origin main
   ```

### 3. Deploy on Streamlit Community Cloud
1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with your GitHub account.
2. Click **Create app** -> **Yup, I have an app**.
3. Select your GitHub **Repository** and **Branch** (`main`).
4. Set **Main file path** to: `streamlit_app.py`.
5. Open **Advanced settings**:
   - Select **Python version**: **`3.12`** (recommended; `3.13` is also compatible). **Important:** Streamlit Community Cloud currently defaults to Python `3.14.10` and **ignores** `.python-version` / `runtime.txt`; `tensorflow-cpu==2.21.0`, `numpy==2.2.5`, and `pandas==2.2.3` do not provide Python `3.14` wheels. If your app was already created on `3.14.x`, delete the app on Streamlit Community Cloud and redeploy it with Python `3.12` selected in **Advanced settings**.
   - Paste your production secrets in **Secrets** (see `.streamlit/secrets.toml.example`):
     ```toml
     ENVIRONMENT = "production"
     DEV_SQLITE_FALLBACK = "false"
     DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"
     JWT_SECRET_KEY = "REPLACE_WITH_STRONG_64_CHAR_RANDOM_SECRET"
     API_ADMIN_KEY = "REPLACE_WITH_STRONG_ADMIN_OVERSIGHT_KEY"
     MARKET_DATA_CACHE_SECONDS = 60
     MARKET_DATA_RATE_LIMIT_PER_MIN = 30
     NEWS_RSS_ENABLED = true
     ```
6. Click **Deploy!** Streamlit Community Cloud installs `requirements.txt` and starts `streamlit run streamlit_app.py`.

### 4. Verify Online Deployment (All 22 Features)
1. Open **Settings and Account -> System & Cloud Readiness**: confirm `Database Backend: POSTGRESQL`, `Strict Postgres Mode: ENABLED`, `Tables Detected: 30`, and all 6 ML artifacts `Exists: True`.
2. Register an investor account and sign in.
3. Verify **Dashboard** loads NIFTY 50, SENSEX, market status, regime, sentiment, forecast, and all 22 feature statuses.
4. Visit each sidebar page (`1` through `22`) and test interactive actions (ML Forecast horizons, Risk Assessment + Portfolio Construction, Virtual Paper Trading BUY/SELL + page reload persistence, Priority Engines 17–22, Audit Hash Chain validation).

---

## Known Limitations & External Service Notes

- **WebSocket & APScheduler Adaptation:** Streamlit Community Cloud executes single-process Python scripts and does not host a background FastAPI WebSocket server or APScheduler daemon. Live market refreshes are preserved cleanly using `@st.cache_data(ttl=60)`, DB freshness checks, manual **Sync Market Data**, and optional 60-second `@st.fragment` polling. If external clients require raw `wss://.../ws/market`, host `backend/app/main.py` separately via Docker/Render.
- **Market Data Freshness:** Yahoo Finance (`yfinance`) provides ~15-minute delayed quotes during NSE/BSE trading hours (`09:15–15:30 IST`, Mon–Fri) and validated historical closing bars when closed. It is never a real-time tick feed.
- **Advisory Only:** Virtual paper trading, portfolio optimization, forecasts, conformal shock gates, behavioral stress scores, and action rankings are strictly analytical/educational decision aids and never execute real brokerage trades.

---

## Running Tests

```bash
# Backend unit, ML, DB & 22-feature API integration suite
cd backend && python -m pytest -v

# Streamlit AppTest 23-page & 22-feature integration suite
python -m pytest -v tests/test_streamlit_app.py
```
