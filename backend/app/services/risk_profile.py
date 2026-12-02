from __future__ import annotations

from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.db.models import InvestorRiskProfile
from app.services.audit_log import append_audit_event


def assess_investor_risk(
    db: Session,
    *,
    investment_duration_years: float,
    investment_objective: str,
    risk_tolerance: str,
    investment_amount: float,
    financial_goal: str,
    liquidity_need: str,
    user_id: Optional[int] = None,
    session_key: Optional[str] = None,
) -> Dict[str, Any]:
    if investment_duration_years <= 0 or investment_amount <= 0:
        raise ValueError("Investment duration and amount must be positive values.")

    # Duration score (0-30)
    if investment_duration_years >= 7:
        dur_score = 28.0
    elif investment_duration_years >= 4:
        dur_score = 21.0
    elif investment_duration_years >= 2:
        dur_score = 13.0
    else:
        dur_score = 6.0

    # Risk tolerance score (0-35)
    tol_map = {"low": 8.0, "moderate": 20.0, "high": 32.0}
    tol_score = tol_map.get(risk_tolerance.lower(), 18.0)

    # Objective score (0-20)
    obj_map = {
        "capital_preservation": 4.0,
        "steady_income": 9.0,
        "balanced_growth": 14.0,
        "wealth_creation": 19.0,
    }
    obj_score = obj_map.get(investment_objective.lower(), 13.0)

    # Liquidity penalty/bonus (0-15)
    liq_map = {"high": 4.0, "medium": 10.0, "low": 15.0}
    liq_score = liq_map.get(liquidity_need.lower(), 9.0)

    total_score = round(min(100.0, max(5.0, dur_score + tol_score + obj_score + liq_score)), 1)

    if total_score < 35:
        category = "Conservative"
        risk_label = "Low Risk"
        max_drawdown_comfort = "5%–10%"
    elif total_score < 58:
        category = "Moderate"
        risk_label = "Moderate Risk"
        max_drawdown_comfort = "10%–18%"
    elif total_score < 78:
        category = "Growth"
        risk_label = "Moderate-High Risk"
        max_drawdown_comfort = "18%–28%"
    else:
        category = "Aggressive"
        risk_label = "High Risk"
        max_drawdown_comfort = "25%–35%"

    explanation = (
        f"You were classified as a {category} investor ({risk_label}, score {total_score}/100) because you plan to stay invested "
        f"for {investment_duration_years:g} year(s) with {risk_tolerance.lower()} comfort for market ups and downs and "
        f"{liquidity_need.lower()} short-term cash needs. Typical comfortable temporary dip tolerance is around {max_drawdown_comfort}."
    )

    rec = InvestorRiskProfile(
        user_id=user_id,
        session_key=session_key,
        investment_duration_years=investment_duration_years,
        investment_objective=investment_objective,
        risk_tolerance=risk_tolerance,
        investment_amount=investment_amount,
        financial_goal=financial_goal,
        liquidity_need=liquidity_need,
        risk_score=total_score,
        risk_category=category,
        explanation=explanation,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    append_audit_event(
        db,
        event_type="RISK_PROFILE_ASSESSED",
        actor=f"user:{user_id or 'guest'}",
        summary=f"Risk profile assigned: {category} (score {total_score})",
        payload={"profile_id": rec.id, "risk_category": category, "risk_score": total_score},
    )

    return {
        "profile_id": rec.id,
        "risk_score": total_score,
        "risk_category": category,
        "beginner_risk_label": risk_label,
        "max_drawdown_comfort": max_drawdown_comfort,
        "investment_amount": investment_amount,
        "investment_duration_years": investment_duration_years,
        "financial_goal": financial_goal,
        "explanation": explanation,
        "privacy_note": "No bank account numbers, PAN, Aadhaar, or sensitive credentials are collected.",
    }
