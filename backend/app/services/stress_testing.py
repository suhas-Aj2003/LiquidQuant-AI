from __future__ import annotations

from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.db.models import StressScenario
from app.services.dependency_network import build_dependency_network
from app.services.shock_propagation import simulate_shock_propagation


def run_stress_scenario(
    db: Session,
    *,
    scenario_type: str,
    portfolio_value: float = 1_000_000.0,
    target_symbol: str = "HDFCBANK.NS",
    target_sector: str = "Banking",
    shock_magnitude_pct: float = -10.0,
    holdings_weights: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    if portfolio_value <= 0:
        raise ValueError("Portfolio value must be positive.")

    net = build_dependency_network(db, window_days=90, threshold=0.2)
    nodes = net["nodes"]
    weights = holdings_weights or {n["id"]: 1.0 / len(nodes) for n in nodes}
    w_sum = sum(weights.values()) or 1.0
    weights = {k: v / w_sum for k, v in weights.items()}

    asset_impacts: Dict[str, float] = {}
    if scenario_type == "single_stock_drop":
        sim = simulate_shock_propagation(db, source_symbol=target_symbol, shock_pct=shock_magnitude_pct)
        impact_map = {a["symbol"]: a["estimated_impact_pct"] / 100.0 for a in sim["affected_assets"]}
        for n in nodes:
            asset_impacts[n["id"]] = impact_map.get(n["id"], 0.0)
        name = f"{target_symbol.replace('.NS', '')} {shock_magnitude_pct:+.1f}% Shock"
        assumption = f"Direct {shock_magnitude_pct:+.1f}% drop in {target_symbol} plus correlated spillover via dependency network."

    elif scenario_type == "sector_decline":
        for n in nodes:
            if n["sector"].lower() == target_sector.lower():
                asset_impacts[n["id"]] = shock_magnitude_pct / 100.0
            else:
                asset_impacts[n["id"]] = (shock_magnitude_pct * 0.25) / 100.0
        name = f"{target_sector} Sector {shock_magnitude_pct:+.1f}% Decline"
        assumption = f"All stocks in {target_sector} fall {shock_magnitude_pct:+.1f}%, with 25% indirect spillover to other sectors."

    elif scenario_type == "volatility_spike":
        for n in nodes:
            beta_proxy = min(1.8, max(0.6, n["volatility_pct"] / 22.0))
            asset_impacts[n["id"]] = -(abs(shock_magnitude_pct) * 0.65 * beta_proxy) / 100.0
        name = "Market Volatility Spike (2x VIX Stress)"
        assumption = "Higher-volatility stocks decline proportionally more when market-wide uncertainty spikes."

    elif scenario_type == "correlated_selloff":
        for n in nodes:
            asset_impacts[n["id"]] = (shock_magnitude_pct * (0.6 + 0.8 * n["centrality"])) / 100.0
        name = "Correlated Institutional Selloff"
        assumption = "Central, heavily-connected stocks experience stronger synchronized selling pressure."

    else:  # market_wide_stress
        for n in nodes:
            vol_mult = min(1.5, max(0.7, n["volatility_pct"] / 22.0))
            asset_impacts[n["id"]] = (shock_magnitude_pct * vol_mult) / 100.0
        name = f"Market-Wide Stress Event ({shock_magnitude_pct:+.1f}%)"
        assumption = "Broad index selloff scaled by each stock's historical volatility."

    asset_breakdown = []
    total_loss = 0.0
    for n in nodes:
        sym = n["id"]
        w = weights.get(sym, 0.0)
        pos_before = portfolio_value * w
        ret_imp = asset_impacts.get(sym, 0.0)
        pnl = pos_before * ret_imp
        total_loss += pnl
        asset_breakdown.append({
            "symbol": sym,
            "label": n["label"],
            "sector": n["sector"],
            "weight_pct": round(w * 100.0, 2),
            "impact_pct": round(ret_imp * 100.0, 2),
            "loss_amount": round(pnl, 2),
        })

    portfolio_after = round(portfolio_value + total_loss, 2)
    est_loss_amt = round(total_loss, 2)
    est_loss_pct = round((total_loss / portfolio_value) * 100.0, 2)

    most_affected = sorted(asset_breakdown, key=lambda x: x["loss_amount"])[:5]

    rec = StressScenario(
        scenario_name=name,
        scenario_type=scenario_type,
        portfolio_before=round(portfolio_value, 2),
        portfolio_after=portfolio_after,
        estimated_loss=est_loss_amt,
        estimated_loss_pct=est_loss_pct,
        details_json={"most_affected": most_affected, "assumption": assumption},
    )
    db.add(rec)
    db.commit()

    return {
        "scenario_name": name,
        "scenario_type": scenario_type,
        "portfolio_before": round(portfolio_value, 2),
        "portfolio_after": portfolio_after,
        "estimated_loss": est_loss_amt,
        "estimated_loss_pct": est_loss_pct,
        "most_affected_assets": most_affected,
        "all_assets": asset_breakdown,
        "assumptions": assumption,
        "beginner_explanation": (
            f"If '{name}' occurred today, an estimated portfolio of ₹{portfolio_value:,.0f} could change by "
            f"₹{est_loss_amt:,.0f} ({est_loss_pct:+.2f}%), ending near ₹{portfolio_after:,.0f}. "
            "Stress tests help you prepare for bad market days before they happen."
        ),
    }
