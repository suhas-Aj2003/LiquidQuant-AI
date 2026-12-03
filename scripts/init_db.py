"""
Controlled database initialization & migration script for LiquidQuant AI.

Run this once when provisioning a new PostgreSQL database (or resetting local dev DB),
NOT on every Streamlit rerun:

    python scripts/init_db.py
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.db.session import ACTIVE_DB_BACKEND, DB_INIT_ERROR, SessionLocal, engine, get_db_diagnostics  # noqa: E402
from app.services.forecasting import sync_model_performance_to_db  # noqa: E402
from app.services.market_data import seed_instruments  # noqa: E402


def main() -> int:
    settings = get_settings()
    diag = get_db_diagnostics()
    print(f"Database backend: {diag['backend']} | Environment: {settings.ENVIRONMENT}")

    if engine is None or not diag["connected"]:
        print(f"ERROR: Database unavailable: {DB_INIT_ERROR or diag['error']}", file=sys.stderr)
        return 1

    print("Running Alembic migrations (`alembic upgrade head`)...")
    env = os.environ.copy()
    env["DATABASE_URL"] = settings.normalized_database_url
    res = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(BACKEND_DIR),
        env=env,
        check=False,
    )
    if res.returncode != 0:
        print("ERROR: Alembic migration failed.", file=sys.stderr)
        return res.returncode

    db = SessionLocal()
    try:
        instruments = seed_instruments(db)
        perf_rows = sync_model_performance_to_db(db)
        print(f"Seeded {len(instruments)} instruments and synced {len(perf_rows)} ML model performance rows.")
    finally:
        db.close()

    print("Database initialization completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
