from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.models import StockInstrument
from app.db.session import get_db
from app.services.forecasting import generate_forecast, sync_model_performance_to_db
from app.services.market_data import (
    fetch_and_store_history,
    get_indian_market_status,
    get_quote_snapshot,
    seed_instruments,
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
    instruments = seed_instruments(db)
    query_str = q.strip().lower()
    exch = exchange.strip().upper()
    out = []
    for inst in instruments:
        if exch and inst.exchange != exch:
            continue
        if query_str and (
            query_str not in inst.symbol.lower()
            and query_str not in inst.company_name.lower()
            and query_str not in inst.sector.lower()
        ):
            continue
        out.append({
            "symbol": inst.symbol,
            "display_symbol": inst.display_symbol,
            "exchange": inst.exchange,
            "segment": inst.segment,
            "company_name": inst.company_name,
            "sector": inst.sector,
        })
    return {"instruments": out}


@router.get("/overview")
def market_overview(db: Session = Depends(get_db)):
    seed_instruments(db)
    mkt_status = get_indian_market_status()
    benchmarks = []
    for bm in ("^NSEI", "^BSESN"):
        try:
            benchmarks.append(get_quote_snapshot(db, bm))
        except Exception as exc:
            benchmarks.append({"symbol": bm, "error": str(exc)})

    top_stocks = []
    for sym in ("RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS", "SBIN.NS"):
        try:
            top_stocks.append(get_quote_snapshot(db, sym))
        except Exception as exc:
            top_stocks.append({"symbol": sym, "error": str(exc)})

    return {
        "market_status": mkt_status,
        "benchmarks": benchmarks,
        "top_stocks": top_stocks,
    }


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
        res = fetch_and_store_history(db, symbol, period=period, force_refresh=force_refresh)
        bars = [
            {
                "date": b.bar_timestamp.strftime("%Y-%m-%d"),
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": b.volume,
            }
            for b in res["bars"][-250:]
        ]
        return {
            "symbol": res["instrument"].symbol,
            "display_symbol": res["instrument"].display_symbol,
            "exchange": res["instrument"].exchange,
            "source": res["source"],
            "data_mode": res["data_mode"],
            "anomalies": res["anomalies"],
            "market_status": res["market_status"],
            "bar_count": len(bars),
            "bars": bars,
        }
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
