from __future__ import annotations

import streamlit as st

from app.db.models import GraphArbitrationResult
from app.services.graph_arbitration import run_multi_layer_arbitration
from ui.charts import plot_arbitration_layers
from ui.runtime import cached_instruments, db_session, memoized_compute, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import render_badge, render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Error-Driven Multi-Layer Graph Arbitration",
        "Evaluates 5 independent risk graph layers, exposes pairwise cross-layer conflicts honestly, and arbitrates the final decision via reliability-weighted averaging.",
        feature_num=21,
        priority=True,
        status_text="Priority Engine #21 (5-Layer Arbitration)",
    )

    instruments = cached_instruments(exchange="NSE")
    eq_syms = [i["symbol"] for i in instruments if i.get("segment") == "EQUITY"] or ["RELIANCE.NS"]
    focus = st.session_state.get("selected_symbol", "RELIANCE.NS")
    if focus not in eq_syms:
        focus = eq_syms[0]

    c1, c2 = st.columns([2, 1])
    with c1:
        symbol = st.selectbox("Target Stock for 5-Layer Arbitration", options=eq_syms, index=eq_syms.index(focus))
    with c2:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("Run 5-Layer Graph Arbitration", type="primary", use_container_width=True)

    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    def _compute():
        with db_session() as db:
            return run_multi_layer_arbitration(db, symbol=symbol)

    res, err = memoized_compute("page_arbitration", (symbol, nonce), _compute, force=run_btn)
    if err:
        st.error(f"Graph arbitration failed: {err}")
        return

    if res:
        score = res["arbitrated_risk_score"]
        tone = "negative" if score >= 65 else ("positive" if score < 42 else "neutral")

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Target Stock", res["symbol"].replace(".NS", ""))
        with k2:
            render_kpi_card("Arbitrated Risk Score", f"{score} / 100", tone=tone)
        with k3:
            render_kpi_card("Cross-Layer Conflicts", str(len(res["conflicting_signals"])), tone="negative" if res["has_conflicts"] else "positive")
        with k4:
            render_kpi_card("Selected Posture", res["selected_decision"].split("—")[0].strip())

        st.success(f"**Selected Decision:** {res['selected_decision']}")
        st.info(res["explanation"])

        col_ch, col_tbl = st.columns([1.2, 1.0])
        with col_ch:
            st.plotly_chart(plot_arbitration_layers(res["active_layers"], score), use_container_width=True)
        with col_tbl:
            st.subheader("Layer-by-Layer Signals & Reliabilities")
            st.dataframe(
                [
                    {
                        "Layer": l["layer"],
                        "Risk Score": l["risk_score"],
                        "Signal Bucket": l["signal"],
                        "Reliability": l["reliability"],
                        "Detail": l["detail"],
                    }
                    for l in res["active_layers"]
                ],
                use_container_width=True,
                hide_index=True,
            )

            st.subheader(f"Detected Cross-Layer Conflicts ({len(res['conflicting_signals'])})")
            if not res["conflicting_signals"]:
                st.success("All 5 graph layers broadly agree within the 25-point conflict threshold.")
            else:
                for c in res["conflicting_signals"]:
                    st.warning(
                        f"**{c['layer_a']}** (`{c['signal_a']}`) vs **{c['layer_b']}** (`{c['signal_b']}`) — Disagreement Gap: **{c['disagreement_gap']}**"
                    )

    def _load_hist():
        with db_session() as db:
            return db.query(GraphArbitrationResult).order_by(GraphArbitrationResult.id.desc()).limit(10).all()

    hist_rows, _ = safe_service_call(_load_hist)
    if hist_rows:
        with st.expander("Persisted Multi-Layer Arbitration History (Database)"):
            st.dataframe(
                [
                    {
                        "ID": r.id,
                        "Symbol": r.target_symbol,
                        "Arbitrated Score": r.arbitrated_risk_score,
                        "Conflicts": len(r.conflicting_signals_json or []),
                        "Decision": r.selected_decision,
                        "Created": r.created_at.isoformat()[:19],
                    }
                    for r in hist_rows
                ],
                use_container_width=True,
                hide_index=True,
            )

    render_beginner_guide(
        what="Cross-checks 5 separate risk perspectives (Dependency Graph, Market Regime, Shock Spillover, Volatility/VaR Exposure, and Recent Forecast Error) before giving a single posture decision.",
        why="Different analytical signals often disagree—for example, a stock may look calm on volatility while forecast errors are spiking.",
        impact="Surfaces conflicts openly instead of hiding them and weights more reliable layers higher.",
        helps="Prevents overconfidence when risk engines send mixed signals.",
        limits="Reliability weights depend on recent forecast error variance and historical sample coverage.",
    )


if __name__ == "__main__":
    render()
