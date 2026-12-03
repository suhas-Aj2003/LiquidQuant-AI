from __future__ import annotations

from typing import Any, Dict, List
import numpy as np
from sqlalchemy.orm import Session

from app.db.models import ActionRankingResult
from app.services.audit_log import append_audit_event
from app.services.conformal_shock import compute_conformal_shock_bands
from app.services.forecasting import generate_forecast
from app.services.market_data import get_ohlcv_dataframe
from app.services.market_regime import detect_market_regime
from app.services.regime_controls import REGIME_POLICY_TABLE
from app.services.shock_propagation import simulate_shock_propagation

# Realistic Indian equity delivery friction (STT + exchange + SEBI + stamp + slippage base)
BASE_TX_COST_BPS = 12.0  # 0.12% per traded side


def rank_actions_with_simulation(
    db: Session,
    *,
    symbol: str = "RELIANCE.NS",
    position_value: float = 200_000.0,
    portfolio_value: float = 1_000_000.0,
    risk_category: str = "Moderate",
) -> Dict[str, Any]:
    if position_value <= 0 or portfolio_value <= 0:
        raise ValueError("Position value and portfolio value must be positive.")

    df, meta = get_ohlcv_dataframe(db, symbol, period="1y")
    norm_sym = meta["instrument"].symbol
    rets = df["close"].pct_change().dropna()
    ann_vol_pct = float(rets.std() * np.sqrt(252.0) * 100.0)
    avg_daily_turnover = float((df["close"] * df["volume"]).tail(20).mean())

    # Liquidity-aware slippage estimate (bps)
    participation_ratio = position_value / max(avg_daily_turnover, 1_000_000.0)
    slippage_bps = round(min(45.0, 4.0 + participation_ratio * 2500.0 + (ann_vol_pct * 0.25)), 2)

    forecast = generate_forecast(db, norm_sym, horizon_days=5)
    regime = detect_market_regime(db, "^NSEI")
    conformal = compute_conformal_shock_bands(db, symbol=norm_sym, shock_pct=-10.0, coverage_level=0.90)
    try:
        shock = simulate_shock_propagation(db, source_symbol=norm_sym, shock_pct=-10.0)
        shock_impact_pct = abs(shock["portfolio_impact_pct"])
    except Exception:
        shock_impact_pct = 4.5

    reg_label = regime["regime_label"]
    policy = REGIME_POLICY_TABLE.get(reg_label, REGIME_POLICY_TABLE["Sideways"])
    pos_weight_pct = (position_value / portfolio_value) * 100.0
    exp_ret_5d = forecast["ensemble_return_pct"]
    conf_width = conformal["interval_width_pct"]

    risk_tolerance_scale = {"Conservative": 1.4, "Moderate": 1.0, "Growth": 0.8, "Aggressive": 0.65}.get(
        risk_category.capitalize(), 1.0
    )

    candidate_specs = [
        {"action": "Hold", "trade_fraction": 0.0, "risk_reduction": 0.0, "div_gain": 0.0, "desc": "Keep your current position unchanged without paying trading fees."},
        {"action": "Reduce exposure", "trade_fraction": 0.35, "risk_reduction": 0.35, "div_gain": 0.15, "desc": "Trim 35% of this stock into cash/low-risk buffer to cut downside risk."},
        {"action": "Increase diversification", "trade_fraction": 0.30, "risk_reduction": 0.25, "div_gain": 0.40, "desc": "Shift 30% into uncorrelated defensive sectors to spread risk."},
        {"action": "Rebalance", "trade_fraction": max(0.05, abs(pos_weight_pct - policy["max_single_position_pct"]) / 100.0), "risk_reduction": 0.20, "div_gain": 0.25, "desc": f"Bring position weight closer to the {policy['max_single_position_pct']:.0f}% regime limit."},
        {"action": "Avoid additional exposure", "trade_fraction": 0.0, "risk_reduction": 0.10, "div_gain": 0.05, "desc": "Pause new purchases in this stock until uncertainty narrows."},
        {"action": "Review a risky position", "trade_fraction": 0.15, "risk_reduction": 0.18, "div_gain": 0.12, "desc": "Perform a careful check and modest 15% trim if concentration is high."},
    ]

    ranked: List[Dict[str, Any]] = []
    for spec in candidate_specs:
        traded_val = position_value * spec["trade_fraction"]
        tx_cost_rs = round(traded_val * (BASE_TX_COST_BPS / 10_000.0), 2)
        slippage_rs = round(traded_val * (slippage_bps / 10_000.0), 2)
        total_friction_rs = round(tx_cost_rs + slippage_rs, 2)
        friction_pct = round((total_friction_rs / position_value) * 100.0, 3)

        # Simulate expected impact & risk reduction
        post_shock_risk_pct = round(shock_impact_pct * (1.0 - spec["risk_reduction"]) * (1.0 + conf_width / 40.0), 2)
        expected_return_impact_pct = round(exp_ret_5d * (1.0 - spec["trade_fraction"] * 0.6) - friction_pct, 2)

        # Documented scoring function
        regime_mult = policy["action_adjustments"].get(spec["action"], 1.0)
        risk_relief_bonus = spec["risk_reduction"] * 28.0 * risk_tolerance_scale * policy["risk_multiplier"]
        div_bonus = spec["div_gain"] * 22.0
        return_score = expected_return_impact_pct * 3.5
        uncertainty_penalty = (conf_width * 0.8 if spec["trade_fraction"] == 0 and spec["action"] == "Hold" else conf_width * 0.35)
        friction_penalty = friction_pct * 12.0
        gate_penalty = 14.0 if (conformal["gate_status"] in ("Action blocked", "Action restricted") and spec["action"] == "Hold") else 0.0

        utility_score = round(
            (50.0 + risk_relief_bonus + div_bonus + return_score - uncertainty_penalty - friction_penalty - gate_penalty)
            * regime_mult,
            2,
        )

        why = (
            f"{spec['desc']} Simulated friction is ₹{total_friction_rs:,.0f} ({friction_pct:.2f}%), "
            f"reducing shock exposure to {post_shock_risk_pct:.2f}% under '{reg_label}' regime and '{conformal['gate_status']}' uncertainty gate."
        )

        ranked.append({
            "action": spec["action"],
            "score": utility_score,
            "estimated_portfolio_impact_pct": expected_return_impact_pct,
            "estimated_risk_pct": post_shock_risk_pct,
            "friction_costs": {
                "transaction_cost_inr": tx_cost_rs,
                "slippage_inr": slippage_rs,
                "total_friction_inr": total_friction_rs,
                "friction_pct": friction_pct,
            },
            "rationale": why,
        })

    ranked.sort(key=lambda x: x["score"], reverse=True)
    for idx, item in enumerate(ranked, start=1):
        item["rank"] = idx

    assumptions = {
        "base_transaction_cost_bps": BASE_TX_COST_BPS,
        "estimated_slippage_bps": slippage_bps,
        "position_weight_pct": round(pos_weight_pct, 2),
        "stock_annual_volatility_pct": round(ann_vol_pct, 2),
        "market_regime": reg_label,
        "conformal_gate": conformal["gate_status"],
        "risk_profile": risk_category,
        "auto_trade_execution": False,
    }

    top = ranked[0]
    top_friction_rs = top["friction_costs"]["total_friction_inr"] if top else 0
    explanation = (
        f"After simulating 6 portfolio actions with ₹{top_friction_rs} realistic brokerage/slippage friction, "
        f"'{top['action']}' ranked #1 (score {top['score']}) for a {risk_category} investor in a '{reg_label}' market. "
        "This is a transparent decision aid—no real trades are executed automatically."
    )

    rec = ActionRankingResult(
        target_symbol=norm_sym,
        risk_category=risk_category,
        regime_label=reg_label,
        recommended_action=top["action"],
        rankings_json=ranked,
        assumptions_json=assumptions,
        explanation=explanation,
    )
    db.add(rec)
    db.commit()

    append_audit_event(
        db,
        event_type="ACTION_RANKING_SIMULATED",
        actor="action_ranking_engine",
        summary=f"Recommended '{top['action']}' for {norm_sym} (score {top['score']})",
        payload={"symbol": norm_sym, "recommended_action": top["action"], "regime": reg_label},
    )

    return {
        "symbol": norm_sym,
        "recommended_action": top["action"],
        "rankings": ranked,
        "simulation_assumptions": assumptions,
        "explanation": explanation,
        "safety_notice": "Advisory simulation only. You remain in full control; no trades are executed automatically.",
    }
