from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.forecasting import generate_forecast, sync_model_performance_to_db
from app.services.market_data import (
    get_market_overview,
    get_quote_snapshot,
    get_stock_history_payload,
    list_instruments_filtered,
)
from app.services.news_sentiment import analyze_stock_news
from app.services.technical_indicators import analyze_technical_indicators

router = APIRouter(prefix="/market", tags=["Market, Forecasting, News & Technicals"])


@router.get("/instruments")
def list_instruments(
    q: str = Query(default="", max_length=40),
    exchange: str = Query(default="", max_length=10),
    db: Session = Depends(get_db),
):
    return {"instruments": list_instruments_filtered(db, q=q, exchange=exchange)}


@router.get("/overview")
def market_overview(db: Session = Depends(get_db)):
    return get_market_overview(db)


@router.get("/quote/{symbol}")
def stock_quote(symbol: str, db: Session = Depends(get_db)):
    try:
        return get_quote_snapshot(db, symbol)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/history/{symbol}")
def stock_history(
    symbol: str,
    period: str = Query(default="1y", pattern="^(1mo|3mo|6mo|1y|2y|5y)$"),
    force_refresh: bool = False,
    db: Session = Depends(get_db),
):
    try:
        return get_stock_history_payload(db, symbol, period=period, force_refresh=force_refresh)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/indicators/{symbol}")
def stock_indicators(symbol: str, db: Session = Depends(get_db)):
    try:
        return analyze_technical_indicators(db, symbol)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/forecast/{symbol}")
def stock_forecast(
    symbol: str,
    horizon_days: int = Query(default=5),
    db: Session = Depends(get_db),
):
    try:
        return generate_forecast(db, symbol, horizon_days=horizon_days)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/models/performance")
def model_performance(db: Session = Depends(get_db)):
    rows = sync_model_performance_to_db(db)
    return {
        "models": [
            {
                "model_name": r.model_name,
                "model_version": r.model_version,
                "mae": r.mae,
                "rmse": r.rmse,
                "mape": r.mape,
                "directional_accuracy": r.directional_accuracy,
                "sample_count": r.sample_count,
            }
            for r in rows
        ]
    }


@router.get("/news/{symbol}")
def stock_news(symbol: str, limit: int = Query(default=12, ge=1, le=30), db: Session = Depends(get_db)):
    try:
        return analyze_stock_news(db, symbol, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
