from __future__ import annotations

import streamlit as st

from app.services.virtual_trading import (
    execute_virtual_order,
    get_virtual_portfolio_summary,
    reset_virtual_portfolio,
)
from ui.charts import plot_virtual_holdings
from ui.runtime import cached_instruments, db_session, get_active_user_id, safe_service_call
from ui.sidebar import render_top_status_bar
from ui.theme import format_inr, render_beginner_guide, render_kpi_card, render_page_header


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "Virtual-Capital Market Simulation (Paper Trading)",
        "Practice buying and selling NSE/BSE stocks with simulated virtual capital persisted in the database — zero real money or brokerage execution.",
        feature_num=8,
        status_text="Simulation Only",
    )

    user_id = get_active_user_id()
    sym_default = st.session_state.get("selected_symbol", "RELIANCE.NS")
    instruments = cached_instruments()
    eq_syms = [i["symbol"] for i in instruments if i.get("segment") == "EQUITY"] or [sym_default]
    if sym_default not in eq_syms:
        eq_syms = [sym_default] + eq_syms

    def _load_vp():
        with db_session() as db:
            return get_virtual_portfolio_summary(db, user_id=user_id)

    vp, vp_err = safe_service_call(_load_vp)
    if vp_err:
        st.error(f"Could not load virtual portfolio: {vp_err}")
        return

    if vp:
        st.info(f"**{vp['simulation_notice']}** (Portfolio ID #{vp['portfolio_id']})")

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Total Portfolio Value", format_inr(vp["total_portfolio_value"]), delta=f"{vp['total_return_pct']:+.2f}% total", tone="positive" if vp["total_pnl"] >= 0 else "negative")
        with k2:
            render_kpi_card("Available Virtual Cash", format_inr(vp["cash_balance"]), subtext=f"Initial: {format_inr(vp['initial_capital'], 0)}")
        with k3:
            render_kpi_card("Unrealized P&L", format_inr(vp["unrealized_pnl"]), delta=f"Invested: {format_inr(vp['invested_market_value'], 0)}", tone="positive" if vp["unrealized_pnl"] >= 0 else "negative")
        with k4:
            render_kpi_card("Realized P&L", format_inr(vp["realized_pnl"]), delta=f"Net P&L: {format_inr(vp['total_pnl'])}", tone="positive" if vp["realized_pnl"] >= 0 else "negative")

    st.markdown("---")

    # Order execution & Reset controls
    col_order, col_chart = st.columns([1.1, 1.0])
    with col_order:
        st.subheader("Execute Simulated Trade")
        with st.form("virtual_order_form"):
            trade_sym = st.selectbox("Stock Symbol", options=eq_syms, index=eq_syms.index(sym_default))
            c_side, c_qty = st.columns(2)
            with c_side:
                side = st.selectbox("Order Side", options=["BUY", "SELL"])
            with c_qty:
                qty = st.number_input("Quantity (Shares)", min_value=1.0, max_value=1_000_000.0, value=10.0, step=1.0)
            exec_btn = st.form_submit_button("Execute Paper Order", type="primary", use_container_width=True)

        if exec_btn:
            def _exec():
                with db_session() as db:
                    return execute_virtual_order(
                        db,
                        symbol=trade_sym,
                        side=side,
                        quantity=float(qty),
                        user_id=user_id,
                    )

            updated_vp, order_err = safe_service_call(_exec)
            if order_err:
                st.error(f"Order rejected: {order_err}")
            else:
                vp = updated_vp
                st.success(f"Simulated **{side} {qty:g} {trade_sym}** persisted in database.")
                st.rerun()

        with st.expander("Reset Virtual Capital"):
            new_cap = st.number_input("Reset Starting Capital (₹)", min_value=10000.0, max_value=100_000_000.0, value=1_000_000.0, step=50000.0)
            if st.button("Reset Paper Portfolio & Clear History", use_container_width=True):
                def _reset():
                    with db_session() as db:
                        return reset_virtual_portfolio(db, initial_capital=float(new_cap), user_id=user_id)

                _, res_err = safe_service_call(_reset)
                if res_err:
                    st.error(res_err)
                else:
                    st.success(f"Virtual portfolio reset to {format_inr(new_cap, 0)}.")
                    st.rerun()

    with col_chart:
        if vp:
            st.plotly_chart(plot_virtual_holdings(vp.get("holdings", []), vp["cash_balance"]), use_container_width=True)

    if vp:
        st.subheader("Current Virtual Holdings")
        if vp["holdings"]:
            st.dataframe(
                [
                    {
                        "Symbol": h["symbol"],
                        "Qty": h["quantity"],
                        "Avg Cost (₹)": h["avg_cost"],
                        "Current Price (₹)": h["current_price"],
                        "Market Value (₹)": h["market_value"],
                        "Unrealized P&L (₹)": h["unrealized_pnl"],
                        "Return %": h["return_pct"],
                    }
                    for h in vp["holdings"]
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No open virtual holdings right now. Place a simulated BUY order above.")

        st.subheader("Simulated Transaction Ledger (Persisted in Database)")
        if vp["transactions"]:
            st.dataframe(
                [
                    {
                        "ID": t["id"],
                        "Time": t["executed_at"][:19],
                        "Side": t["side"],
                        "Symbol": t["symbol"],
                        "Qty": t["quantity"],
                        "Price (₹)": t["execution_price"],
                        "Total (₹)": t["total_value"],
                        "Realized P&L Delta (₹)": t["realized_pnl_delta"],
                        "Note": t["note"],
                    }
                    for t in vp["transactions"]
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No virtual transactions recorded yet.")

    render_beginner_guide(
        what="Lets you practice buying and selling stocks at real validated NSE/BSE prices using virtual Indian Rupees (₹).",
        why="Testing portfolio strategies with virtual capital helps you understand slippage, volatility, and position sizing before risking real money.",
        impact="All trades, average costs, realized/unrealized P&L, and audit logs persist in PostgreSQL/SQLite across sessions.",
        helps="Compare your paper trading returns against your constructed portfolio plan.",
        limits="Executes at delayed/closing prices without real brokerage order-book depth or real market execution.",
    )


if __name__ == "__main__":
    render()
