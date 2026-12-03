from __future__ import annotations

import streamlit as st

from app.db.models import StressScenario
from app.services.dependency_network import NETWORK_SYMBOLS
from app.services.stress_testing import run_stress_scenario
from app.services.virtual_trading import get_virtual_portfolio_summary
from ui.charts import plot_stress_test
from ui.runtime import db_session, get_active_user_id, memoized_compute, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import format_inr, render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Counterfactual Portfolio Stress Scenarios",
        "Tests 'what-if' drawdowns across single-stock drops, sector selloffs, 2x volatility spikes, correlated selloffs, and market-wide shocks.",
        feature_num=13,
        status_text="5 Counterfactual Scenarios",
    )

    user_id = get_active_user_id()
    sym_choices = [s for s, _ in NETWORK_SYMBOLS]
    sectors = sorted({sec for _, sec in NETWORK_SYMBOLS})

    # Optional: pull virtual portfolio holdings weights
    use_vp = st.checkbox("Use current Virtual Paper Portfolio value & holdings (when available)", value=False)
    vp_weights = None
    default_port_val = 1_000_000.0
    if use_vp:
        def _get_vp():
            with db_session() as db:
                return get_virtual_portfolio_summary(db, user_id=user_id)
        vp, _ = safe_service_call(_get_vp)
        if vp and vp.get("holdings"):
            inv_val = sum(h["market_value"] for h in vp["holdings"])
            if inv_val > 0:
                default_port_val = float(inv_val)
                vp_weights = {h["symbol"]: h["market_value"] / inv_val for h in vp["holdings"]}
                st.info(f"Loaded {len(vp_weights)} holdings from Virtual Paper Portfolio (Invested Value {format_inr(inv_val, 0)}).")
        else:
            st.warning("Virtual Portfolio currently has no equity holdings; using equal-weighted network baseline.")

    c1, c2, c3 = st.columns(3)
    with c1:
        scenario_type = st.selectbox(
            "Stress Scenario Type",
            options=[
                "single_stock_drop",
                "sector_decline",
                "volatility_spike",
                "correlated_selloff",
                "market_wide_stress",
            ],
            format_func=lambda x: {
                "single_stock_drop": "Single Stock Drop (with Network Spillover)",
                "sector_decline": "Sector-Wide Decline",
                "volatility_spike": "Volatility Spike (2x VIX Stress)",
                "correlated_selloff": "Correlated Institutional Selloff",
                "market_wide_stress": "Market-Wide Stress Event",
            }[x],
        )
    with c2:
        portfolio_value = st.number_input("Portfolio Value (₹)", min_value=10000.0, max_value=1_000_000_000.0, value=default_port_val, step=50000.0)
    with c3:
        shock_mag = st.slider("Shock Magnitude (%)", min_value=-50.0, max_value=10.0, value=-12.0, step=1.0)

    c4, c5, c6 = st.columns([1.2, 1.2, 1.0])
    with c4:
        target_symbol = st.selectbox("Target Stock (for Single-Stock Scenario)", options=sym_choices, index=sym_choices.index("HDFCBANK.NS") if "HDFCBANK.NS" in sym_choices else 0)
    with c5:
        target_sector = st.selectbox("Target Sector (for Sector Decline)", options=sectors, index=sectors.index("Banking") if "Banking" in sectors else 0)
    with c6:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("Run Counterfactual Stress Test", type="primary", use_container_width=True)

    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    def _compute():
        with db_session() as db:
            return run_stress_scenario(
                db,
                scenario_type=scenario_type,
                portfolio_value=float(portfolio_value),
                target_symbol=target_symbol,
                target_sector=target_sector,
                shock_magnitude_pct=float(shock_mag),
                holdings_weights=vp_weights,
            )

    res, err = memoized_compute(
        "page_stress",
        (scenario_type, float(portfolio_value), target_symbol, target_sector, float(shock_mag), tuple(sorted((vp_weights or {}).items())), nonce),
        _compute,
        force=run_btn,
    )

    if err:
        st.error(f"Stress test failed: {err}")
        return

    if res:
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Portfolio Before", format_inr(res["portfolio_before"], 0))
        with k2:
            render_kpi_card("Estimated After", format_inr(res["portfolio_after"], 0))
        with k3:
            render_kpi_card("Estimated P&L Impact", format_inr(res["estimated_loss"], 0), delta=f"{res['estimated_loss_pct']:+.2f}%", tone="negative" if res["estimated_loss"] < 0 else "positive")
        with k4:
            render_kpi_card("Scenario", res["scenario_name"])

        st.success(res["beginner_explanation"])
        st.caption(f"Assumptions: {res['assumptions']}")

        st.plotly_chart(plot_stress_test(res["all_assets"]), use_container_width=True)

        c_top, c_all = st.columns([1, 1.3])
        with c_top:
            st.subheader("Top 5 Most Affected Holdings")
            st.dataframe(res["most_affected_assets"], use_container_width=True, hide_index=True)
        with c_all:
            st.subheader("Full Asset Impact Breakdown")
            st.dataframe(res["all_assets"], use_container_width=True, hide_index=True)

    def _load_hist():
        with db_session() as db:
            return db.query(StressScenario).order_by(StressScenario.id.desc()).limit(8).all()

    hist_rows, _ = safe_service_call(_load_hist)
    if hist_rows:
        with st.expander("Persisted Stress Scenario History (Database)"):
            st.dataframe(
                [
                    {
                        "ID": r.id,
                        "Scenario": r.scenario_name,
                        "Before (₹)": r.portfolio_before,
                        "After (₹)": r.portfolio_after,
                        "Est. Loss (₹)": r.estimated_loss,
                        "Est. Loss %": r.estimated_loss_pct,
                        "Created": r.created_at.isoformat()[:19],
                    }
                    for r in hist_rows
                ],
                use_container_width=True,
                hide_index=True,
            )

    render_beginner_guide(
        what="Runs structured 'what-if' crash scenarios to quantify how much rupee loss a portfolio might suffer under severe market conditions.",
        why="Seeing potential rupee losses ahead of time helps you verify whether your portfolio fits your emotional and financial risk limit.",
        impact="Breaks down losses stock-by-stock so you see which holdings drive tail risk.",
        helps="Prepare calmly before market storms rather than panicking during one.",
        limits="Counterfactual assumptions simplify extreme tail events and liquidity gaps.",
    )


if __name__ == "__main__":
    render()
