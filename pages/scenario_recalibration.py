from __future__ import annotations

import streamlit as st

from app.db.models import PredictionErrorRecord, RecalibrationHistory
from app.services.recalibration import run_controlled_recalibration
from ui.charts import plot_recalibration_weights
from ui.runtime import cached_instruments, db_session, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Scenario-Error Feedback Recalibration",
        "Evaluates recent rolling 5-day prediction errors across all 4 ML models, enforces data integrity guards, and updates calibrated ensemble weights.",
        feature_num=16,
        status_text="Integrity-Guarded Recalibration",
    )

    instruments = cached_instruments(exchange="NSE")
    eq_syms = [i["symbol"] for i in instruments if i.get("segment") == "EQUITY"] or ["RELIANCE.NS"]
    focus = st.session_state.get("selected_symbol", "RELIANCE.NS")
    if focus not in eq_syms:
        focus = eq_syms[0]

    c1, c2 = st.columns([2, 1])
    with c1:
        symbol = st.selectbox("Calibration Evaluation Stock", options=eq_syms, index=eq_syms.index(focus))
    with c2:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("Run Controlled Recalibration", type="primary", use_container_width=True)

    if run_btn or "last_recal_result" not in st.session_state:
        def _run():
            with db_session() as db:
                return run_controlled_recalibration(db, symbol=symbol)

        res, err = safe_service_call(_run)
        if err:
            st.error(f"Recalibration error: {err}")
        else:
            st.session_state["last_recal_result"] = res

    recal = st.session_state.get("last_recal_result")
    if recal:
        if recal.get("recalibrated"):
            st.success(f"Recalibrated Ensemble: **{recal['previous_version']} → {recal['new_version']}** (Data Verified: Yes)")
        else:
            st.warning(f"Recalibration Guard Triggered: {recal.get('reason')}")

        analysis = recal.get("analysis", {})
        err_summary = analysis.get("model_error_summary", {})
        weights = recal.get("calibrated_ensemble_weights", {})

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Evaluated Stock", analysis.get("symbol", symbol))
        with k2:
            render_kpi_card("Rolling Windows Evaluated", str(analysis.get("samples_evaluated", 0)))
        with k3:
            render_kpi_card("Data Integrity Guard", "VERIFIED" if analysis.get("data_verified") else "BLOCKED", tone="positive" if analysis.get("data_verified") else "negative")
        with k4:
            render_kpi_card("Active Version", recal.get("new_version", "v1.0.0"))

        col_ch, col_tbl = st.columns([1.0, 1.2])
        with col_ch:
            if weights:
                st.plotly_chart(plot_recalibration_weights(weights), use_container_width=True)
        with col_tbl:
            st.subheader("Per-Model Rolling 5D Error Summary")
            st.dataframe(
                [
                    {
                        "Model": m,
                        "Mean Abs Error (%)": stats["mean_abs_error_pct"],
                        "Max Abs Error (%)": stats["max_abs_error_pct"],
                        "Calibrated Weight (%)": round(weights.get(m, 0.0) * 100.0, 2),
                    }
                    for m, stats in err_summary.items()
                ],
                use_container_width=True,
                hide_index=True,
            )

            st.markdown("**Detected Error Patterns**")
            for pat in analysis.get("recurring_patterns", []):
                st.info(pat)

    def _load_db_hist():
        with db_session() as db:
            rh = db.query(RecalibrationHistory).order_by(RecalibrationHistory.id.desc()).limit(10).all()
            pe = db.query(PredictionErrorRecord).order_by(PredictionErrorRecord.id.desc()).limit(16).all()
            return rh, pe

    db_res, _ = safe_service_call(_load_db_hist)
    if db_res:
        rh, pe = db_res
        if rh:
            st.subheader("Recalibration Version History (Database)")
            st.dataframe(
                [
                    {
                        "ID": h.id,
                        "Prev Ver": h.previous_version,
                        "New Ver": h.new_version,
                        "Passed Guard": h.validation_passed,
                        "Note": h.decision_note,
                        "Created": h.created_at.isoformat()[:19],
                    }
                    for h in rh
                ],
                use_container_width=True,
                hide_index=True,
            )
        if pe:
            with st.expander("Recent Logged Prediction Error Records"):
                st.dataframe(
                    [
                        {
                            "ID": e.id,
                            "Symbol": e.symbol,
                            "Model": e.model_name,
                            "Predicted": e.predicted_value,
                            "Observed": e.observed_value,
                            "Abs Error": e.abs_error,
                            "Error %": e.pct_error,
                            "Recorded": e.recorded_at.isoformat()[:19],
                        }
                        for e in pe
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

    render_beginner_guide(
        what="Checks how accurate recent 5-day directional forecasts were against real market prices and gives higher ensemble weight to models with lower recent errors.",
        why="Market behavior shifts over time, so static model weights can degrade without periodic feedback checks.",
        impact="Includes an automatic safety guard that blocks recalibration if input OHLCV data has integrity anomalies.",
        helps="Keeps the 4-model ensemble adaptive while preserving every past version in the audit log.",
        limits="Inverse-error reweighting adjusts ensemble combination weights; it does not retrain deep neural weights live in-app.",
    )


if __name__ == "__main__":
    render()
