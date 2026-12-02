from __future__ import annotations

from typing import Any, Dict, List
import numpy as np
from sqlalchemy.orm import Session

from app.db.models import GraphArbitrationResult, PredictionErrorRecord
from app.services.dependency_network import build_dependency_network
from app.services.market_data import get_ohlcv_dataframe
from app.services.market_regime import detect_market_regime
from app.services.recalibration import record_and_analyze_errors
from app.services.shock_propagation import simulate_shock_propagation


def _bucket(score: float) -> str:
    if score < 35:
        return "Low Risk"
    if score < 65:
        return "Moderate Risk"
    return "Elevated Risk"


def run_multi_layer_arbitration(db: Session, *, symbol: str = "RELIANCE.NS") -> Dict[str, Any]:
    norm_sym = symbol.strip().upper()
    if "." not in norm_sym and not norm_sym.startswith("^"):
        norm_sym = f"{norm_sym}.NS"

    # Layer 1: Asset dependency graph
    net = build_dependency_network(db, window_days=90, threshold=0.25)
    node_info = next((n for n in net["nodes"] if n["id"] == norm_sym), None)
    centrality = node_info["centrality"] if node_info else 0.35
    dep_score = round(min(100.0, max(10.0, centrality * 110.0)), 1)

    # Layer 2: Market regime graph
    regime = detect_market_regime(db, "^NSEI")
    regime_scores = {
        "Low Volatility": 20.0,
        "Bullish": 28.0,
        "Sideways": 48.0,
        "Bearish": 72.0,
        "High Volatility": 80.0,
        "Stress": 92.0,
    }
    reg_score = regime_scores.get(regime["regime_label"], 50.0)
    reg_rel = round(regime["confidence_pct"] / 100.0, 2)

    # Layer 3: Shock-propagation graph
    try:
        shock = simulate_shock_propagation(db, source_symbol=norm_sym, shock_pct=-10.0)
        shock_score = round(min(100.0, abs(shock["portfolio_impact_pct"]) * 11.0), 1)
        shock_rel = 0.80
    except Exception:
        shock_score = 45.0
        shock_rel = 0.45

    # Layer 4: Risk-exposure graph (volatility & historical 5% tail VaR)
    df, _ = get_ohlcv_dataframe(db, norm_sym, period="1y")
    rets = df["close"].pct_change().dropna()
    ann_vol = float(rets.std() * np.sqrt(252.0) * 100.0)
    var_95 = float(abs(np.quantile(rets, 0.05)) * 100.0)
    risk_score = round(min(100.0, max(10.0, ann_vol * 1.6 + var_95 * 8.0)), 1)
    risk_rel = 0.88 if len(rets) >= 120 else 0.65

    # Layer 5: Prediction-error graph
    err_analysis = record_and_analyze_errors(db, norm_sym)
    mean_err = float(np.mean([v["mean_abs_error_pct"] for v in err_analysis["model_error_summary"].values()]))
    err_score = round(min(100.0, max(10.0, mean_err * 16.0)), 1)
    err_rel = round(max(0.35, 1.0 - min(0.6, mean_err / 10.0)), 2)

    dep_rel = 0.82 if node_info else 0.50

    layers = [
        {"layer": "Asset Dependency Graph", "risk_score": dep_score, "signal": _bucket(dep_score), "reliability": dep_rel, "detail": f"Network centrality {centrality:.2f}"},
        {"layer": "Market-Regime Graph", "risk_score": reg_score, "signal": _bucket(reg_score), "reliability": reg_rel, "detail": f"Regime: {regime['regime_label']} ({regime['confidence_pct']}% conf)"},
        {"layer": "Shock-Propagation Graph", "risk_score": shock_score, "signal": _bucket(shock_score), "reliability": shock_rel, "detail": "Estimated network spillover impact"},
        {"layer": "Risk-Exposure Graph", "risk_score": risk_score, "signal": _bucket(risk_score), "reliability": risk_rel, "detail": f"Annual vol {ann_vol:.1f}%, daily 95% VaR {var_95:.2f}%"},
        {"layer": "Prediction-Error Graph", "risk_score": err_score, "signal": _bucket(err_score), "reliability": err_rel, "detail": f"Recent mean 5d forecast error {mean_err:.2f}%"},
    ]

    # Detect explicit conflicts between layer categories
    signals_present = {l["signal"] for l in layers}
    conflicts: List[Dict[str, Any]] = []
    for i in range(len(layers)):
        for j in range(i + 1, len(layers)):
            diff = abs(layers[i]["risk_score"] - layers[j]["risk_score"])
            if diff >= 25.0 and layers[i]["signal"] != layers[j]["signal"]:
                conflicts.append({
                    "layer_a": layers[i]["layer"],
                    "signal_a": f"{layers[i]['signal']} ({layers[i]['risk_score']})",
                    "layer_b": layers[j]["layer"],
                    "signal_b": f"{layers[j]['signal']} ({layers[j]['risk_score']})",
                    "disagreement_gap": round(diff, 1),
                })

    # Reliability-weighted arbitration + conservative uncertainty bump if major conflict exists
    rel_sum = sum(l["reliability"] for l in layers) or 1.0
    weighted_risk = sum(l["risk_score"] * l["reliability"] for l in layers) / rel_sum
    if conflicts:
        weighted_risk = min(100.0, weighted_risk + 4.0)
    arbitrated_score = round(weighted_risk, 1)

    if arbitrated_score >= 65:
        selected_decision = "Defensive Posture — Restrict New Exposure"
    elif arbitrated_score >= 42:
        selected_decision = "Balanced Posture — Diversify & Monitor"
    else:
        selected_decision = "Constructive Posture — Normal Sizing Allowed"

    explanation = (
        f"Arbitrated 5 graph layers for {norm_sym.replace('.NS', '')} using reliability weights derived from "
        f"prediction-error and statistical confidence. Detected {len(conflicts)} cross-layer conflict(s) "
        f"({', '.join(sorted(signals_present))}). Final arbitrated risk score is {arbitrated_score}/100 -> '{selected_decision}'."
    )

    rec = GraphArbitrationResult(
        target_symbol=norm_sym,
        active_layers_json=[l["layer"] for l in layers],
        layer_signals_json=layers,
        layer_reliabilities_json={l["layer"]: l["reliability"] for l in layers},
        conflicting_signals_json=conflicts,
        selected_decision=selected_decision,
        arbitrated_risk_score=arbitrated_score,
        explanation=explanation,
    )
    db.add(rec)
    db.commit()

    return {
        "symbol": norm_sym,
        "active_layers": layers,
        "conflicting_signals": conflicts,
        "has_conflicts": len(conflicts) > 0,
        "selected_decision": selected_decision,
        "arbitrated_risk_score": arbitrated_score,
        "explanation": explanation,
    }
