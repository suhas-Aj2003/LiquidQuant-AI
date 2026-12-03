# Deployment, PostgreSQL Setup & Troubleshooting Guide

## 1. Managed PostgreSQL 16 Setup & Migrations
1. Provision a managed PostgreSQL 16 database (Neon, Supabase, Render PostgreSQL, or AWS RDS).
2. Set `DATABASE_URL="postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require"`, `ENVIRONMENT="production"`, and `DEV_SQLITE_FALLBACK="false"` in Streamlit Cloud **Secrets** (or `.env`).
3. Run schema migrations once (never on every Streamlit rerun):
   ```bash
   python scripts/init_db.py
   ```
   Or directly via Alembic inside `backend/`:
   ```bash
   cd backend
   alembic upgrade head
   ```
4. **Backup Guidance:** Enable automated daily snapshots on your managed PostgreSQL provider, or schedule `pg_dump -Fc "$DATABASE_URL" > liquidquant_$(date +%F).dump`.

## 2. Primary Cloud Deployment: Streamlit Community Cloud
1. Push repository to GitHub (`.gitignore` excludes `.streamlit/secrets.toml`, `.env`, and `*.db`).
2. On [share.streamlit.io](https://share.streamlit.io), select your repository, branch `main`, and main file path `streamlit_app.py`.
3. Under **Advanced settings**, explicitly select **Python `3.12`** (recommended; `3.13` also works) and configure **Secrets** matching `.streamlit/secrets.toml.example`.
   > **Why Python `3.12` must be selected in Advanced settings:** Streamlit Community Cloud currently defaults to Python `3.14.10` and ignores repo files like `.python-version` (kept only for local `uv`/`pyenv` alignment) and `runtime.txt`. Because `tensorflow-cpu==2.21.0`, `numpy==2.2.5`, and `pandas==2.2.3` only ship wheels up to Python `3.13`, deploying on `3.14.10` fails during dependency installation. If an existing app was provisioned on `3.14.x`, delete it from the Streamlit Cloud dashboard and redeploy it with Python `3.12` chosen in **Advanced settings**.
4. Root `requirements.txt` installs `streamlit`, `plotly`, `SQLAlchemy`, `alembic`, `psycopg[binary]`, `scikit-learn==1.6.1`, `xgboost`, `tensorflow-cpu==2.21.0` (on Linux), `keras==3.14.1`, `networkx`, `scipy`, `statsmodels`, and `yfinance`. No `packages.txt` OS apt packages are required.

## 3. Optional Separate FastAPI + WebSocket Hosting
If external services need raw REST endpoints or `wss://.../ws/market` WebSocket streams, `backend/` remains deployable independently via `render.yaml`, `docker-compose.yml`, or `backend/Dockerfile`.

## 4. Security Checklist
- Set strong random `JWT_SECRET_KEY` (32+ chars) and `API_ADMIN_KEY`.
- Keep `DEV_SQLITE_FALLBACK="false"` and `ENVIRONMENT="production"` in Streamlit Secrets so production never silently falls back to ephemeral local SQLite.
- Never commit `.env` or `.streamlit/secrets.toml` to Git.
- Database connection errors are sanitized automatically (`sanitize_db_error`) so credentials are never displayed in the UI.

## 5. Troubleshooting
- **PostgreSQL Connection Failed in Production:** Verify `DATABASE_URL` format (`postgresql+psycopg://...`), SSL parameter (`?sslmode=require` for Neon/Supabase), and provider firewall rules. Check **Settings and Account -> System & Cloud Readiness**.
- **PostgreSQL Connected But Tables Missing:** Run `python scripts/init_db.py` once, or open **Settings and Account -> Admin Oversight & DB Setup**, authorize with `API_ADMIN_KEY`, and click **Run Controlled Alembic Upgrade**.
- **Market Closed / No Live Ticks:** NSE/BSE trade `09:15–15:30 IST` Mon–Fri. Outside market hours, views display `historical` mode with the latest verified closing bar.
- **Model Artifacts Missing:** Ensure `backend/app/ml/artifacts/` (`scaler.joblib`, `linear_regression.joblib`, `random_forest.joblib`, `xgboost.joblib`, `lstm_model.keras`, `metadata.json`) is committed to Git.
