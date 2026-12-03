from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user_optional
from app.db.models import User
from app.db.session import get_db
from app.schemas.requests import (
    PortfolioConstructRequest,
    PortfolioOptimizeRequest,
    RiskProfileRequest,
    VirtualOrderRequest,
    VirtualResetRequest,
)
from app.services.portfolio_builder import construct_personalized_portfolio
from app.services.portfolio_optimizer import optimize_portfolio
from app.services.risk_profile import assess_investor_risk
from app.services.virtual_trading import (
    execute_virtual_order,
    get_virtual_portfolio_summary,
    reset_virtual_portfolio,
)

router = APIRouter(prefix="/portfolio", tags=["Risk Profile, Portfolio & Virtual Trading"])


@router.post("/risk-profile")
def create_risk_profile(
    req: RiskProfileRequest,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    try:
        return assess_investor_risk(
            db,
            investment_duration_years=req.investment_duration_years,
            investment_objective=req.investment_objective,
            risk_tolerance=req.risk_tolerance,
            investment_amount=req.investment_amount,
            financial_goal=req.financial_goal,
            liquidity_need=req.liquidity_need,
            user_id=user.id if user else None,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/construct")
def construct_portfolio(req: PortfolioConstructRequest, db: Session = Depends(get_db)):
    try:
        return construct_personalized_portfolio(
            db,
            capital=req.capital,
            risk_category=req.risk_category,
            financial_goal=req.financial_goal,
            risk_profile_id=req.risk_profile_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/optimize")
def run_optimization(req: PortfolioOptimizeRequest, db: Session = Depends(get_db)):
    try:
        return optimize_portfolio(
            db,
            symbols=req.symbols,
            objective=req.objective,
            max_weight_per_asset=req.max_weight_per_asset,
            min_weight_per_asset=req.min_weight_per_asset,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/virtual")
def get_virtual_portfolio(
    portfolio_id: int | None = None,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    return get_virtual_portfolio_summary(db, portfolio_id=portfolio_id, user_id=user.id if user else None)


@router.post("/virtual/order")
def place_virtual_order(
    req: VirtualOrderRequest,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    try:
        return execute_virtual_order(
            db,
            symbol=req.symbol,
            side=req.side,
            quantity=req.quantity,
            portfolio_id=req.portfolio_id,
            user_id=user.id if user else None,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/virtual/reset")
def reset_virtual(
    req: VirtualResetRequest,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    try:
        return reset_virtual_portfolio(
            db,
            portfolio_id=req.portfolio_id,
            initial_capital=req.initial_capital,
            user_id=user.id if user else None,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
