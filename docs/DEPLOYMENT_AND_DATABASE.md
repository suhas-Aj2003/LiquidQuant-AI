# Deployment, PostgreSQL Setup & Troubleshooting Guide

## 1. Cloud PostgreSQL Setup & Migrations
1. Provision a managed PostgreSQL 16 database (Render PostgreSQL, Supabase, Neon, or RDS).
2. Set `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME` and `DEV_SQLITE_FALLBACK=false` in production.
3. Run schema migrations:
   ```bash
   cd backend
   alembic upgrade head
   ```
4. **Backup Guidance:** Enable automated daily snapshots on your managed PostgreSQL provider, or schedule `pg_dump -Fc $DATABASE_URL > liquidquant_$(date +%F).dump`.

## 2. Cloud Deployment (Render + Vercel / Docker)
- **Option A (Render Blueprint):** Push this repo to GitHub and connect `render.yaml` on Render.com to provision PostgreSQL, the Dockerized FastAPI backend (`/health` health check), and the static Vite frontend with production `VITE_API_BASE_URL` and `VITE_WS_BASE_URL`.
- **Option B (Vercel + Render/Railway):** Deploy `frontend/` to Vercel (`vercel.json` SPA rewrites included) with `VITE_API_BASE_URL=https://<your-backend>/api/v1` and `VITE_WS_BASE_URL=wss://<your-backend>/ws`, and deploy `backend/Dockerfile` to Render or Railway.
- **Option C (Self-hosted VPS / Docker Compose):** Run `docker compose up --build -d` behind Caddy/Nginx with TLS (`https://` / `wss://`).

## 3. Security Checklist
- Set strong random `JWT_SECRET_KEY` (32+ chars) and `API_ADMIN_KEY`.
- Set `CORS_ORIGINS` strictly to your deployed frontend origin(s).
- Never commit `.env` files or API keys to Git.

## 4. Troubleshooting
- **Market Closed / No Live Ticks:** NSE/BSE trade 09:15–15:30 IST Mon–Fri. Outside market hours, endpoints return `data_mode="historical"` with the latest verified closing timestamp.
- **Model Artifacts Missing:** Run `python -m app.ml.train_models` inside `backend/` to regenerate `scaler.joblib`, `linear_regression.joblib`, `random_forest.joblib`, `xgboost.joblib`, and `lstm_model.keras`.
- **PostgreSQL Connection Refused Locally:** Ensure PostgreSQL is running on port 5432, or keep `DEV_SQLITE_FALLBACK=true` in local `.env` for local SQLite development.
