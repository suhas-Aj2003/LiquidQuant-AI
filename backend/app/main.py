from __future__ import annotations

import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.api import (
    routes_auth,
    routes_governance,
    routes_graph_risk,
    routes_market,
    routes_portfolio,
    routes_priority,
)
from app.api.ws import ws_router
from app.core.config import get_settings
from app.core.logging_config import logger
from app.db.base import Base
from app.db.session import ACTIVE_DB_BACKEND, DB_INIT_ERROR, SessionLocal, engine
from app.services.forecasting import ARTIFACTS_DIR, sync_model_performance_to_db
from app.services.market_data import get_quote_snapshot, seed_instruments

settings = get_settings()
limiter = Limiter(key_func=get_remote_address, default_limits=[settings.RATE_LIMIT_DEFAULT])
APP_START_TIME = time.time()
scheduler = BackgroundScheduler()


def _scheduled_market_refresh():
    db = SessionLocal()
    try:
        for sym in ("^NSEI", "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS"):
            try:
                get_quote_snapshot(db, sym)
            except Exception as exc:
                logger.warning("Scheduled refresh skipped %s: %s", sym, exc)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if engine is None:
        raise RuntimeError(DB_INIT_ERROR or "Database engine is unavailable.")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_instruments(db)
        try:
            sync_model_performance_to_db(db)
        except Exception as exc:
            logger.warning("Model performance sync deferred: %s", exc)
    finally:
        db.close()

    if not scheduler.running:
        scheduler.add_job(_scheduled_market_refresh, "interval", minutes=15, id="market_refresh", replace_existing=True)
        scheduler.start()
    logger.info("LiquidQuant AI API started (DB=%s, env=%s)", ACTIVE_DB_BACKEND, settings.ENVIRONMENT)
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def safe_global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled error on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal processing error occurred. Please try again or inspect server logs."},
    )


@app.get("/health")
@app.get(f"{settings.API_PREFIX}/health")
def health_check():
    models_ready = all(
        (ARTIFACTS_DIR / fname).exists()
        for fname in ("scaler.joblib", "linear_regression.joblib", "random_forest.joblib", "xgboost.joblib", "lstm_model.keras")
    )
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "uptime_seconds": round(time.time() - APP_START_TIME, 1),
        "environment": settings.ENVIRONMENT,
        "database_backend": ACTIVE_DB_BACKEND,
        "ml_models_ready": models_ready,
        "scheduler_running": scheduler.running,
    }


app.include_router(routes_auth.router, prefix=settings.API_PREFIX)
app.include_router(routes_market.router, prefix=settings.API_PREFIX)
app.include_router(routes_portfolio.router, prefix=settings.API_PREFIX)
app.include_router(routes_graph_risk.router, prefix=settings.API_PREFIX)
app.include_router(routes_governance.router, prefix=settings.API_PREFIX)
app.include_router(routes_priority.router, prefix=settings.API_PREFIX)
app.include_router(ws_router)
