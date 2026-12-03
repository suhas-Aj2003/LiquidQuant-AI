from __future__ import annotations

import streamlit as st

from app.db.models import PropagationDelayEstimate
from app.services.dependency_network import NETWORK_SYMBOLS
from app.services.propagation_delay import estimate_propagation_delays
from ui.charts import plot_propagation_delay_ccf
from ui.runtime import db_session, memoized_compute, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import render_badge, render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Learned Propagation-Delay Windows",
        "Estimates regime-conditioned empirical cross-correlation lag windows (0–10 trading days) with Fisher standard-error significance testing.",
        feature_num=20,
        priority=True,
        status_text="Priority Engine #20",
    )

    sym_choices = [s for s, _ in NETWORK_SYMBOLS]
    focus = st.session_state.get("selected_symbol", "HDFCBANK.NS")
    default_src = focus if focus in sym_choices else "HDFCBANK.NS"

    c1, c2 = st.columns([2, 1])
    with c1:
        source_symbol = st.selectbox("Originating Source Stock", options=sym_choices, index=sym_choices.index(default_src))
    with c2:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("Estimate Delay Windows", type="primary", use_container_width=True)

    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    def _compute():
        with db_session() as db:
            return estimate_propagation_delays(db, source_symbol=source_symbol)

    res, err = memoized_compute("page_delay", (source_symbol, nonce), _compute, force=run_btn)
    if err:
        st.error(f"Propagation delay estimation failed: {err}")
        return

    if res:
        estimates = res["estimates"]
        sig_cnt = sum(1 for e in estimates if e["evidence_sufficient"])
        avg_unc = sum(e["uncertainty_score"] for e in estimates) / max(len(estimates), 1)

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Source Asset", res["source_symbol"].replace(".NS", ""))
        with k2:
            render_kpi_card("Active Regime Context", res["regime_context"])
        with k3:
            render_kpi_card("Statistically Significant Pairs", f"{sig_cnt} / {len(estimates)}", tone="positive" if sig_cnt > 0 else "neutral")
        with k4:
            render_kpi_card("Avg. Uncertainty Score", f"{avg_unc*100:.0f}%")

        st.info(f"**Methodology:** {res['methodology']}")

        st.subheader("Estimated Contagion Delay Windows")
        st.dataframe(
            [
                {
                    "Source → Target": f"{e['source_symbol'].replace('.NS','')} → {e['target_label']}",
                    "Delay Window": e["delay_window"],
                    "Peak Lag (Days)": e["peak_lag_days"] if e["peak_lag_days"] is not None else "—",
                    "Dependency Strength": e["dependency_strength"],
                    "Uncertainty %": f"{e['uncertainty_score']*100:.0f}%",
                    "Evidence Sufficient": e["evidence_sufficient"],
                    "Samples (Days)": e["historical_sample_count"],
                }
                for e in estimates
            ],
            use_container_width=True,
            hide_index=True,
        )

        # Interactive CCF lag chart for selected target
        if estimates:
            target_labels = [e["target_label"] for e in estimates]
            chosen_tgt = st.selectbox("Inspect Cross-Correlation Lag Profile (0–10 Days) for Target Stock", options=target_labels)
            chosen_est = next(e for e in estimates if e["target_label"] == chosen_tgt)
            st.markdown(
                f"{render_badge('Evidence Sufficient' if chosen_est['evidence_sufficient'] else 'Insufficient Evidence', 'green' if chosen_est['evidence_sufficient'] else 'amber')} "
                f"{render_badge(chosen_est['delay_window'], 'blue')}",
                unsafe_allow_html=True,
            )
            st.write(chosen_est["explanation"])
            if chosen_est.get("lag_profile"):
                st.plotly_chart(plot_propagation_delay_ccf(chosen_est), use_container_width=True)

    def _load_hist():
        with db_session() as db:
            return db.query(PropagationDelayEstimate).order_by(PropagationDelayEstimate.id.desc()).limit(12).all()

    hist_rows, _ = safe_service_call(_load_hist)
    if hist_rows:
        with st.expander("Persisted Propagation Delay Estimates (Database)"):
            st.dataframe(
                [
                    {
                        "ID": r.id,
                        "Source": r.source_symbol,
                        "Target": r.target_symbol,
                        "Min–Max Lag": f"{r.delay_min_days}–{r.delay_max_days}" if r.evidence_sufficient else "N/A",
                        "Peak Lag": r.peak_lag_days,
                        "Strength": r.dependency_strength,
                        "Regime": r.regime_context,
                        "Uncertainty": r.uncertainty_score,
                        "Samples": r.historical_sample_count,
                    }
                    for r in hist_rows
                ],
                use_container_width=True,
                hide_index=True,
            )

    render_beginner_guide(
        what="Tests how many trading days (0 to 10) it historically takes for a move in one stock to echo in correlated stocks under similar volatility regimes.",
        why="Some shocks hit the same day (lag 0), while indirect supply-chain or institutional rebalancing spillovers take 1–5 trading days.",
        impact="Pairs without statistically significant Fisher correlation explicitly report 'Unavailable / Unreliable' rather than inventing fake delay numbers.",
        helps="Avoid assuming contagion is finished on day 1 when multi-day lag windows remain open.",
        limits="Daily closing bars cannot resolve intraday (minute-level) spillover dynamics.",
    )


if __name__ == "__main__":
    render()
