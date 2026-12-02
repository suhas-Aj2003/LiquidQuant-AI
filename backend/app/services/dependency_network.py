from __future__ import annotations

from typing import Any, Dict, List
import networkx as nx
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.db.models import DependencyGraph, EdgeWeightHistory
from app.services.market_data import get_ohlcv_dataframe

NETWORK_SYMBOLS = [
    ("RELIANCE.NS", "Energy"),
    ("TCS.NS", "IT"),
    ("INFY.NS", "IT"),
    ("HDFCBANK.NS", "Banking"),
    ("ICICIBANK.NS", "Banking"),
    ("SBIN.NS", "Banking"),
    ("BHARTIARTL.NS", "Telecom"),
    ("ITC.NS", "FMCG"),
    ("LT.NS", "Infra"),
    ("SUNPHARMA.NS", "Pharma"),
]


def build_dependency_network(db: Session, window_days: int = 90, threshold: float = 0.25) -> Dict[str, Any]:
    price_map: Dict[str, pd.Series] = {}
    sector_map: Dict[str, str] = {}
    for sym, sec in NETWORK_SYMBOLS:
        try:
            df, _ = get_ohlcv_dataframe(db, sym, period="1y")
            if len(df) >= 45:
                price_map[sym] = df["close"]
                sector_map[sym] = sec
        except Exception:
            continue

    aligned = pd.DataFrame(price_map).dropna().tail(max(window_days, 40))
    if aligned.shape[1] < 3 or len(aligned) < 30:
        raise ValueError("Insufficient aligned historical data across stocks to construct dependency network.")

    returns = aligned.pct_change().dropna()
    corr_full = returns.corr()
    corr_recent = returns.tail(30).corr()

    # Apply any learned edge adjustments from Feature 17 (EdgeWeightHistory)
    latest_graph = db.query(DependencyGraph).order_by(DependencyGraph.id.desc()).first()
    next_version = (latest_graph.graph_version + 1) if latest_graph else 1
    overrides: Dict[tuple[str, str], float] = {}
    for row in db.query(EdgeWeightHistory).order_by(EdgeWeightHistory.id.asc()).all():
        overrides[(row.source_symbol, row.target_symbol)] = row.updated_weight

    G = nx.DiGraph()
    for sym in aligned.columns:
        vol = float(returns[sym].std() * np.sqrt(252.0) * 100.0)
        G.add_node(sym, sector=sector_map.get(sym, "Equity"), volatility_pct=round(vol, 2))

    edges_out: List[Dict[str, Any]] = []
    cols = list(aligned.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            a, b = cols[i], cols[j]
            base_corr = float(corr_full.loc[a, b])
            roll_30 = float(corr_recent.loc[a, b])
            if abs(base_corr) < threshold and (a, b) not in overrides and (b, a) not in overrides:
                continue

            # Check lag-1 lead-lag relationship to determine statistical directionality
            ab_lag = float(returns[a].shift(1).corr(returns[b]))
            ba_lag = float(returns[b].shift(1).corr(returns[a]))
            if np.isnan(ab_lag):
                ab_lag = 0.0
            if np.isnan(ba_lag):
                ba_lag = 0.0

            if abs(ab_lag) >= abs(ba_lag):
                src, dst, lead_corr = a, b, ab_lag
            else:
                src, dst, lead_corr = b, a, ba_lag

            raw_strength = round(0.7 * abs(base_corr) + 0.3 * abs(roll_30), 4)
            strength = overrides.get((src, dst), raw_strength)
            sign = 1 if base_corr >= 0 else -1

            G.add_edge(src, dst, weight=strength, correlation=round(base_corr, 3), rolling_30d=round(roll_30, 3))
            edges_out.append({
                "source": src,
                "target": dst,
                "correlation": round(base_corr, 3),
                "rolling_30d_corr": round(roll_30, 3),
                "lag1_lead_corr": round(lead_corr, 3),
                "weight": round(strength, 4),
                "sign": "positive" if sign > 0 else "inverse",
                "reason": (
                    f"{src.replace('.NS', '')} and {dst.replace('.NS', '')} move together (corr {base_corr:+.2f}); "
                    f"{'same sector exposure' if sector_map[src] == sector_map[dst] else 'shared macro/institutional flows'}."
                ),
            })

    centrality = nx.degree_centrality(G) if len(G.nodes) > 0 else {}
    nodes_out = [
        {
            "id": n,
            "label": n.replace(".NS", ""),
            "sector": G.nodes[n]["sector"],
            "volatility_pct": G.nodes[n]["volatility_pct"],
            "centrality": round(float(centrality.get(n, 0.0)), 3),
        }
        for n in G.nodes
    ]

    explanation = (
        f"Built an inter-asset dependency network across {len(nodes_out)} NSE stocks using {len(returns)} trading days "
        f"and {len(edges_out)} significant connections. Strong links show stocks that tend to react to similar market forces—note that statistical correlation does not prove direct causation."
    )

    rec = DependencyGraph(
        graph_version=next_version,
        window_days=window_days,
        nodes_json=nodes_out,
        edges_json=edges_out,
        explanation=explanation,
    )
    db.add(rec)
    db.commit()

    return {
        "graph_version": next_version,
        "window_days": window_days,
        "nodes": nodes_out,
        "edges": sorted(edges_out, key=lambda e: e["weight"], reverse=True),
        "explanation": explanation,
        "causation_disclaimer": "Correlation and lead-lag relationships indicate historical co-movement, not guaranteed causal proof.",
    }
