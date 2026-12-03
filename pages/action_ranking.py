from __future__ import annotations

import streamlit as st

from app.db.models import ActionRankingResult
from app.services.action_ranking import rank_actions_with_simulation
from ui.charts import plot_action_ranking
from ui.runtime import cached_instruments, db_session, memoized_compute, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import (
    format_inr,
    render_badge,
    render_beginner_guide,
    render_disclaimer_banner,
    render_kpi_card,
    render_page_header,
)


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Simulation-in-the-Loop Action Ranking with Friction",
        "Simulates 6 candidate portfolio decisions incorporating Indian delivery transaction costs (12 bps), liquidity-aware slippage, 4-model ML forecasts, regime multipliers, graph shock risk, and conformal gating.",
        feature_num=22,
        priority=True,
        status_text="Priority Engine #22",
    )

    instruments = cached_instruments(exchange="NSE")
    eq_syms = [i["symbol"] for i in instruments if i.get("segment") == "EQUITY"] or ["RELIANCE.NS"]
    focus = st.session_state.get("selected_symbol", "RELIANCE.NS")
    if focus not in eq_syms:
        focus = eq_syms[0]

    cats = ["Conservative", "Moderate", "Growth", "Aggressive"]
    default_cat = st.session_state.get("risk_category", "Moderate")
    if default_cat not in cats:
        default_cat = "Moderate"

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        symbol = st.selectbox("Target Stock", options=eq_syms, index=eq_syms.index(focus))
    with c2:
        position_value = st.number_input("Position Value (₹)", min_value=5000.0, max_value=500_000_000.0, value=200000.0, step=25000.0)
    with c3:
        portfolio_value = st.number_input("Total Portfolio Value (₹)", min_value=10000.0, max_value=1_000_000_000.0, value=1_000_000.0, step=50000.0)
    with c4:
        risk_category = st.selectbox("Risk Profile", options=cats, index=cats.index(default_cat))

    run_btn = st.button("Simulate & Rank All 6 Portfolio Actions", type="primary")
    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    def _compute():
        with db_session() as db:
            return rank_actions_with_simulation(
                db,
                symbol=symbol,
                position_value=float(position_value),
                portfolio_value=float(portfolio_value),
                risk_category=risk_category,
            )

    res, err = memoized_compute(
        "page_action_ranking",
        (symbol, float(position_value), float(portfolio_value), risk_category, nonce),
        _compute,
        force=run_btn,
    )

    if err:
        st.error(f"Action ranking simulation failed: {err}")
        return

    if res:
        assump = res["simulation_assumptions"]
        rankings = res["rankings"]
        top = rankings[0]

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("#1 Recommended Action", res["recommended_action"], delta=f"Utility Score {top['score']}", tone="positive")
        with k2:
            render_kpi_card("Market Regime & Gate", assump["market_regime"], delta=assump["conformal_gate"], tone="neutral")
        with k3:
            render_kpi_card("Position Weight", f"{assump['position_weight_pct']}%", subtext=f"Ann. Vol {assump['stock_annual_volatility_pct']}%")
        with k4:
            render_kpi_card("Est. Liquidity Slippage", f"{assump['estimated_slippage_bps']} bps", subtext=f"Base Tx Cost: {assump['base_transaction_cost_bps']} bps")

        st.success(res["explanation"])

        st.plotly_chart(plot_action_ranking(rankings), use_container_width=True)

        st.subheader("All 6 Simulated Action Candidates (Ranked)")
        st.dataframe(
            [
                {
                    "Rank": f"#{r['rank']}",
                    "Action": r["action"],
                    "Utility Score": r["score"],
                    "Est. Return Impact %": r["estimated_portfolio_impact_pct"],
                    "Post-Shock Risk %": r["estimated_risk_pct"],
                    "Tx Cost (₹)": r["friction_costs"]["transaction_cost_inr"],
                    "Slippage (₹)": r["friction_costs"]["slippage_inr"],
                    "Total Friction (₹)": r["friction_costs"]["total_friction_inr"],
                    "Friction %": r["friction_costs"]["friction_pct"],
                    "Rationale": r["rationale"],
                }
                for r in rankings
            ],
            use_container_width=True,
            hide_index=True,
        )

        render_disclaimer_banner(res["safety_notice"], tone="info")

    def _load_hist():
        with db_session() as db:
            return db.query(ActionRankingResult).order_by(ActionRankingResult.id.desc()).limit(10).all()

    hist_rows, _ = safe_service_call(_load_hist)
    if hist_rows:
        with st.expander("Persisted Action Ranking Simulations (Database)"):
            st.dataframe(
                [
                    {
                        "ID": r.id,
                        "Symbol": r.target_symbol,
                        "Risk Profile": r.risk_category,
                        "Regime": r.regime_label,
                        "Recommended Action": r.recommended_action,
                        "Created": r.created_at.isoformat()[:19],
                    }
                    for r in hist_rows
                ],
                use_container_width=True,
                hide_index=True,
            )

    render_beginner_guide(
        what="Tests 6 realistic portfolio choices (Hold, Reduce exposure, Increase diversification, Rebalance, Avoid additional exposure, Review a risky position) inside a simulated environment with brokerage/STT fees and slippage before ranking them.",
        why="Frequent trading incurs fees and slippage that can outweigh small portfolio adjustments.",
        impact="Integrates ML forecasts (#2), Market Regime (#10), Graph Shock (#12), and Conformal Gating (#18) into one transparent ranking.",
        helps="See the top recommended action alongside all 5 alternatives and their exact cost/risk tradeoffs.",
        limits="Analytical decision support only (`auto_trade_execution=False`)—no automated brokerage trades are ever placed.",
    )


if __name__ == "__main__":
    render()
