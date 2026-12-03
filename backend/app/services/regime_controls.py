from __future__ import annotations

from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.services.market_regime import detect_market_regime

REGIME_POLICY_TABLE: Dict[str, Dict[str, Any]] = {
    "Bullish": {
        "max_single_position_pct": 25.0,
        "max_equity_exposure_pct": 90.0,
        "risk_multiplier": 1.0,
        "unsuitable_strategies": ["Panic selling quality holdings", "100% idle cash hoarding during healthy uptrends"],
        "action_adjustments": {"Hold": 1.05, "Increase diversification": 1.0, "Rebalance": 1.0, "Reduce exposure": 0.8, "Avoid additional exposure": 0.75},
        "why": "In a calm uptrend, staying invested with sensible diversification captures growth while controlling single-stock risk.",
    },
    "Low Volatility": {
        "max_single_position_pct": 25.0,
        "max_equity_exposure_pct": 85.0,
        "risk_multiplier": 1.0,
        "unsuitable_strategies": ["High-frequency panic trading", "Over-hedging at high cost"],
        "action_adjustments": {"Hold": 1.05, "Increase diversification": 1.05, "Rebalance": 1.0, "Reduce exposure": 0.85, "Avoid additional exposure": 0.8},
        "why": "Low volatility supports steady long-term compounding and regular rebalancing.",
    },
    "Sideways": {
        "max_single_position_pct": 20.0,
        "max_equity_exposure_pct": 75.0,
        "risk_multiplier": 1.15,
        "unsuitable_strategies": ["Chasing short-term breakouts with heavy concentration", "Concentrated momentum bets"],
        "action_adjustments": {"Rebalance": 1.15, "Increase diversification": 1.1, "Hold": 1.0, "Reduce exposure": 0.95, "Review a risky position": 1.05},
        "why": "In a range-bound market, rebalancing and avoiding concentrated momentum chasing help protect returns.",
    },
    "Bearish": {
        "max_single_position_pct": 15.0,
        "max_equity_exposure_pct": 60.0,
        "risk_multiplier": 1.35,
        "unsuitable_strategies": ["Aggressive leveraged buying", "Concentrating in high-beta cyclical stocks", "Averaging down blindly"],
        "action_adjustments": {"Reduce exposure": 1.25, "Avoid additional exposure": 1.25, "Review a risky position": 1.2, "Increase diversification": 1.1, "Hold": 0.85},
        "why": "During a downtrend, tighter position caps and defensive diversification reduce portfolio drawdowns.",
    },
    "High Volatility": {
        "max_single_position_pct": 12.0,
        "max_equity_exposure_pct": 55.0,
        "risk_multiplier": 1.5,
        "unsuitable_strategies": ["Margin/leveraged trading", "Large lump-sum entries without staggered sizing", "Concentrated single-sector exposure"],
        "action_adjustments": {"Avoid additional exposure": 1.3, "Reduce exposure": 1.25, "Review a risky position": 1.25, "Increase diversification": 1.15, "Hold": 0.8},
        "why": "Wide price swings increase uncertainty; smaller position sizes prevent sudden losses from derailing your plan.",
    },
    "Stress": {
        "max_single_position_pct": 10.0,
        "max_equity_exposure_pct": 40.0,
        "risk_multiplier": 1.8,
        "unsuitable_strategies": ["Leveraged positions", "Adding concentrated exposure to distressed stocks", "Ignoring liquidity buffers"],
        "action_adjustments": {"Reduce exposure": 1.4, "Avoid additional exposure": 1.4, "Review a risky position": 1.35, "Increase diversification": 1.1, "Hold": 0.7},
        "why": "Market stress amplifies correlations and downside tail losses, so capital preservation rules take top priority.",
    },
}


def evaluate_regime_controls(
    db: Session,
    benchmark_symbol: str = "^NSEI",
    regime_info: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    regime_info = regime_info or detect_market_regime(db, benchmark_symbol)
    label = regime_info["regime_label"]
    policy = REGIME_POLICY_TABLE.get(label, REGIME_POLICY_TABLE["Sideways"])

    adjusted_ranking = sorted(
        [{"action": k, "priority_multiplier": v} for k, v in policy["action_adjustments"].items()],
        key=lambda x: x["priority_multiplier"],
        reverse=True,
    )

    return {
        "regime_label": label,
        "beginner_label": regime_info["beginner_label"],
        "confidence_pct": regime_info["confidence_pct"],
        "risk_limits": {
            "max_single_position_pct": policy["max_single_position_pct"],
            "max_equity_exposure_pct": policy["max_equity_exposure_pct"],
            "regime_risk_multiplier": policy["risk_multiplier"],
        },
        "unsuitable_strategies": policy["unsuitable_strategies"],
        "action_priority_multipliers": adjusted_ranking,
        "explanation": policy["why"],
        "automation_safety_notice": "Advisory controls only: the platform never automatically executes real trades.",
    }
