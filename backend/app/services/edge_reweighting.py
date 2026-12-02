from __future__ import annotations

from typing import Any, Dict, List
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.db.models import DependencyGraph, EdgeWeightHistory
from app.services.audit_log import append_audit_event
from app.services.dependency_network import build_dependency_network
from app.services.market_data import get_ohlcv_dataframe

MAX_DELTA_PER_STEP = 0.12
MIN_EDGE_WEIGHT = 0.05
MAX_EDGE_WEIGHT = 0.95


def run_error_attributed_edge_reweighting(
    db: Session,
    *,
    learning_rate: float = 0.45,
    lookback_days: int = 30,
) -> Dict[str, Any]:
    net = build_dependency_network(db, window_days=90, threshold=0.25)
    edges = net["edges"]
    if not edges:
        raise ValueError("No dependency edges available to re-weight.")

    # Load recent validated returns for all participating nodes
    ret_map: Dict[str, pd.Series] = {}
    for n in net["nodes"]:
        df, _ = get_ohlcv_dataframe(db, n["id"], period="6mo")
        if len(df) >= lookback_days + 5:
            ret_map[n["id"]] = df["close"].pct_change().dropna().tail(lookback_days)

    aligned = pd.DataFrame(ret_map).dropna()
    if len(aligned) < 15:
        raise ValueError("Insufficient recent validated observations to attribute edge errors.")

    modifications: List[Dict[str, Any]] = []
    updated_edges: List[Dict[str, Any]] = []
    graph_version = net["graph_version"] + 1

    for edge in edges:
        src = edge["source"]
        dst = edge["target"]
        if src not in aligned.columns or dst not in aligned.columns:
            updated_edges.append(edge)
            continue

        prev_w = float(edge["weight"])
        sign = 1.0 if edge["sign"] == "positive" else -1.0
        r_src = aligned[src].values
        r_dst = aligned[dst].values

        # Predicted spillover vs observed target move
        pred_dst = (prev_w * sign) * r_src
        residuals = pred_dst - r_dst
        mse_error = float(np.mean(residuals ** 2))
        # Exact MSE gradient wrt unsigned weight: d/dw [0.5*(w*sign*r_src - r_dst)^2]
        grad = float(np.mean(residuals * sign * r_src))
        # Normalize gradient by source variance so update scale is dimensionally stable
        src_var = max(float(np.var(r_src)), 1e-5)
        raw_delta = -learning_rate * (grad / src_var)

        clamped = abs(raw_delta) > MAX_DELTA_PER_STEP
        bounded_delta = float(np.clip(raw_delta, -MAX_DELTA_PER_STEP, MAX_DELTA_PER_STEP))
        new_w = round(float(np.clip(prev_w + bounded_delta, MIN_EDGE_WEIGHT, MAX_EDGE_WEIGHT)), 4)

        if abs(new_w - prev_w) >= 0.0005:
            reason = (
                f"Recent {len(aligned)}-day spillover error (MSE {mse_error:.6f}) indicated "
                f"{'over-estimated' if new_w < prev_w else 'under-estimated'} transmission from "
                f"{src.replace('.NS', '')} to {dst.replace('.NS', '')}."
            )
            hist = EdgeWeightHistory(
                source_symbol=src,
                target_symbol=dst,
                previous_weight=prev_w,
                updated_weight=new_w,
                attributed_error=round(mse_error, 6),
                clamped=clamped,
                graph_version=graph_version,
                reason=reason,
            )
            db.add(hist)
            modifications.append({
                "source": src,
                "target": dst,
                "source_label": src.replace(".NS", ""),
                "target_label": dst.replace(".NS", ""),
                "previous_weight": prev_w,
                "updated_weight": new_w,
                "delta": round(new_w - prev_w, 4),
                "attributed_error_mse": round(mse_error, 6),
                "stability_clamped": clamped,
                "reason": reason,
            })

        new_edge = dict(edge)
        new_edge["weight"] = new_w
        new_edge["previous_weight"] = prev_w
        updated_edges.append(new_edge)

    explanation = (
        f"Evaluated {len(edges)} dependency relationships across {len(aligned)} recent trading days and updated "
        f"{len(modifications)} edge weight(s) using bounded MSE error attribution (max step ±{MAX_DELTA_PER_STEP})."
    )

    new_graph = DependencyGraph(
        graph_version=graph_version,
        window_days=net["window_days"],
        nodes_json=net["nodes"],
        edges_json=updated_edges,
        explanation=explanation,
    )
    db.add(new_graph)
    db.commit()

    append_audit_event(
        db,
        event_type="EDGE_REWEIGHTING_EXECUTED",
        actor="edge_reweighting_engine",
        summary=f"Updated {len(modifications)} graph edges in version {graph_version}",
        payload={"graph_version": graph_version, "modified_count": len(modifications)},
    )

    recent_history = db.query(EdgeWeightHistory).order_by(EdgeWeightHistory.id.desc()).limit(25).all()
    return {
        "graph_version": graph_version,
        "lookback_days": len(aligned),
        "modified_count": len(modifications),
        "modifications": modifications,
        "nodes": net["nodes"],
        "updated_edges": sorted(updated_edges, key=lambda e: e["weight"], reverse=True),
        "history": [
            {
                "id": h.id,
                "source": h.source_symbol,
                "target": h.target_symbol,
                "previous_weight": h.previous_weight,
                "updated_weight": h.updated_weight,
                "attributed_error": h.attributed_error,
                "clamped": h.clamped,
                "graph_version": h.graph_version,
                "reason": h.reason,
                "created_at": h.created_at.isoformat(),
            }
            for h in recent_history
        ],
        "explanation": explanation,
    }
