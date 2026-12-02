from __future__ import annotations

from collections import deque
from typing import Any, Dict, List
import networkx as nx
from sqlalchemy.orm import Session

from app.db.models import ShockSimulation
from app.services.dependency_network import build_dependency_network


def simulate_shock_propagation(
    db: Session,
    *,
    source_symbol: str,
    shock_pct: float = -10.0,
    max_hops: int = 3,
    damping_factor: float = 0.65,
) -> Dict[str, Any]:
    if abs(shock_pct) > 60:
        raise ValueError("Shock magnitude must be within -60% to +60%.")

    net = build_dependency_network(db, window_days=90, threshold=0.2)
    G = nx.Graph()
    for n in net["nodes"]:
        G.add_node(n["id"], **n)
    for e in net["edges"]:
        signed_w = e["weight"] * (1.0 if e["sign"] == "positive" else -1.0)
        G.add_edge(e["source"], e["target"], weight=e["weight"], signed_weight=signed_w, correlation=e["correlation"])

    norm_src = source_symbol.strip().upper()
    if "." not in norm_src and not norm_src.startswith("^"):
        norm_src = f"{norm_src}.NS"
    if norm_src not in G:
        raise ValueError(f"{norm_src} is not in the current dependency network nodes: {list(G.nodes)}")

    # Damped shortest-path / BFS propagation across dependency edges
    impacts: Dict[str, float] = {norm_src: shock_pct}
    paths: List[Dict[str, Any]] = []
    queue = deque([(norm_src, shock_pct, 0, [norm_src])])
    visited_best: Dict[str, float] = {norm_src: abs(shock_pct)}

    while queue:
        curr, curr_shock, hop, path = queue.popleft()
        if hop >= max_hops:
            continue
        for nbr in G.neighbors(curr):
            edge_data = G[curr][nbr]
            w = float(edge_data["signed_weight"])
            transmitted = curr_shock * w * damping_factor
            if abs(transmitted) < 0.25:
                continue
            if abs(transmitted) > visited_best.get(nbr, 0.0):
                visited_best[nbr] = abs(transmitted)
                impacts[nbr] = round(transmitted, 2)
                new_path = path + [nbr]
                paths.append({
                    "from": curr.replace(".NS", ""),
                    "to": nbr.replace(".NS", ""),
                    "hop": hop + 1,
                    "edge_weight": round(abs(w), 3),
                    "estimated_impact_pct": round(transmitted, 2),
                    "path": " → ".join(p.replace(".NS", "") for p in new_path),
                })
                queue.append((nbr, transmitted, hop + 1, new_path))

    affected_assets = sorted(
        [
            {
                "symbol": sym,
                "label": sym.replace(".NS", ""),
                "sector": G.nodes[sym].get("sector", "Equity"),
                "estimated_impact_pct": round(val, 2),
                "is_source": sym == norm_src,
            }
            for sym, val in impacts.items()
        ],
        key=lambda x: abs(x["estimated_impact_pct"]),
        reverse=True,
    )

    # Equal-weight portfolio estimate across network nodes
    total_nodes = max(len(G.nodes), 1)
    portfolio_impact_pct = round(sum(impacts.get(n, 0.0) for n in G.nodes) / total_nodes, 2)
    assumptions = (
        f"Assumes a {shock_pct:+.1f}% shock originates in {norm_src.replace('.NS', '')} and propagates up to {max_hops} network hops "
        f"with {damping_factor:.2f} damping per hop along historical dependency edges. This is a scenario model, not a guaranteed forecast."
    )

    rec = ShockSimulation(
        source_symbol=norm_src,
        initial_shock_pct=shock_pct,
        portfolio_impact_pct=portfolio_impact_pct,
        affected_assets_json=affected_assets,
        propagation_paths_json=paths,
        assumptions=assumptions,
    )
    db.add(rec)
    db.commit()

    return {
        "source_symbol": norm_src,
        "initial_shock_pct": shock_pct,
        "portfolio_impact_pct": portfolio_impact_pct,
        "affected_assets": affected_assets,
        "propagation_paths": sorted(paths, key=lambda x: abs(x["estimated_impact_pct"]), reverse=True),
        "assumptions": assumptions,
        "disclaimer": "Simulated graph shock propagation estimates potential contagion paths and is not a guaranteed prediction.",
    }
