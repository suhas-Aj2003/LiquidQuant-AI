from __future__ import annotations

import streamlit as st

from app.services.portfolio_optimizer import DEFAULT_OPT_SYMBOLS, optimize_portfolio
from ui.charts import plot_efficient_frontier, plot_portfolio_allocations
from ui.runtime import cached_instruments, db_session, memoized_compute
from ui.sidebar import render_top_status_bar
from ui.theme import render_beginner_guide, render_disclaimer_banner, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Portfolio Optimization & Allocation (SciPy SLSQP)",
        "Solves constrained convex optimization over historical returns & covariance to maximize Sharpe Ratio, minimize volatility, or achieve Equal Risk Parity.",
        feature_num=7,
        status_text="SciPy SLSQP Optimizer",
    )

    instruments = cached_instruments(exchange="NSE")
    avail = [i["symbol"] for i in instruments if i.get("segment") == "EQUITY"]
    if not avail:
        avail = DEFAULT_OPT_SYMBOLS

    c1, c2 = st.columns([2, 1])
    with c1:
        chosen_syms = st.multiselect(
            "Select Portfolio Universe (minimum 2 stocks)",
            options=avail,
            default=[s for s in DEFAULT_OPT_SYMBOLS if s in avail] or avail[:6],
        )
    with c2:
        objective = st.selectbox(
            "Optimization Objective",
            options=["max_sharpe", "min_volatility", "risk_parity"],
            format_func=lambda x: {
                "max_sharpe": "Maximize Sharpe Ratio (Risk-Adjusted)",
                "min_volatility": "Minimize Portfolio Volatility",
                "risk_parity": "Equal Risk Parity",
            }[x],
        )

    s1, s2, s3 = st.columns([1, 1, 1])
    with s1:
        min_w = st.slider("Min Weight per Stock", min_value=0.0, max_value=0.25, value=0.05, step=0.01)
    with s2:
        max_w = st.slider("Max Weight per Stock", min_value=0.15, max_value=0.80, value=0.35, step=0.05)
    with s3:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("Optimize Allocation", type="primary", use_container_width=True)

    if len(chosen_syms) < 2:
        st.warning("Please select at least 2 stocks to optimize.")
        return

    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    def _compute():
        with db_session() as db:
            return optimize_portfolio(
                db,
                symbols=chosen_syms,
                objective=objective,
                max_weight_per_asset=float(max_w),
                min_weight_per_asset=float(min_w),
            )

    opt, err = memoized_compute(
        "page_optimize",
        (tuple(chosen_syms), objective, float(min_w), float(max_w), nonce),
        _compute,
        force=run_btn,
    )

    if err:
        st.error(f"Optimization failed: {err}")
        return

    if opt:
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Expected Annual Return", f"{opt['expected_return_pct']}%", tone="positive" if opt["expected_return_pct"] >= 0 else "negative")
        with k2:
            render_kpi_card("Expected Volatility", f"{opt['expected_volatility_pct']}%", subtext=opt["volatility_label"])
        with k3:
            render_kpi_card("Sharpe Ratio", f"{opt['sharpe_ratio']}", delta="Rf = 6.5%", tone="neutral")
        with k4:
            render_kpi_card("Avg. Pairwise Correlation", f"{opt['average_pairwise_correlation']}", subtext="Lower = better diversification")

        st.info(opt["explanation"])

        ch1, ch2 = st.columns([1.2, 1.0])
        with ch1:
            st.plotly_chart(plot_efficient_frontier(opt), use_container_width=True)
        with ch2:
            st.plotly_chart(plot_portfolio_allocations(opt["allocations"], "Optimal Weights (%)"), use_container_width=True)

        st.subheader("Optimal Asset Weights & Individual Statistics")
        st.dataframe(
            [
                {
                    "Symbol": a["symbol"],
                    "Optimal Weight (%)": a["weight_pct"],
                    "Hist. Annual Return (%)": a["annual_return_pct"],
                    "Annual Volatility (%)": a["annual_volatility_pct"],
                }
                for a in opt["allocations"]
            ],
            use_container_width=True,
            hide_index=True,
        )

        render_disclaimer_banner(opt["disclaimer"], tone="warning")

    render_beginner_guide(
        what="Uses SciPy SLSQP mathematical optimization on historical returns and correlations to find the stock mix that maximizes risk-adjusted return or minimizes fluctuation.",
        why="Combining assets that do not always move identically can lower overall risk without proportionally cutting return.",
        impact="Generates the Efficient Frontier curve showing the best achievable return for each risk level.",
        helps="Avoid guesswork when deciding how much weight to allocate across multiple stocks.",
        limits="Historical covariances and returns can shift abruptly during market stress.",
    )


if __name__ == "__main__":
    render()
