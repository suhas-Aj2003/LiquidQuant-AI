from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.requests import ShockPropagationRequest, StressTestRequest
from app.services.dependency_network import build_dependency_network
from app.services.market_regime import detect_market_regime
from app.services.regime_controls import evaluate_regime_controls
from app.services.shock_propagation import simulate_shock_propagation
from app.services.stress_testing import run_stress_scenario

router = APIRouter(prefix="/risk", tags=["Graph Dependencies, Regimes & Stress Testing"])


@router.get("/dependency-network")
def get_dependency_network(
    window_days: int = Query(default=90, ge=30, le=250),
    threshold: float = Query(default=0.25, ge=0.05, le=0.85),
    db: Session = Depends(get_db),
):
    try:
        return build_dependency_network(db, window_days=window_days, threshold=threshold)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/market-regime")
def get_market_regime(benchmark: str = "^NSEI", db: Session = Depends(get_db)):
    try:
        return detect_market_regime(db, benchmark_symbol=benchmark)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/regime-controls")
def get_regime_controls(benchmark: str = "^NSEI", db: Session = Depends(get_db)):
    try:
        return evaluate_regime_controls(db, benchmark_symbol=benchmark)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/shock-propagation")
def post_shock_propagation(req: ShockPropagationRequest, db: Session = Depends(get_db)):
    try:
        return simulate_shock_propagation(
            db,
            source_symbol=req.source_symbol,
            shock_pct=req.shock_pct,
            max_hops=req.max_hops,
            damping_factor=req.damping_factor,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/stress-test")
def post_stress_test(req: StressTestRequest, db: Session = Depends(get_db)):
    try:
        return run_stress_scenario(
            db,
            scenario_type=req.scenario_type,
            portfolio_value=req.portfolio_value,
            target_symbol=req.target_symbol,
            target_sector=req.target_sector,
            shock_magnitude_pct=req.shock_magnitude_pct,
            holdings_weights=req.holdings_weights,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
