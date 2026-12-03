from __future__ import annotations

import streamlit as st

from app.core.config import get_settings
from app.db.session import get_db_diagnostics
from app.services.auth_service import update_user_preferences_service
from ui.runtime import (
    cached_instruments,
    clear_authenticated_session,
    db_session,
    get_active_user,
    get_market_status_badge,
    trigger_market_refresh,
)
from ui.theme import render_badge


def render_sidebar_controls() -> None:
    st.sidebar.markdown("---")
    st.sidebar.subheader("Market & Analysis Controls")

    exch_options = ["All", "NSE", "BSE"]
    curr_exch = st.session_state.get("preferred_exchange", "All")
    if curr_exch not in exch_options:
        curr_exch = "All"
    exch = st.sidebar.selectbox("Exchange Filter", exch_options, index=exch_options.index(curr_exch))
    st.session_state["preferred_exchange"] = exch

    instruments = []
    try:
        instruments = cached_instruments(exchange=exch)
    except Exception:
        instruments = []

    equity_syms = [i["symbol"] for i in instruments if i.get("segment") == "EQUITY"]
    if not equity_syms:
        equity_syms = [
            "RELIANCE.NS",
            "TCS.NS",
            "HDFCBANK.NS",
            "INFY.NS",
            "ICICIBANK.NS",
            "SBIN.NS",
            "BHARTIARTL.NS",
            "ITC.NS",
            "LT.NS",
            "HINDUNILVR.NS",
            "SUNPHARMA.NS",
            "BAJFINANCE.NS",
            "TATAMOTORS.NS",
        ]

    curr_sym = st.session_state.get("selected_symbol", "RELIANCE.NS")
    if curr_sym not in equity_syms:
        equity_syms = [curr_sym] + equity_syms

    label_map = {
        i["symbol"]: f"{i['display_symbol']} ({i['exchange']}) — {i['company_name']}"
        for i in instruments
    }

    selected = st.sidebar.selectbox(
        "Focus Stock",
        options=equity_syms,
        index=equity_syms.index(curr_sym),
        format_func=lambda s: label_map.get(s, s),
    )
    st.session_state["selected_symbol"] = selected

    # Quick select chips
    quick_cols = st.sidebar.columns(3)
    for idx, qsym in enumerate(["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS"]):
        if quick_cols[idx].button(qsym.replace(".NS", ""), key=f"qs_{qsym}", use_container_width=True):
            st.session_state["selected_symbol"] = qsym
            st.rerun()

    # Beginner Mode toggle
    prev_bm = bool(st.session_state.get("beginner_mode", True))
    new_bm = st.sidebar.toggle("Beginner Guide Mode", value=prev_bm)
    if new_bm != prev_bm:
        st.session_state["beginner_mode"] = new_bm
        user = get_active_user()
        if user:
            try:
                with db_session() as db:
                    pref_exch = exch if exch in ("NSE", "BSE") else "NSE"
                    update_user_preferences_service(
                        db,
                        user_id=int(user["id"]),
                        beginner_mode=new_bm,
                        preferred_exchange=pref_exch,
                    )
            except Exception:
                pass

    # Market Refresh Controls (replaces WebSocket + APScheduler cleanly)
    if st.sidebar.button("Sync Market Data", use_container_width=True):
        trigger_market_refresh()
        st.rerun()

    auto_ref = st.sidebar.toggle(
        "Auto-Refresh Dashboard (60s)",
        value=bool(st.session_state.get("auto_refresh_enabled", False)),
        help="Replaces background WebSocket stream with safe 60-second Streamlit polling on supported views.",
    )
    st.session_state["auto_refresh_enabled"] = auto_ref

    st.sidebar.markdown("---")
    user = get_active_user()
    if user:
        st.sidebar.success(f"Signed in: **{user['full_name']}** ({user['role']})")
        if st.sidebar.button("Sign Out", use_container_width=True):
            clear_authenticated_session()
            st.rerun()
    else:
        st.sidebar.info("Guest Advisory Mode — Sign in on **Settings & Account** to save personal watchlists & portfolios.")

    st.sidebar.caption("Educational & analytical decision support only. No real brokerage trades are executed.")


def render_top_status_bar() -> None:
    mkt = get_market_status_badge()
    diag = get_db_diagnostics()
    settings = get_settings()
    user = get_active_user()

    mkt_badge = (
        render_badge("NSE/BSE Open (~15m Delayed Feed)", "green")
        if mkt["is_open"]
        else render_badge("NSE/BSE Closed (Validated Historical EOD)", "amber")
    )
    db_badge = (
        render_badge("DB: PostgreSQL Connected", "green")
        if diag["backend"] == "postgresql" and diag["connected"]
        else (
            render_badge("DB: Local Dev SQLite", "amber")
            if diag["backend"] == "sqlite"
            else render_badge("DB: Unavailable", "red")
        )
    )
    focus_badge = render_badge(f"Focus: {st.session_state.get('selected_symbol', 'RELIANCE.NS')}", "blue")
    risk_badge = render_badge(f"Risk Profile: {st.session_state.get('risk_category', 'Moderate')}", "indigo")
    user_badge = render_badge(f"User: {user['full_name']}" if user else "Mode: Guest", "slate")
    env_badge = render_badge(f"Env: {settings.ENVIRONMENT}", "slate")

    st.markdown(
        f'<div style="margin-bottom:10px;">{mkt_badge}{focus_badge}{risk_badge}{db_badge}{user_badge}{env_badge}</div>',
        unsafe_allow_html=True,
    )
