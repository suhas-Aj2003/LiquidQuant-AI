from __future__ import annotations

import streamlit as st

from app.services.auth_service import (
    add_user_watchlist_symbol,
    get_user_watchlist_quotes,
    remove_user_watchlist_symbol,
)
from app.services.market_data import get_market_overview, get_stock_history_payload
from ui.charts import plot_price_history
from ui.runtime import (
    cached_instruments,
    db_session,
    get_active_user_id,
    safe_service_call,
    trigger_market_refresh,
)
from ui.sidebar import render_top_status_bar
from ui.theme import (
    format_inr,
    render_badge,
    render_beginner_guide,
    render_kpi_card,
    render_page_header,
)


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Market Overview & Validated NSE/BSE Data Pipeline",
        "Real OHLCV ingestion with duplicate timestamp removal, price validation, anomaly logging, and honest delayed/historical market status.",
        feature_num=1,
        status_text="yfinance NSE/BSE + OHLCV Validator",
    )

    user_id = get_active_user_id()
    sym = st.session_state.get("selected_symbol", "RELIANCE.NS")

    # Controls
    c_top1, c_top2, c_top3 = st.columns([2, 1, 1])
    with c_top1:
        custom_sym = st.text_input(
            "Lookup Any NSE/BSE Symbol (e.g. RELIANCE.NS, TATAMOTORS.NS, TCS.BO)",
            value=sym,
        ).strip().upper()
    with c_top2:
        period = st.selectbox("Historical Window", ["1mo", "3mo", "6mo", "1y", "2y", "5y"], index=3)
    with c_top3:
        chart_mode = st.selectbox("Chart Type", ["Candlestick", "Area"], index=0)

    b1, b2 = st.columns([1, 1])
    with b1:
        if st.button("Load / Switch Symbol", use_container_width=True) and custom_sym:
            st.session_state["selected_symbol"] = custom_sym
            sym = custom_sym
            st.rerun()
    with b2:
        force_refresh = st.button("Force Refresh from Provider", use_container_width=True)
        if force_refresh:
            trigger_market_refresh()

    # Market Overview (Benchmarks + Top Stocks)
    def _fetch_overview():
        with db_session() as db:
            return get_market_overview(db, force_refresh=force_refresh)

    overview, ov_err = safe_service_call(_fetch_overview)
    if ov_err:
        st.error(f"Could not load market overview: {ov_err}")
    elif overview:
        mkt = overview["market_status"]
        st.info(f"**Exchange Session ({mkt['ist_time'][:19]} IST):** {mkt['message']}")

        st.subheader("Benchmarks & Top NSE Movers")
        b_cols = st.columns(2)
        for idx, b in enumerate(overview.get("benchmarks", [])):
            with b_cols[idx % 2]:
                chg = b.get("change_pct")
                render_kpi_card(
                    f"{b.get('display_symbol', b['symbol'])} ({b.get('exchange', '')})",
                    f"{b.get('price', 0):,.2f}" if isinstance(b.get("price"), (int, float)) else "Unavailable",
                    delta=f"{chg:+.2f}% | {b.get('freshness_label', '')}" if chg is not None else b.get("error", ""),
                    tone="positive" if (chg or 0) >= 0 else "negative",
                    subtext=f"Source: {b.get('source', '—')}",
                )

        s_cols = st.columns(3)
        for idx, s in enumerate(overview.get("top_stocks", [])):
            with s_cols[idx % 3]:
                chg = s.get("change_pct")
                render_kpi_card(
                    f"{s.get('display_symbol', s['symbol'])}",
                    format_inr(s.get("price")),
                    delta=f"{chg:+.2f}%" if chg is not None else s.get("error", ""),
                    tone="positive" if (chg or 0) >= 0 else "negative",
                    subtext=f"H: {format_inr(s.get('day_high'))} • L: {format_inr(s.get('day_low'))}",
                )

    st.markdown("---")

    # Selected Stock History & Validation Details
    def _fetch_hist():
        with db_session() as db:
            return get_stock_history_payload(db, sym, period=period, force_refresh=force_refresh)

    hist, hist_err = safe_service_call(_fetch_hist)
    col_chart, col_side = st.columns([1.65, 1.0])

    with col_chart:
        st.subheader(f"Validated OHLCV Chart — {sym}")
        if hist_err:
            st.error(f"Could not retrieve OHLCV history for `{sym}`: {hist_err}")
        elif hist:
            bar_badge_txt = f"{hist['bar_count']} Validated Bars"
            st.markdown(
                f"{render_badge(hist['exchange'], 'blue')}"
                f"{render_badge('Mode: ' + hist['data_mode'].upper(), 'amber')}"
                f"{render_badge(bar_badge_txt, 'green')}",
                unsafe_allow_html=True,
            )
            st.caption(f"Data Source: **{hist['source']}**")
            if hist.get("provider_error"):
                st.warning(f"Provider fallback notice: {hist['provider_error']}")
            if hist.get("anomalies"):
                st.warning("OHLCV Cleaning / Anomaly Notes: " + " | ".join(hist["anomalies"]))
            else:
                st.success("OHLCV validation passed: 0 duplicate timestamps or price anomalies detected.")

            st.plotly_chart(plot_price_history(hist["bars"], sym, chart_mode=chart_mode), use_container_width=True)
            with st.expander("View Validated OHLCV Table (Latest 30 Bars)"):
                st.dataframe(list(reversed(hist["bars"][-30:])), use_container_width=True, hide_index=True)

    with col_side:
        st.subheader("Instrument Search & Watchlist")
        search_q = st.text_input("Filter Instruments by Symbol, Name, or Sector", "")
        inst_list = cached_instruments(q=search_q, exchange=st.session_state.get("preferred_exchange", "All"))
        if inst_list:
            st.dataframe(
                [
                    {
                        "Symbol": i["symbol"],
                        "Name": i["company_name"],
                        "Exchange": i["exchange"],
                        "Sector": i["sector"],
                    }
                    for i in inst_list[:15]
                ],
                use_container_width=True,
                hide_index=True,
                height=220,
            )

        wl_col1, wl_col2 = st.columns(2)
        with wl_col1:
            if st.button(f"Add {sym} to Watchlist", use_container_width=True):
                def _add():
                    with db_session() as db:
                        return add_user_watchlist_symbol(db, symbol=sym, user_id=user_id)
                _, err = safe_service_call(_add)
                if err:
                    st.error(err)
                else:
                    st.success(f"Added {sym} to watchlist.")
                    st.rerun()
        with wl_col2:
            if st.button(f"Remove {sym}", use_container_width=True):
                def _rem():
                    with db_session() as db:
                        return remove_user_watchlist_symbol(db, symbol=sym, user_id=user_id)
                _, err = safe_service_call(_rem)
                if err:
                    st.error(err)
                else:
                    st.info(f"Removed {sym}.")
                    st.rerun()

        def _load_wl():
            with db_session() as db:
                return get_user_watchlist_quotes(db, user_id=user_id)

        wl_items, wl_err = safe_service_call(_load_wl)
        st.markdown("**Watchlist Quotes**")
        if wl_err:
            st.warning(wl_err)
        elif wl_items:
            st.dataframe(
                [
                    {
                        "Symbol": w.get("display_symbol", w.get("symbol")),
                        "Price (₹)": w.get("price"),
                        "Change %": w.get("change_pct"),
                        "Mode": w.get("data_mode"),
                    }
                    for w in wl_items
                ],
                use_container_width=True,
                hide_index=True,
            )

    render_beginner_guide(
        what="Fetches real NSE/BSE OHLCV bars, removes duplicate timestamps, drops invalid rows (like High < Low), and displays whether prices are delayed or historical closing bars.",
        why="Clean input prices are essential—corrupted or duplicated bars distort technical indicators and ML predictions.",
        impact="All validated bars are saved atomically in the database with SHA-256 provenance tracking.",
        helps="Compare NIFTY 50, SENSEX, and your watchlist stocks in one validated workspace.",
        limits="Free Yahoo Finance feeds are ~15 minutes delayed during open hours (09:15–15:30 IST) and never pretend to be tick-level exchange streams.",
    )


if __name__ == "__main__":
    render()
