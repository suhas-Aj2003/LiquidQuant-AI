from __future__ import annotations

import streamlit as st

from app.db.models import PortfolioRecommendation
from app.services.portfolio_builder import construct_personalized_portfolio
from ui.charts import plot_portfolio_allocations
from ui.runtime import db_session, memoized_compute, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import (
    format_inr,
    render_beginner_guide,
    render_disclaimer_banner,
    render_kpi_card,
    render_page_header,
)


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Personalized Portfolio Construction",
        "Builds a diversified, sector-capped NSE equity allocation tailored to your capital, risk profile, and financial goal with per-stock rationales.",
        feature_num=6,
        status_text="Sector-Capped Risk Builder",
    )

    default_cat = st.session_state.get("risk_category", "Moderate")
    cats = ["Conservative", "Moderate", "Growth", "Aggressive"]
    if default_cat not in cats:
        default_cat = "Moderate"

    default_cap = float(st.session_state.get("last_investment_amount", 500000.0))
    default_goal = str(st.session_state.get("last_financial_goal", "Long-term wealth building"))
    profile_id = st.session_state.get("risk_profile_id")

    with st.form("portfolio_construct_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            capital = st.number_input("Investment Capital (₹)", min_value=1000.0, max_value=1_000_000_000.0, value=default_cap, step=25000.0)
        with c2:
            risk_category = st.selectbox("Risk Profile", options=cats, index=cats.index(default_cat))
        with c3:
            financial_goal = st.text_input("Financial Goal", value=default_goal)

        build_btn = st.form_submit_button("Construct Personalized Portfolio", type="primary", use_container_width=True)

    def _build():
        with db_session() as db:
            return construct_personalized_portfolio(
                db,
                capital=float(capital),
                risk_category=risk_category,
                financial_goal=financial_goal.strip() or "Long-term wealth building",
                risk_profile_id=profile_id,
            )

    port, err = memoized_compute(
        "page_construct",
        (float(capital), risk_category, financial_goal.strip(), profile_id),
        _build,
        force=build_btn,
    )

    if err:
        st.error(f"Portfolio construction failed: {err}")
        return

    if port:
        st.session_state["risk_category"] = port["risk_category"]
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Capital Planned", format_inr(port["capital"], 0))
        with k2:
            render_kpi_card("Risk Bucket", port["risk_category"])
        with k3:
            render_kpi_card("Est. Annual Return", f"{port['expected_annual_return_pct']}%", delta=f"Vol {port['expected_volatility_pct']}%", tone="positive" if port["expected_annual_return_pct"] >= 0 else "negative")
        with k4:
            render_kpi_card("Diversification Score", f"{port['diversification_score']} / 100", subtext="Max 34% sector cap enforced")

        st.success(port["explanation"])

        col_chart, col_tbl = st.columns([1.0, 1.35])
        with col_chart:
            st.plotly_chart(plot_portfolio_allocations(port["allocations"], "Personalized NSE Allocation"), use_container_width=True)
        with col_tbl:
            st.subheader("Allocation Breakdown & Stock Rationales")
            st.dataframe(
                [
                    {
                        "Stock": a["display_symbol"],
                        "Sector": a["sector"],
                        "Weight %": a["weight_pct"],
                        "Amount (₹)": a["allocated_amount"],
                        "Risk Label": a["asset_risk_label"],
                        "Ann. Vol %": a["annual_volatility_pct"],
                    }
                    for a in port["allocations"]
                ],
                use_container_width=True,
                hide_index=True,
            )

        with st.expander("Detailed Per-Stock Selection Rationales"):
            for a in port["allocations"]:
                st.markdown(f"**{a['display_symbol']} ({a['sector']}) — {a['weight_pct']}%:** {a['rationale']}")

        render_disclaimer_banner(port["disclaimer"], tone="warning")

    def _load_recs():
        with db_session() as db:
            return db.query(PortfolioRecommendation).order_by(PortfolioRecommendation.id.desc()).limit(8).all()

    recs, _ = safe_service_call(_load_recs)
    if recs:
        st.subheader("Recent Saved Portfolio Recommendations (Database)")
        st.dataframe(
            [
                {
                    "ID": r.id,
                    "Capital (₹)": r.capital,
                    "Risk Category": r.risk_category,
                    "Exp. Return %": r.expected_annual_return,
                    "Exp. Vol %": r.expected_volatility,
                    "Diversification": r.diversification_score,
                    "Created": r.created_at.isoformat()[:19],
                }
                for r in recs
            ],
            use_container_width=True,
            hide_index=True,
        )

    render_beginner_guide(
        what="Selects up to 10 liquid blue-chip NSE companies across sectors, scoring defensive vs growth tilt according to your risk bucket and enforcing per-stock (22%) and sector (34%) concentration caps.",
        why="Concentrating too heavily in one sector (like only Banking or only IT) leaves your portfolio vulnerable to sector downturns.",
        impact="Balances expected return against historical volatility and diversification score.",
        helps="Gives you a clear, beginner-friendly blueprint showing how much goes into each sector and why.",
        limits="Educational planning model only—not personalized SEBI-registered financial advice.",
    )


if __name__ == "__main__":
    render()
