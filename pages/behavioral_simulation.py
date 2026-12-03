from __future__ import annotations

import streamlit as st

from app.db.models import BehavioralSimulation
from app.services.behavioral_sim import simulate_behavioral_reaction
from ui.charts import plot_behavioral_gauge
from ui.runtime import db_session, memoized_compute, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import render_beginner_guide, render_disclaimer_banner, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Behavioral Reaction Simulation with Capitulation Threshold",
        "Models hypothetical investor psychological stress using prospect-theory loss aversion, drawdown pain, volatility anxiety, and duration fatigue against profile capitulation thresholds.",
        feature_num=19,
        priority=True,
        status_text="Priority Engine #19 (Simulated Estimate)",
    )

    cats = ["Conservative", "Moderate", "Growth", "Aggressive"]
    default_cat = st.session_state.get("risk_category", "Moderate")
    if default_cat not in cats:
        default_cat = "Moderate"

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        risk_category = st.selectbox("Investor Risk Profile", options=cats, index=cats.index(default_cat))
    with c2:
        portfolio_loss_pct = st.slider("Simulated Portfolio Loss (%)", min_value=0.0, max_value=80.0, value=14.0, step=1.0)
    with c3:
        market_volatility_pct = st.slider("Market Volatility (%)", min_value=5.0, max_value=120.0, value=24.0, step=1.0)
    with c4:
        stress_duration_days = st.slider("Stress Duration (Days)", min_value=0, max_value=365, value=15, step=1)

    run_btn = st.button("Simulate Behavioral Reaction", type="primary")

    def _compute():
        with db_session() as db:
            return simulate_behavioral_reaction(
                db,
                risk_category=risk_category,
                portfolio_loss_pct=float(portfolio_loss_pct),
                market_volatility_pct=float(market_volatility_pct),
                stress_duration_days=int(stress_duration_days),
            )

    res, err = memoized_compute(
        "page_behavioral",
        (risk_category, float(portfolio_loss_pct), float(market_volatility_pct), int(stress_duration_days)),
        _compute,
        force=run_btn,
    )

    if err:
        st.error(f"Behavioral simulation failed: {err}")
        return

    if res:
        render_disclaimer_banner(res["simulation_disclaimer"], tone="warning")

        dist = res["distance_to_threshold"]
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Simulated Stress Score", f"{res['simulated_stress_score']} / 100", tone="negative" if dist <= 0 else "neutral")
        with k2:
            render_kpi_card("Capitulation Threshold", f"{res['capitulation_threshold']} / 100")
        with k3:
            render_kpi_card(
                "Distance to Threshold",
                f"{dist:+.1f} pts",
                delta="PAST THRESHOLD" if dist <= 0 else "Below threshold",
                tone="negative" if dist <= 12 else "positive",
            )
        with k4:
            render_kpi_card("Behavioral Risk Level", res["behavioral_risk_level"])

        col_g, col_comp = st.columns([1.15, 1.0])
        with col_g:
            st.plotly_chart(plot_behavioral_gauge(res), use_container_width=True)
        with col_comp:
            st.subheader("Prospect-Theory Stress Breakdown")
            comp = res["components"]
            st.dataframe(
                [
                    {"Component": "Concave Drawdown Pain", "Contribution": comp["loss_pain_component"]},
                    {"Component": "Excess Volatility Anxiety", "Contribution": comp["volatility_anxiety_component"]},
                    {"Component": "Logarithmic Duration Fatigue", "Contribution": comp["duration_fatigue_component"]},
                    {"Component": "Profile Loss Aversion (λ)", "Contribution": comp["loss_aversion_multiplier"]},
                ],
                use_container_width=True,
                hide_index=True,
            )
            st.warning(f"**Simulated Response:** {res['potential_behavioral_response']}")
            st.write(res["explanation"])

    def _load_hist():
        with db_session() as db:
            return db.query(BehavioralSimulation).order_by(BehavioralSimulation.id.desc()).limit(10).all()

    hist_rows, _ = safe_service_call(_load_hist)
    if hist_rows:
        with st.expander("Saved Behavioral Simulations (Database History)"):
            st.dataframe(
                [
                    {
                        "ID": r.id,
                        "Profile": r.risk_category,
                        "Loss %": r.portfolio_loss_pct,
                        "Vol %": r.market_volatility_pct,
                        "Days": r.stress_duration_days,
                        "Stress Score": r.simulated_stress_score,
                        "Threshold": r.capitulation_threshold,
                        "Distance": r.distance_to_threshold,
                        "Response": r.potential_response,
                    }
                    for r in hist_rows
                ],
                use_container_width=True,
                hide_index=True,
            )

    render_beginner_guide(
        what="Simulates how a drawdown's depth, market volatility, and duration combine under prospect-theory loss aversion to approach a capitulation (panic-selling) threshold.",
        why="Knowing ahead of time that a 20% drawdown could push you toward panic selling helps you reduce risk *before* a crash.",
        impact="Encourages sizing portfolios so realistic downturns stay comfortably below your psychological pain limit.",
        helps="Stress-test your emotional comfort alongside mathematical portfolio volatility.",
        limits="Strictly a theoretical simulated estimate (`is_simulated_estimate=True`), not a psychological diagnosis or observation of real user behavior.",
    )


if __name__ == "__main__":
    render()
