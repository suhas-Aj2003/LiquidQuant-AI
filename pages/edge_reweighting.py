from __future__ import annotations

import streamlit as st

from app.db.models import EdgeWeightHistory
from app.services.edge_reweighting import run_error_attributed_edge_reweighting
from ui.charts import plot_edge_reweighting
from ui.runtime import db_session, memoized_compute, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import render_badge, render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Error-Attributed Edge Re-Weighting",
        "Evaluates recent aligned return residuals across dependency edges and applies variance-normalized MSE gradient updates clamped to ±0.12 per step within [0.05, 0.95].",
        feature_num=17,
        priority=True,
        status_text="Priority Engine #17",
    )

    c1, c2, c3 = st.columns([1.2, 1.2, 1.0])
    with c1:
        learning_rate = st.slider("Learning Rate", min_value=0.05, max_value=1.50, value=0.45, step=0.05)
    with c2:
        lookback_days = st.slider("Aligned Lookback Window (Days)", min_value=15, max_value=120, value=30, step=5)
    with c3:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("Execute Edge Re-Weighting", type="primary", use_container_width=True)

    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    def _compute():
        with db_session() as db:
            return run_error_attributed_edge_reweighting(
                db,
                learning_rate=float(learning_rate),
                lookback_days=int(lookback_days),
            )

    res, err = memoized_compute(
        "page_edge_reweight",
        (round(float(learning_rate), 2), int(lookback_days), nonce),
        _compute,
        force=run_btn,
    )

    if err:
        st.error(f"Edge re-weighting failed: {err}")
        return

    if res:
        clamped_cnt = sum(1 for m in res["modifications"] if m.get("stability_clamped"))
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("New Graph Version", f"v{res['graph_version']}")
        with k2:
            render_kpi_card("Lookback Days Used", str(res["lookback_days"]))
        with k3:
            render_kpi_card("Modified Edges", str(res["modified_count"]), tone="positive" if res["modified_count"] > 0 else "neutral")
        with k4:
            render_kpi_card("Stability Clamped (±0.12)", str(clamped_cnt))

        st.info(res["explanation"])

        if res["modifications"]:
            st.plotly_chart(plot_edge_reweighting(res["modifications"]), use_container_width=True)
            st.subheader("Modified Dependency Edges")
            st.dataframe(
                [
                    {
                        "Edge": f"{m['source_label']} → {m['target_label']}",
                        "Previous Weight": m["previous_weight"],
                        "Updated Weight": m["updated_weight"],
                        "Delta": m["delta"],
                        "Attributed MSE": m["attributed_error_mse"],
                        "Stability Clamped": m["stability_clamped"],
                        "Reason": m["reason"],
                    }
                    for m in res["modifications"]
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("All edge weights are already aligned within 0.0005 tolerance over this lookback window.")

        with st.expander("Full Updated Graph Edges & Historical Re-Weighting Audit"):
            st.markdown("**All Graph Edges (Current Version)**")
            st.dataframe(
                [
                    {
                        "Source": e["source"].replace(".NS", ""),
                        "Target": e["target"].replace(".NS", ""),
                        "Weight": e["weight"],
                        "Correlation": e["correlation"],
                        "Sign": e["sign"],
                    }
                    for e in res["updated_edges"]
                ],
                use_container_width=True,
                hide_index=True,
            )
            st.markdown("**Edge Weight History (Database Records)**")
            st.dataframe(res["history"], use_container_width=True, hide_index=True)

    render_beginner_guide(
        what="Checks whether recent stock shock spillovers matched the dependency graph's edge weights and adjusts inaccurate weights gently using MSE gradient updates.",
        why="Correlations drift over time—an outdated edge weight can overstate or understate portfolio contagion risk.",
        impact="Every update is bounded (±0.12 max step) and version-tracked so graph updates never oscillate wildly.",
        helps="Automatically improves Dependency Network (#9) and Shock Propagation (#12) accuracy over time.",
        limits="Assumes approximate linear spillover between daily returns and requires at least 15 aligned trading days.",
    )


if __name__ == "__main__":
    render()
