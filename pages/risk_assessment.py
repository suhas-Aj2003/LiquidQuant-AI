from __future__ import annotations

import streamlit as st

from app.db.models import InvestorRiskProfile
from app.services.risk_profile import assess_investor_risk
from ui.runtime import db_session, get_active_user_id, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import format_inr, render_badge, render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Investor Risk-Profile Assessment",
        "Evaluates investment horizon, loss comfort, objective, and liquidity needs to assign a calibrated risk profile (no sensitive banking details collected).",
        feature_num=5,
        status_text="Multi-Factor Risk Profiler",
    )

    user_id = get_active_user_id()

    with st.form("risk_profile_form"):
        c1, c2 = st.columns(2)
        with c1:
            duration = st.number_input("Investment Duration (Years)", min_value=0.5, max_value=50.0, value=5.0, step=0.5)
            tolerance = st.selectbox(
                "Risk Tolerance",
                options=["low", "moderate", "high"],
                index=1,
                format_func=lambda x: {"low": "Low (Prefer stability)", "moderate": "Moderate (Balanced)", "high": "High (Can ride swings)"}[x],
            )
            objective = st.selectbox(
                "Investment Objective",
                options=["capital_preservation", "steady_income", "balanced_growth", "wealth_creation"],
                index=2,
                format_func=lambda x: x.replace("_", " ").title(),
            )
        with c2:
            amount = st.number_input("Planned Capital (₹)", min_value=5000.0, max_value=1_000_000_000.0, value=500000.0, step=25000.0)
            liquidity = st.selectbox(
                "Short-Term Liquidity Need",
                options=["high", "medium", "low"],
                index=1,
                format_func=lambda x: {"high": "High (May need cash soon)", "medium": "Medium", "low": "Low (Can stay invested)"}[x],
            )
            goal = st.text_input("Financial Goal", value="Long-term wealth creation")

        submitted = st.form_submit_button("Calculate & Save Risk Profile", type="primary", use_container_width=True)

    if submitted:
        def _assess():
            with db_session() as db:
                return assess_investor_risk(
                    db,
                    investment_duration_years=float(duration),
                    investment_objective=objective,
                    risk_tolerance=tolerance,
                    investment_amount=float(amount),
                    financial_goal=goal.strip() or "Long-term wealth creation",
                    liquidity_need=liquidity,
                    user_id=user_id,
                )

        res, err = safe_service_call(_assess)
        if err:
            st.error(f"Risk assessment failed: {err}")
        elif res:
            st.session_state["last_risk_profile"] = res
            st.session_state["risk_category"] = res["risk_category"]
            st.session_state["risk_profile_id"] = res["profile_id"]
            st.session_state["last_investment_amount"] = float(amount)
            st.session_state["last_financial_goal"] = goal.strip()
            st.success(f"Assigned Risk Category: **{res['risk_category']}** (Score {res['risk_score']}/100)")

    res = st.session_state.get("last_risk_profile")
    if res:
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Risk Score", f"{res['risk_score']} / 100")
        with k2:
            render_kpi_card("Assigned Category", res["risk_category"], delta=res["beginner_risk_label"], tone="neutral")
        with k3:
            render_kpi_card("Drawdown Comfort", res["max_drawdown_comfort"])
        with k4:
            render_kpi_card("Planned Capital", format_inr(res["investment_amount"], 0), subtext=f"{res['investment_duration_years']:g} yr(s)")

        st.info(res["explanation"])
        st.caption(res["privacy_note"])

    # Database history
    def _load_history():
        with db_session() as db:
            q = db.query(InvestorRiskProfile)
            if user_id is not None:
                q = q.filter(InvestorRiskProfile.user_id == user_id)
            return q.order_by(InvestorRiskProfile.id.desc()).limit(10).all()

    hist_rows, _ = safe_service_call(_load_history)
    if hist_rows:
        st.subheader("Saved Risk Profile History (Database)")
        st.dataframe(
            [
                {
                    "ID": r.id,
                    "Category": r.risk_category,
                    "Score": r.risk_score,
                    "Duration (Yrs)": r.investment_duration_years,
                    "Capital (₹)": r.investment_amount,
                    "Tolerance": r.risk_tolerance,
                    "Liquidity": r.liquidity_need,
                    "Goal": r.financial_goal,
                    "Created": r.created_at.isoformat()[:19],
                }
                for r in hist_rows
            ],
            use_container_width=True,
            hide_index=True,
        )

    render_beginner_guide(
        what="Scores your timeline, comfort with temporary market dips, goal, and cash liquidity needs to place you in Conservative, Moderate, Growth, or Aggressive tiers.",
        why="Taking more risk than your comfort allows is the top reason investors panic-sell during normal market corrections.",
        impact="Automatically feeds Portfolio Construction (#6), Behavioral Simulation (#19), and Action Ranking (#22).",
        helps="Keeps your investment plan aligned with your real-life horizon.",
        limits="Update your assessment whenever your income, cash needs, or goals change.",
    )


if __name__ == "__main__":
    render()
