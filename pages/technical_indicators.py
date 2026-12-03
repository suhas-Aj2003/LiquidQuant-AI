from __future__ import annotations

import streamlit as st

from app.services.technical_indicators import analyze_technical_indicators
from ui.charts import plot_technical_indicators
from ui.runtime import db_session, memoized_compute
from ui.sidebar import render_top_status_bar
from ui.theme import format_inr, render_badge, render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Technical Indicator Feature Engineering",
        "Computes leakage-free SMA, EMA, Wilder RSI-14, MACD, Bollinger Bands, ATR-14, OBV, 20-day VWAP, and Support/Resistance bounds.",
        feature_num=4,
        status_text="TA Engine Active",
    )

    sym = st.session_state.get("selected_symbol", "RELIANCE.NS")
    nonce = int(st.session_state.get("market_refresh_nonce", 0))

    run_btn = st.button("Recompute Technical Indicators", type="primary")

    def _compute():
        with db_session() as db:
            return analyze_technical_indicators(db, sym)

    ta, err = memoized_compute("page_ta", (sym, nonce), _compute, force=run_btn)
    if err:
        st.error(f"Technical indicator calculation failed for `{sym}`: {err}")
        return

    if ta:
        inds = ta["indicators"]
        summ = ta["summary"]

        st.markdown(
            f"{render_badge('Trend: ' + summ['trend_signal'], 'blue')}"
            f"{render_badge('RSI: ' + summ['rsi_signal'].split(' ')[0], 'indigo')}"
            f"{render_badge('MACD: ' + summ['macd_signal_text'], 'green' if inds['macd'] > inds['macd_signal'] else 'amber')}",
            unsafe_allow_html=True,
        )
        st.info(summ["beginner_summary"])

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Current Close", format_inr(ta["current_price"]), subtext=f"Mode: {ta['data_mode']}")
        with k2:
            render_kpi_card("Wilder RSI (14)", f"{inds['rsi_14']:.2f}", subtext=summ["rsi_signal"])
        with k3:
            render_kpi_card("SMA 20 / SMA 50", f"{inds['sma_20']} / {inds['sma_50']}", subtext=summ["trend_signal"])
        with k4:
            render_kpi_card(
                "Support / Resistance (20D)",
                f"{format_inr(inds['support_level'], 1)} / {format_inr(inds['resistance_level'], 1)}",
                subtext=summ["volatility_note"],
            )

        k5, k6, k7, k8 = st.columns(4)
        with k5:
            render_kpi_card("EMA 12 / EMA 26", f"{inds['ema_12']} / {inds['ema_26']}")
        with k6:
            render_kpi_card("MACD / Signal / Hist", f"{inds['macd']:.2f} / {inds['macd_signal']:.2f}", delta=f"Hist {inds['macd_hist']:+.2f}", tone="positive" if (inds["macd_hist"] or 0) >= 0 else "negative")
        with k7:
            render_kpi_card("ATR-14 / 10D Mom%", f"{format_inr(inds['atr_14'])} / {inds['momentum_10']:+.2f}%")
        with k8:
            render_kpi_card("20D VWAP / OBV", f"{format_inr(inds['vwap_20'])}", subtext=f"OBV: {inds['obv']:,.0f}" if inds.get("obv") is not None else "")

        st.plotly_chart(plot_technical_indicators(ta["series"], sym), use_container_width=True)

        with st.expander("View Indicator Time Series (Latest 30 Days)"):
            st.dataframe(list(reversed(ta["series"][-30:])), use_container_width=True, hide_index=True)

    render_beginner_guide(
        what="Calculates 8 core indicator families directly from validated historical OHLCV bars (and feeds Feature #2 ML models).",
        why="Separates long-term trend (SMA/EMA), overbought/oversold momentum (RSI/MACD), volatility bands (Bollinger/ATR), and volume confirmation (OBV/VWAP).",
        impact="Support and resistance highlight recent 20-day price floors and ceilings.",
        helps="Avoid buying into exhausted spikes or fighting strong downtrends.",
        limits="Technical indicators summarize past prices and lag unexpected news shocks.",
    )


if __name__ == "__main__":
    render()
