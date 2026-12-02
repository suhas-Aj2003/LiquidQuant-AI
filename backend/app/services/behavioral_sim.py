from __future__ import annotations

import math
from typing import Any, Dict
from sqlalchemy.orm import Session

from app.db.models import BehavioralSimulation

LOSS_AVERSION_BY_PROFILE = {
    "Conservative": 2.6,
    "Moderate": 2.1,
    "Growth": 1.75,
    "Aggressive": 1.45,
}

CAPITULATION_THRESHOLD_BY_PROFILE = {
    "Conservative": 58.0,
    "Moderate": 68.0,
    "Growth": 77.0,
    "Aggressive": 85.0,
}


def simulate_behavioral_reaction(
    db: Session,
    *,
    risk_category: str = "Moderate",
    portfolio_loss_pct: float = 12.0,
    market_volatility_pct: float = 22.0,
    stress_duration_days: int = 14,
) -> Dict[str, Any]:
    if portfolio_loss_pct < 0 or market_volatility_pct < 0 or stress_duration_days < 0:
        raise ValueError("Loss magnitude, volatility, and stress duration must be non-negative.")

    cat = risk_category.capitalize()
    if cat not in LOSS_AVERSION_BY_PROFILE:
        cat = "Moderate"

    loss_aversion = LOSS_AVERSION_BY_PROFILE[cat]
    threshold = CAPITULATION_THRESHOLD_BY_PROFILE[cat]

    # Prospect-theory inspired nonlinear pain + volatility anxiety + duration fatigue
    loss_pain = (portfolio_loss_pct ** 0.88) * loss_aversion * 1.35
    vol_stress = max(0.0, market_volatility_pct - 12.0) * 0.85
    duration_fatigue = math.log1p(stress_duration_days) * 4.5

    stress_score = round(min(100.0, max(0.0, loss_pain + vol_stress + duration_fatigue)), 1)
    distance = round(threshold - stress_score, 1)

    if distance <= 0:
        response = "Simulated Capitulation Triggered (High likelihood of panic exit)"
        risk_flag = "Critical Behavioral Risk"
    elif distance <= 12:
        response = "High Risk of Strategy Abandonment / Reactive Selling"
        risk_flag = "High Behavioral Risk"
    elif distance <= 28:
        response = "Elevated Anxiety — Likely Hesitation or Halting Contributions"
        risk_flag = "Moderate Behavioral Risk"
    else:
        response = "Calm / Likely to Stay Invested in Plan"
        risk_flag = "Low Behavioral Risk"

    explanation = (
        f"For a simulated {cat} investor facing a {portfolio_loss_pct:.1f}% drop over {stress_duration_days} days "
        f"with {market_volatility_pct:.1f}% market volatility, estimated emotional stress is {stress_score}/100 against a "
        f"simulated capitulation threshold of {threshold}/100 ({abs(distance):.1f} points {'past' if distance < 0 else 'below'} threshold)."
    )

    rec = BehavioralSimulation(
        risk_category=cat,
        portfolio_loss_pct=portfolio_loss_pct,
        market_volatility_pct=market_volatility_pct,
        stress_duration_days=stress_duration_days,
        simulated_stress_score=stress_score,
        capitulation_threshold=threshold,
        distance_to_threshold=distance,
        potential_response=response,
        explanation=explanation,
        is_simulated_estimate=True,
    )
    db.add(rec)
    db.commit()

    return {
        "is_simulated_estimate": True,
        "simulation_disclaimer": "Simulated Behavioral Estimate Only — Models hypothetical investor stress using prospect-theory assumptions; not an observation of real users or guaranteed human behavior.",
        "risk_category": cat,
        "simulated_stress_score": stress_score,
        "capitulation_threshold": threshold,
        "distance_to_threshold": distance,
        "behavioral_risk_level": risk_flag,
        "potential_behavioral_response": response,
        "components": {
            "loss_pain_component": round(loss_pain, 1),
            "volatility_anxiety_component": round(vol_stress, 1),
            "duration_fatigue_component": round(duration_fatigue, 1),
            "loss_aversion_multiplier": loss_aversion,
        },
        "explanation": explanation,
    }
