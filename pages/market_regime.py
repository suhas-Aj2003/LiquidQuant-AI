from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.db.models import MarketRegime
from app.services.market_regime import detect_market_regime
from app.services.regime_controls import evaluate_regime_controls
from ui.runtime import db_session, memoized_compute, safe_service_call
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
        "Market-Regime Detection & Regime-Conditioned Risk Controls",
        "Combines 3-state Gaussian Mixture Modeling (GMM) with trend/volatility thresholds (Feature #10) and maps regimes to exposure limits & action multipliers (Feature #11).",
        feature_num=10,
        status_text="GMM Classifier + Policy Controls (#10 & #11)",
    )

    c1, c2 = st.columns([2, 1])
    with c1:
        benchmark = st.selectbox(
            "Benchmark Index",
            options=["^NSEI", "^BSESN"],
            format_func=lambda x: "NIFTY 50 (^NSEI)" if x == "^NSEI" else "SENSEX (^BSESN)",
        )
    with c2:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("Detect Regime & Evaluate Controls", type="primary", use_container_width=True)

    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    def _compute():
        with db_session() as db:
            reg = detect_market_regime(db, benchmark_symbol=benchmark)
            ctrl = evaluate_regime_controls(db, benchmark_symbol=benchmark, regime_info=reg)
            return {"regime": reg, "controls": ctrl}

    res, err = memoized_compute("page_regime", (benchmark, nonce), _compute, force=run_btn)
    if err:
        st.error(f"Regime detection failed: {err}")
        return

    if res:
        reg = res["regime"]
        ctrl = res["controls"]
        inds = reg["indicators"]

        # Feature 10 Section
        st.subheader("Feature #10: GMM Market-Regime Classification")
        tone = (
            "positive"
            if reg["regime_label"] in ("Bullish", "Low Volatility")
            else ("negative" if reg["regime_label"] in ("Bearish", "Stress") else "neutral")
        )
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Detected Regime", reg["regime_label"], delta=reg["beginner_label"], tone=tone)
        with k2:
            render_kpi_card("Regime Confidence", f"{reg['confidence_pct']}%", subtext=f"Vol State: {reg['volatility_state']}")
        with k3:
            render_kpi_card("20-Day Return", f"{inds['return_20d_pct']:+.2f}%", delta=f"60D Drawdown: {inds['drawdown_60d_pct']}%", tone="positive" if inds["return_20d_pct"] >= 0 else "negative")
        with k4:
            render_kpi_card("20D Ann. Volatility", f"{inds['annualized_vol_20d_pct']}%", subtext=f"Hist. Avg Vol: {inds['historical_avg_vol_pct']}%")

        st.info(reg["explanation"])

        # Supporting indicators table
        i1, i2, i3, i4 = st.columns(4)
        with i1:
            render_kpi_card("Benchmark Close", f"{inds['benchmark_close']:,.2f}", subtext=f"Mode: {reg['data_mode']}")
        with i2:
            render_kpi_card("RSI (14)", f"{inds['rsi_14']}")
        with i3:
            render_kpi_card("SMA 20", f"{inds['sma_20']:,.2f}")
        with i4:
            render_kpi_card("SMA 50", f"{inds['sma_50']:,.2f}")

        st.markdown("---")

        # Feature 11 Section
        st.markdown(
            f"{render_badge('Feature #11', 'slate')} {render_badge('Regime-Conditioned Risk & Action Controls', 'blue')}",
            unsafe_allow_html=True,
        )
        st.subheader("Feature #11: Dynamic Risk Guardrails & Action Priority Multipliers")
        lim = ctrl["risk_limits"]
        g1, g2, g3 = st.columns(3)
        with g1:
            render_kpi_card("Max Single Stock Cap", f"{lim['max_single_position_pct']}%")
        with g2:
            render_kpi_card("Max Total Equity Exposure", f"{lim['max_equity_exposure_pct']}%")
        with g3:
            render_kpi_card("Regime Risk Multiplier", f"{lim['regime_risk_multiplier']}x")

        st.success(ctrl["explanation"])

        col_warn, col_mult = st.columns([1.0, 1.2])
        with col_warn:
            st.markdown("**Strategies Flagged as Unsuitable in Current Regime**")
            for s in ctrl["unsuitable_strategies"]:
                st.warning(s)
            render_disclaimer_banner(ctrl["automation_safety_notice"], tone="info")
        with col_mult:
            mults = ctrl["action_priority_multipliers"]
            fig = go.Figure(
                go.Bar(
                    x=[m["priority_multiplier"] for m in mults],
                    y=[m["action"] for m in mults],
                    orientation="h",
                    marker_color=["#22c55e" if m["priority_multiplier"] >= 1.1 else "#38bdf8" for m in mults],
                    text=[f"{m['priority_multiplier']:.2f}x" for m in mults],
                    textposition="outside",
                )
            )
            fig.update_layout(
                title="Regime-Adjusted Action Priority Multipliers",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.55)",
                font=dict(color="#e2e8f0"),
                height=300,
                yaxis=dict(autorange="reversed"),
                xaxis=dict(range=[0, max([m["priority_multiplier"] for m in mults] + [1.5]) * 1.2]),
                margin=dict(l=20, r=20, t=40, b=20),
            )
            st.plotly_chart(fig, use_container_width=True)

    # Recent regime detection history from DB
    def _load_hist():
        with db_session() as db:
            return db.query(MarketRegime).order_by(MarketRegime.id.desc()).limit(10).all()

    hist_rows, _ = safe_service_call(_load_hist)
    if hist_rows:
        with st.expander("Recent Detected Market Regimes (Database Log)"):
            st.dataframe(
                [
                    {
                        "ID": r.id,
                        "Benchmark": r.benchmark_symbol,
                        "Regime": r.regime_label,
                        "Vol State": r.volatility_state,
                        "Confidence %": r.confidence,
                        "Detected At": r.detected_at.isoformat()[:19],
                    }
                    for r in hist_rows
                ],
                use_container_width=True,
                hide_index=True,
            )

    render_beginner_guide(
        what="Identifies whether the overall market is Bullish, Bearish, Sideways, High Volatility, Low Volatility, or under Stress using a Gaussian Mixture Model + trend/drawdown indicators, then adjusts safe position limits automatically.",
        why="A strategy that works in a calm uptrend can cause steep losses during high-volatility stress periods.",
        impact="Caps recommended stock weights and alerts you against risky behaviors like concentrated momentum chasing during stress.",
        helps="Know when to be cautious and when normal sizing is appropriate.",
        limits="Regimes are statistical summaries of recent market behavior and can turn quickly on surprise macro events.",
    )


if __name__ == "__main__":
    render()
