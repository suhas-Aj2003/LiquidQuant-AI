from __future__ import annotations

import streamlit as st

from app.services.dependency_network import build_dependency_network
from ui.charts import plot_dependency_network
from ui.runtime import db_session, memoized_compute
from ui.sidebar import render_top_status_bar
from ui.theme import (
    render_beginner_guide,
    render_disclaimer_banner,
    render_kpi_card,
    render_page_header,
)


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Inter-Asset Dependency Network",
        "Constructs a directed NetworkX co-movement graph using rolling correlations, lag-1 lead-lag directionality, and learned Feature 17 edge overrides.",
        feature_num=9,
        status_text="NetworkX Graph Engine",
    )

    c1, c2, c3 = st.columns([1.2, 1.2, 1.0])
    with c1:
        window_days = st.slider("Rolling Window (Trading Days)", min_value=30, max_value=250, value=90, step=10)
    with c2:
        threshold = st.slider("Correlation Edge Threshold", min_value=0.05, max_value=0.85, value=0.25, step=0.05)
    with c3:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("Rebuild Dependency Graph", type="primary", use_container_width=True)

    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    def _compute():
        with db_session() as db:
            return build_dependency_network(db, window_days=int(window_days), threshold=float(threshold))

    net, err = memoized_compute(
        "page_network",
        (int(window_days), round(float(threshold), 3), nonce),
        _compute,
        force=run_btn,
    )

    if err:
        st.error(f"Dependency network construction failed: {err}")
        return

    if net:
        nodes = net["nodes"]
        edges = net["edges"]
        top_node = max(nodes, key=lambda n: n["centrality"]) if nodes else None

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Graph Version", f"v{net['graph_version']}")
        with k2:
            render_kpi_card("Connected Assets", str(len(nodes)))
        with k3:
            render_kpi_card("Significant Edges", str(len(edges)))
        with k4:
            render_kpi_card(
                "Most Central Stock",
                top_node["label"] if top_node else "—",
                delta=f"Centrality {top_node['centrality']}" if top_node else "",
                tone="neutral",
            )

        st.info(net["explanation"])

        col_g, col_t = st.columns([1.25, 1.0])
        with col_g:
            st.plotly_chart(plot_dependency_network(nodes, edges), use_container_width=True)
        with col_t:
            st.subheader("Node Centrality & Volatility")
            st.dataframe(
                [
                    {
                        "Asset": n["label"],
                        "Sector": n["sector"],
                        "Ann. Volatility %": n["volatility_pct"],
                        "Centrality": n["centrality"],
                    }
                    for n in sorted(nodes, key=lambda x: x["centrality"], reverse=True)
                ],
                use_container_width=True,
                hide_index=True,
            )

        st.subheader("Significant Inter-Asset Dependency Edges")
        st.dataframe(
            [
                {
                    "Source": e["source"].replace(".NS", ""),
                    "Target": e["target"].replace(".NS", ""),
                    "Weight": e["weight"],
                    "Full Corr": e["correlation"],
                    "30D Corr": e["rolling_30d_corr"],
                    "Lag-1 Lead": e["lag1_lead_corr"],
                    "Sign": e["sign"],
                    "Explanation": e["reason"],
                }
                for e in edges
            ],
            use_container_width=True,
            hide_index=True,
        )

        render_disclaimer_banner(net["causation_disclaimer"], tone="warning")

    render_beginner_guide(
        what="Maps which Indian stocks tend to rise or fall together based on historical returns and lead-lag relationships.",
        why="If your stocks are tightly linked, a drop in one sector can quickly ripple across your whole portfolio.",
        impact="Integrates adaptive edge weights from Priority Engine #17 and powers Shock Propagation (#12) and Graph Arbitration (#21).",
        helps="Helps you pick genuinely diversified stocks across independent clusters.",
        limits="Statistical correlation and lead-lag patterns do not prove direct causal relationships.",
    )


if __name__ == "__main__":
    render()
