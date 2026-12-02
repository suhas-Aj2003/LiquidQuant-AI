from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.requests import (
    ActionRankingRequest,
    BehavioralSimRequest,
    ConformalShockRequest,
    EdgeReweightRequest,
)
from app.services.action_ranking import rank_actions_with_simulation
from app.services.behavioral_sim import simulate_behavioral_reaction
from app.services.conformal_shock import compute_conformal_shock_bands
from app.services.edge_reweighting import run_error_attributed_edge_reweighting
from app.services.graph_arbitration import run_multi_layer_arbitration
from app.services.propagation_delay import estimate_propagation_delays

router = APIRouter(prefix="/priority", tags=["Priority Engines (Features 17-22)"])


@router.post("/edge-reweighting")
def post_edge_reweighting(req: EdgeReweightRequest, db: Session = Depends(get_db)):
    try:
        return run_error_attributed_edge_reweighting(
            db, learning_rate=req.learning_rate, lookback_days=req.lookback_days
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/conformal-shock")
def post_conformal_shock(req: ConformalShockRequest, db: Session = Depends(get_db)):
    try:
        return compute_conformal_shock_bands(
            db, symbol=req.symbol, shock_pct=req.shock_pct, coverage_level=req.coverage_level
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/behavioral-sim")
def post_behavioral_sim(req: BehavioralSimRequest, db: Session = Depends(get_db)):
    try:
        return simulate_behavioral_reaction(
            db,
            risk_category=req.risk_category,
            portfolio_loss_pct=req.portfolio_loss_pct,
            market_volatility_pct=req.market_volatility_pct,
            stress_duration_days=req.stress_duration_days,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/propagation-delay")
def get_propagation_delay(
    source_symbol: str = Query(default="HDFCBANK.NS", min_length=1, max_length=32),
    db: Session = Depends(get_db),
):
    try:
        return estimate_propagation_delays(db, source_symbol=source_symbol)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/graph-arbitration")
def get_graph_arbitration(
    symbol: str = Query(default="RELIANCE.NS", min_length=1, max_length=32),
    db: Session = Depends(get_db),
):
    try:
        return run_multi_layer_arbitration(db, symbol=symbol)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/action-ranking")
def post_action_ranking(req: ActionRankingRequest, db: Session = Depends(get_db)):
    try:
        return rank_actions_with_simulation(
            db,
            symbol=req.symbol,
            position_value=req.position_value,
            portfolio_value=req.portfolio_value,
            risk_category=req.risk_category,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
