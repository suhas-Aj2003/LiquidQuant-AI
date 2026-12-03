from __future__ import annotations

import streamlit as st

from app.db.models import ShockSimulation
from app.services.dependency_network import NETWORK_SYMBOLS
from app.services.shock_propagation import simulate_shock_propagation
from ui.charts import plot_shock_propagation
from ui.runtime import db_session, memoized_compute, safe_service_call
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
        "Graph-Based Shock Propagation Simulation",
        "Simulates damped multi-hop market shock diffusion across connected NSE stocks using the NetworkX dependency graph.",
        feature_num=12,
        status_text="Contagion Diffusion Engine",
    )

    sym_choices = [s for s, _ in NETWORK_SYMBOLS]
    focus = st.session_state.get("selected_symbol", "HDFCBANK.NS")
    default_src = focus if focus in sym_choices else "HDFCBANK.NS"

    c1, c2, c3, c4 = st.columns([1.4, 1.1, 0.9, 1.0])
    with c1:
        source_symbol = st.selectbox("Originating Shock Stock", options=sym_choices, index=sym_choices.index(default_src))
    with c2:
        shock_pct = st.slider("Initial Shock (%)", min_value=-60.0, max_value=60.0, value=-10.0, step=1.0)
    with c3:
        max_hops = st.slider("Max Hops", min_value=1, max_value=5, value=3, step=1)
    with c4:
        damping_factor = st.slider("Damping Factor", min_value=0.15, max_value=0.95, value=0.65, step=0.05)

    run_btn = st.button("Simulate Shock Propagation", type="primary")
    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    def _compute():
        with db_session() as db:
            return simulate_shock_propagation(
                db,
                source_symbol=source_symbol,
                shock_pct=float(shock_pct),
                max_hops=int(max_hops),
                damping_factor=float(damping_factor),
            )

    sim, err = memoized_compute(
        "page_shock",
        (source_symbol, float(shock_pct), int(max_hops), float(damping_factor), nonce),
        _compute,
        force=run_btn,
    )

    if err:
        st.error(f"Shock propagation failed: {err}")
        return

    if sim:
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Shock Source", sim["source_symbol"].replace(".NS", ""))
        with k2:
            render_kpi_card("Initial Shock", f"{sim['initial_shock_pct']:+.1f}%", tone="negative" if sim["initial_shock_pct"] < 0 else "positive")
        with k3:
            render_kpi_card("Equal-Weight Portfolio Impact", f"{sim['portfolio_impact_pct']:+.2f}%", tone="negative" if sim["portfolio_impact_pct"] < 0 else "positive")
        with k4:
            render_kpi_card("Propagation Paths Found", str(len(sim["propagation_paths"])))

        st.info(sim["assumptions"])

        col_ch, col_tbl = st.columns([1.2, 1.0])
        with col_ch:
            st.plotly_chart(plot_shock_propagation(sim["affected_assets"]), use_container_width=True)
        with col_tbl:
            st.subheader("Most Affected Assets")
            st.dataframe(
                [
                    {
                        "Asset": a["label"],
                        "Sector": a["sector"],
                        "Est. Impact %": a["estimated_impact_pct"],
                        "Origin": "Source" if a["is_source"] else "Spillover",
                    }
                    for a in sim["affected_assets"]
                ],
                use_container_width=True,
                hide_index=True,
            )

        st.subheader("Multi-Hop Contagion Paths")
        if sim["propagation_paths"]:
            st.dataframe(
                [
                    {
                        "Hop": p["hop"],
                        "Contagion Path": p["path"],
                        "Edge Weight": p["edge_weight"],
                        "Estimated Impact %": p["estimated_impact_pct"],
                    }
                    for p in sim["propagation_paths"]
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No spillover paths exceeded the 0.25% minimum transmission threshold.")

        render_disclaimer_banner(sim["disclaimer"], tone="warning")

    def _load_hist():
        with db_session() as db:
            return db.query(ShockSimulation).order_by(ShockSimulation.id.desc()).limit(8).all()

    hist_rows, _ = safe_service_call(_load_hist)
    if hist_rows:
        with st.expander("Saved Shock Simulations (Database History)"):
            st.dataframe(
                [
                    {
                        "ID": r.id,
                        "Source": r.source_symbol,
                        "Initial Shock %": r.initial_shock_pct,
                        "Portfolio Impact %": r.portfolio_impact_pct,
                        "Created": r.created_at.isoformat()[:19],
                    }
                    for r in hist_rows
                ],
                use_container_width=True,
                hide_index=True,
            )

    render_beginner_guide(
        what="Simulates how a sharp drop (or surge) in one major stock could ripple through correlated companies across 1–5 network hops.",
        why="Hidden connections can amplify losses when an unexpected shock hits one sector.",
        impact="Estimates spillover impact across all network nodes using damped BFS diffusion.",
        helps="Spot indirect contagion risk before a sector crisis spills into your holdings.",
        limits="Scenario simulation based on historical correlation weights—not a guaranteed crisis prediction.",
    )


if __name__ == "__main__":
    render()
