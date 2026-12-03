from __future__ import annotations

import streamlit as st

from app.db.models import ConformalInterval
from app.services.conformal_shock import compute_conformal_shock_bands
from ui.charts import plot_conformal_band
from ui.runtime import cached_instruments, db_session, memoized_compute, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import (
    render_badge,
    render_beginner_guide,
    render_disclaimer_banner,
    render_kpi_card,
    render_page_header,
)


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Conformal Shock-Loss Bands & Gated Actions",
        "Split-conformal calibration over historical 5-day return residuals producing finite-sample loss bounds and 4-tier safety gating.",
        feature_num=18,
        priority=True,
        status_text="Priority Engine #18",
    )

    instruments = cached_instruments(exchange="NSE")
    eq_syms = [i["symbol"] for i in instruments if i.get("segment") == "EQUITY"] or ["RELIANCE.NS"]
    focus = st.session_state.get("selected_symbol", "RELIANCE.NS")
    if focus not in eq_syms:
        focus = eq_syms[0]

    c1, c2, c3, c4 = st.columns([1.4, 1.0, 1.0, 1.0])
    with c1:
        symbol = st.selectbox("Target Stock", options=eq_syms, index=eq_syms.index(focus))
    with c2:
        coverage_level = st.selectbox("Target Coverage Level", options=[0.80, 0.85, 0.90, 0.95], index=2, format_func=lambda x: f"{int(x*100)}%")
    with c3:
        shock_pct = st.slider("Stress Shock Input (%)", min_value=-50.0, max_value=10.0, value=-10.0, step=1.0)
    with c4:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("Calibrate Band & Gate", type="primary", use_container_width=True)

    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    def _compute():
        with db_session() as db:
            return compute_conformal_shock_bands(
                db,
                symbol=symbol,
                shock_pct=float(shock_pct),
                coverage_level=float(coverage_level),
            )

    res, err = memoized_compute(
        "page_conformal",
        (symbol, float(shock_pct), float(coverage_level), nonce),
        _compute,
        force=run_btn,
    )

    if err:
        st.error(f"Conformal calibration failed: {err}")
        return

    if res:
        gate = res["gate_status"]
        gate_tone = (
            "positive"
            if gate == "Action allowed"
            else ("neutral" if gate == "Action restricted" else "negative")
        )
        badge_tone = (
            "green"
            if gate == "Action allowed"
            else ("amber" if gate == "Action restricted" else "red")
        )

        st.markdown(
            f"{render_badge('Safety Gate: ' + gate, badge_tone)} "
            f"{render_badge('Regime: ' + res['market_regime'], 'blue')} "
            f"{render_badge('Calib Samples: ' + str(res['calibration_samples']), 'slate')}",
            unsafe_allow_html=True,
        )

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Safety Gate Status", gate, tone=gate_tone)
        with k2:
            render_kpi_card(
                "Calibrated Loss Band",
                f"[{res['lower_loss_pct']:+.2f}%, {res['upper_loss_pct']:+.2f}%]",
                delta=f"Point Est: {res['point_loss_estimate_pct']:+.2f}%",
                tone="negative" if res["point_loss_estimate_pct"] < 0 else "positive",
            )
        with k3:
            render_kpi_card("Band Width / Radius", f"{res['interval_width_pct']}%", subtext=f"Radius q = ±{res['conformal_radius_pct']}%")
        with k4:
            render_kpi_card(
                "Empirical Holdout Coverage",
                f"{res['empirical_holdout_coverage_pct']}%",
                delta=f"Target: {res['coverage_level_pct']}%",
                tone="positive" if res["empirical_holdout_coverage_pct"] >= res["coverage_level_pct"] - 10 else "negative",
            )

        st.info(f"**Gate Rationale:** {res['gate_reason']}")
        st.write(res["beginner_explanation"])

        st.plotly_chart(plot_conformal_band(res), use_container_width=True)
        render_disclaimer_banner(res["disclaimer"], tone="warning")

    def _load_hist():
        with db_session() as db:
            return db.query(ConformalInterval).order_by(ConformalInterval.id.desc()).limit(12).all()

    hist_rows, _ = safe_service_call(_load_hist)
    if hist_rows:
        with st.expander("Persisted Conformal Intervals & Gate Decisions (Database)"):
            st.dataframe(
                [
                    {
                        "ID": r.id,
                        "Symbol": r.symbol,
                        "Coverage": f"{int(r.coverage_level*100)}%",
                        "Point Est %": r.point_loss_estimate_pct,
                        "Lower %": r.lower_loss_pct,
                        "Upper %": r.upper_loss_pct,
                        "Width %": r.interval_width_pct,
                        "Emp. Cov": f"{r.empirical_coverage*100:.1f}%",
                        "Gate Status": r.gate_status,
                        "Created": r.created_at.isoformat()[:19],
                    }
                    for r in hist_rows
                ],
                use_container_width=True,
                hide_index=True,
            )

    render_beginner_guide(
        what="Uses split-conformal prediction on historical 5-day errors to build an uncertainty band around shock losses, then gates risky actions when uncertainty or tail risk gets too high.",
        why="A single point loss estimate can be dangerously misleading when market volatility widens.",
        impact="Automatically feeds Action Ranking (#22) and logs every gate decision to the SHA-256 audit chain (#15).",
        helps="Know when uncertainty is too wide to add exposure safely.",
        limits="Finite-sample conformal bounds assume approximate exchangeability and cannot protect against unprecedented black-swan regime breaks.",
    )


if __name__ == "__main__":
    render()
