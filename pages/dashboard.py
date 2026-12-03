from __future__ import annotations

import streamlit as st

from app.db.models import (
    ActionRankingResult,
    BehavioralSimulation,
    ConformalInterval,
    EdgeWeightHistory,
    GraphArbitrationResult,
    PortfolioRecommendation,
    PropagationDelayEstimate,
)
from app.services.forecasting import generate_forecast
from app.services.governance_service import get_feature_status_matrix
from app.services.market_regime import detect_market_regime
from app.services.news_sentiment import analyze_stock_news
from app.services.regime_controls import evaluate_regime_controls
from app.services.technical_indicators import analyze_technical_indicators
from app.services.virtual_trading import get_virtual_portfolio_summary
from ui.charts import plot_forecast_models, plot_price_history
from ui.runtime import (
    cached_history,
    cached_market_overview,
    cached_quote,
    db_session,
    get_active_user_id,
    memoized_compute,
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


def _render_live_ticker_block() -> None:
    nonce = int(st.session_state.get("market_refresh_nonce", 0))
    overview, ov_err = safe_service_call(cached_market_overview, nonce)
    sym = st.session_state.get("selected_symbol", "RELIANCE.NS")
    quote, q_err = safe_service_call(cached_quote, sym, nonce)

    if ov_err:
        st.error(f"Market overview unavailable: {ov_err}")
        return

    mkt = overview["market_status"]
    st.info(f"**Market Status:** {mkt['message']}")

    bms = {b.get("symbol"): b for b in overview.get("benchmarks", []) if "symbol" in b}
    nifty = bms.get("^NSEI", {})
    sensex = bms.get("^BSESN", {})

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        n_chg = nifty.get("change_pct")
        render_kpi_card(
            "NIFTY 50 (^NSEI)",
            f"{nifty.get('price', '—'):,.2f}" if isinstance(nifty.get("price"), (int, float)) else "Unavailable",
            delta=f"{n_chg:+.2f}% ({nifty.get('data_mode', 'hist')})" if n_chg is not None else nifty.get("error", ""),
            tone="positive" if (n_chg or 0) >= 0 else "negative",
            subtext=str(nifty.get("freshness_label", ""))[:42],
        )
    with c2:
        s_chg = sensex.get("change_pct")
        render_kpi_card(
            "SENSEX (^BSESN)",
            f"{sensex.get('price', '—'):,.2f}" if isinstance(sensex.get("price"), (int, float)) else "Unavailable",
            delta=f"{s_chg:+.2f}% ({sensex.get('data_mode', 'hist')})" if s_chg is not None else sensex.get("error", ""),
            tone="positive" if (s_chg or 0) >= 0 else "negative",
            subtext=str(sensex.get("freshness_label", ""))[:42],
        )
    with c3:
        if q_err or not quote:
            render_kpi_card(f"Selected: {sym}", "Unavailable", delta=q_err or "Error", tone="negative")
        else:
            q_chg = quote.get("change_pct", 0.0)
            render_kpi_card(
                f"{quote.get('display_symbol', sym)} ({quote.get('exchange', 'NSE')})",
                format_inr(quote.get("price")),
                delta=f"{q_chg:+.2f}% vs prev close",
                tone="positive" if q_chg >= 0 else "negative",
                subtext=f"{quote.get('sector', '')} • {quote.get('data_timestamp', '')[:10]}",
            )
    with c4:
        mode_lbl = "Delayed (~15m)" if mkt["is_open"] else "Historical Close"
        render_kpi_card(
            "Market Feed Status",
            "OPEN" if mkt["is_open"] else "CLOSED",
            delta=mode_lbl,
            tone="positive" if mkt["is_open"] else "neutral",
            subtext="IST 09:15–15:30 Mon–Fri (Never simulated)",
        )


def render() -> None:
    render_top_status_bar()
    render_page_header(
        "LiquidQuant AI — Executive Intelligence Dashboard",
        "Unified NSE/BSE market surveillance, 4-model ML ensemble forecasting, news sentiment, portfolio risk, and Priority Engines 17–22.",
        status_text="All 22 Features Integrated",
    )

    sym = st.session_state.get("selected_symbol", "RELIANCE.NS")
    nonce = int(st.session_state.get("market_refresh_nonce", 0))
    user_id = get_active_user_id()

    # Optional fragment auto-refresh every 60s when toggled on (Phase 8 WebSocket replacement)
    if st.session_state.get("auto_refresh_enabled", False):
        @st.fragment(run_every="60s")
        def _auto_ticker():
            _render_live_ticker_block()

        _auto_ticker()
    else:
        _render_live_ticker_block()

    st.markdown("")
    ctrl_col1, ctrl_col2 = st.columns([4, 1])
    with ctrl_col2:
        if st.button("Refresh Dashboard Analytics", use_container_width=True):
            trigger_market_refresh()
            st.rerun()

    # Load analytical summaries from real services
    def _load_regime():
        with db_session() as db:
            reg = detect_market_regime(db, "^NSEI")
            ctrl = evaluate_regime_controls(db, "^NSEI", regime_info=reg)
            return {"regime": reg, "controls": ctrl}

    def _load_forecast():
        with db_session() as db:
            return generate_forecast(db, sym, horizon_days=5)

    def _load_news():
        with db_session() as db:
            return analyze_stock_news(db, sym, limit=6)

    def _load_indicators():
        with db_session() as db:
            return analyze_technical_indicators(db, sym)

    reg_bundle, reg_err = memoized_compute("dash_regime", ("^NSEI", nonce), _load_regime)
    fc_data, fc_err = memoized_compute("dash_forecast", (sym, 5, nonce), _load_forecast)
    news_data, news_err = memoized_compute("dash_news", (sym, nonce), _load_news)
    ind_data, ind_err = memoized_compute("dash_indicators", (sym, nonce), _load_indicators)

    def _load_portfolio_and_priority():
        with db_session() as db:
            vp = get_virtual_portfolio_summary(db, user_id=user_id)
            latest_rec = db.query(PortfolioRecommendation).order_by(PortfolioRecommendation.id.desc()).first()
            p17 = db.query(EdgeWeightHistory).order_by(EdgeWeightHistory.id.desc()).first()
            p18 = db.query(ConformalInterval).order_by(ConformalInterval.id.desc()).first()
            p19 = db.query(BehavioralSimulation).order_by(BehavioralSimulation.id.desc()).first()
            p20 = db.query(PropagationDelayEstimate).order_by(PropagationDelayEstimate.id.desc()).first()
            p21 = db.query(GraphArbitrationResult).order_by(GraphArbitrationResult.id.desc()).first()
            p22 = db.query(ActionRankingResult).order_by(ActionRankingResult.id.desc()).first()
            return {
                "virtual": vp,
                "latest_rec": {
                    "risk_category": latest_rec.risk_category,
                    "expected_volatility": latest_rec.expected_volatility,
                    "expected_annual_return": latest_rec.expected_annual_return,
                    "diversification_score": latest_rec.diversification_score,
                }
                if latest_rec
                else None,
                "priority": {
                    "17": f"Graph v{p17.graph_version} ({p17.source_symbol.replace('.NS','')}→{p17.target_symbol.replace('.NS','')}: {p17.updated_weight})"
                    if p17
                    else "Ready to run on Page 17",
                    "18": f"{p18.symbol.replace('.NS','')} Gate: {p18.gate_status} ({p18.lower_loss_pct}% to {p18.upper_loss_pct}%)"
                    if p18
                    else "Ready to calibrate on Page 18",
                    "19": f"{p19.risk_category}: Stress {p19.simulated_stress_score}/100 (Thresh {p19.capitulation_threshold})"
                    if p19
                    else "Ready to simulate on Page 19",
                    "20": f"{p20.source_symbol.replace('.NS','')}→{p20.target_symbol.replace('.NS','')} ({p20.regime_context})"
                    if p20
                    else "Ready to estimate on Page 20",
                    "21": f"{p21.target_symbol.replace('.NS','')}: {p21.selected_decision} ({p21.arbitrated_risk_score}/100)"
                    if p21
                    else "Ready to arbitrate on Page 21",
                    "22": f"{p22.target_symbol.replace('.NS','')}: #1 {p22.recommended_action}"
                    if p22
                    else "Ready to rank on Page 22",
                },
            }

    db_bundle, db_err = safe_service_call(_load_portfolio_and_priority)

    # Row 2: Regime, Sentiment, Prediction Summary, Portfolio Value & Risk
    r1, r2, r3, r4 = st.columns(4)
    with r1:
        if reg_bundle:
            reg = reg_bundle["regime"]
            render_kpi_card(
                "Market Regime (GMM)",
                reg["regime_label"],
                delta=f"Conf {reg['confidence_pct']}% • {reg['volatility_state']}",
                tone="positive" if reg["regime_label"] in ("Bullish", "Low Volatility") else ("negative" if reg["regime_label"] in ("Bearish", "Stress") else "neutral"),
                subtext=reg["beginner_label"],
            )
        else:
            render_kpi_card("Market Regime", "Unavailable", delta=reg_err or "", tone="negative")
    with r2:
        if news_data:
            sc = news_data["weighted_score"]
            render_kpi_card(
                f"News Sentiment ({sym.replace('.NS','')})",
                news_data["overall_sentiment"].upper(),
                delta=f"Score {sc:+.3f} ({news_data['article_count']} articles)",
                tone="positive" if sc >= 0.12 else ("negative" if sc <= -0.12 else "neutral"),
                subtext=f"Deduplicated: {news_data['duplicates_filtered']} filtered",
            )
        else:
            render_kpi_card("News Sentiment", "Unavailable", delta=news_err or "", tone="negative")
    with r3:
        if fc_data:
            ret_pct = fc_data["ensemble_return_pct"]
            render_kpi_card(
                f"5D AI Forecast ({fc_data['display_symbol']})",
                format_inr(fc_data["ensemble_predicted_price"]),
                delta=f"{ret_pct:+.2f}% • Conf {fc_data['confidence_score']}%",
                tone="positive" if ret_pct >= 0 else "negative",
                subtext=f"90% Band: {format_inr(fc_data['prediction_band']['lower_bound'])}–{format_inr(fc_data['prediction_band']['upper_bound'])}",
            )
        else:
            render_kpi_card("AI Forecast", "Unavailable", delta=fc_err or "", tone="negative")
    with r4:
        if db_bundle:
            vp = db_bundle["virtual"]
            rec = db_bundle["latest_rec"]
            risk_txt = (
                f"Plan Vol {rec['expected_volatility']}% ({rec['risk_category']})"
                if rec
                else f"Active Profile: {st.session_state.get('risk_category', 'Moderate')}"
            )
            render_kpi_card(
                "Virtual Portfolio Value",
                format_inr(vp["total_portfolio_value"], decimals=0),
                delta=f"P&L {format_inr(vp['total_pnl'], 0)} ({vp['total_return_pct']:+.2f}%)",
                tone="positive" if vp["total_pnl"] >= 0 else "negative",
                subtext=risk_txt,
            )
        else:
            render_kpi_card("Portfolio", "Unavailable", delta=db_err or "", tone="negative")

    st.markdown("---")

    # Row 3: Price Chart & 4-Model Ensemble Chart
    ch1, ch2 = st.columns([1.2, 1.0])
    with ch1:
        hist, hist_err = safe_service_call(cached_history, sym, "6mo", nonce)
        if hist and hist.get("bars"):
            st.plotly_chart(plot_price_history(hist["bars"][-90:], sym, chart_mode="Candlestick"), use_container_width=True)
        elif hist_err:
            st.warning(f"Chart unavailable: {hist_err}")
    with ch2:
        if fc_data:
            st.plotly_chart(plot_forecast_models(fc_data), use_container_width=True)
        elif fc_err:
            st.warning(f"Forecast chart unavailable: {fc_err}")

    # Row 4: Technical Indicators Summary, Risk Alerts, Recent News
    col_ta, col_risk, col_news = st.columns(3)
    with col_ta:
        st.subheader("Technical Indicators Snapshot")
        if ind_data:
            inds = ind_data["indicators"]
            summ = ind_data["summary"]
            st.markdown(
                f"{render_badge(summ['trend_signal'], 'blue')} {render_badge('RSI ' + str(round(inds['rsi_14'], 1)), 'indigo')}",
                unsafe_allow_html=True,
            )
            st.write(summ["beginner_summary"])
            st.dataframe(
                [
                    {"Indicator": "SMA 20 / 50", "Value": f"{inds['sma_20']} / {inds['sma_50']}"},
                    {"Indicator": "RSI (14)", "Value": f"{inds['rsi_14']:.2f}"},
                    {"Indicator": "MACD / Signal", "Value": f"{inds['macd']:.2f} / {inds['macd_signal']:.2f}"},
                    {"Indicator": "Support / Resist", "Value": f"₹{inds['support_level']} / ₹{inds['resistance_level']}"},
                    {"Indicator": "ATR-14 / VWAP-20", "Value": f"₹{inds['atr_14']} / ₹{inds['vwap_20']}"},
                ],
                use_container_width=True,
                hide_index=True,
            )
        elif ind_err:
            st.warning(ind_err)

    with col_risk:
        st.subheader("Risk Alerts & Regime Controls")
        if reg_bundle:
            ctrl = reg_bundle["controls"]
            lim = ctrl["risk_limits"]
            st.markdown(
                f"**Max Single Stock:** {lim['max_single_position_pct']}% | **Max Equity Exposure:** {lim['max_equity_exposure_pct']}% | **Risk Multiplier:** {lim['regime_risk_multiplier']}x"
            )
            for strat in ctrl["unsuitable_strategies"]:
                st.warning(f"Unsuitable in {ctrl['regime_label']}: {strat}")
            st.caption(ctrl["explanation"])
        elif reg_err:
            st.warning(reg_err)

    with col_news:
        st.subheader("Recent Stock News")
        if news_data and news_data.get("articles"):
            for art in news_data["articles"][:4]:
                tone = "green" if art["sentiment_label"] == "positive" else ("red" if art["sentiment_label"] == "negative" else "slate")
                st.markdown(
                    f"{render_badge(art['sentiment_label'].upper(), tone)} **{art['title']}**  \n"
                    f"<span style='font-size:0.78rem;color:#94a3b8;'>{art['source']} • {art['published_at'][:10]} • Score {art['sentiment_score']:+.2f}</span>",
                    unsafe_allow_html=True,
                )
        else:
            st.info(news_data.get("explanation") if news_data else (news_err or "No recent headlines available."))

    st.markdown("---")

    # Row 5: Priority Engines (17-22) Live Status
    st.subheader("Priority Engines (17–22) — Latest Database Status")
    if db_bundle:
        p_map = db_bundle["priority"]
        p_titles = {
            "17": "17. Error-Attributed Edge Re-Weighting",
            "18": "18. Conformal Shock-Loss Bands & Gates",
            "19": "19. Behavioral Reaction & Capitulation",
            "20": "20. Learned Propagation-Delay Windows",
            "21": "21. Multi-Layer Graph Arbitration",
            "22": "22. Action Ranking with Friction",
        }
        pc1, pc2, pc3 = st.columns(3)
        for idx, k in enumerate(["17", "18", "19", "20", "21", "22"]):
            target_col = [pc1, pc2, pc3][idx % 3]
            with target_col:
                render_kpi_card(p_titles[k], p_map[k], tone="neutral")

    st.markdown("---")

    # Row 6: Full 22-Feature Status Matrix
    st.subheader("All 22 Implemented Features — Live Operational Matrix")
    matrix = get_feature_status_matrix()
    st.caption(f"Active Database Backend: **{matrix['database_backend']}** | Connected: **{matrix['database_connected']}** | Total Features: **{matrix['total_features']}**")
    st.dataframe(
        [
            {
                "Feature #": f"#{f['id']}",
                "Feature Name": f["name"],
                "Tier": "Priority (17–22)" if f["status"] == "priority" else "Core (1–16)",
                "Underlying Engine": f["engine"],
                "Status": "Operational",
            }
            for f in matrix["features"]
        ],
        use_container_width=True,
        hide_index=True,
    )

    render_beginner_guide(
        what="Your central command center combining real NSE/BSE prices, AI directional forecasts, news sentiment, technical indicators, portfolio value, and safety alerts.",
        why="Seeing price, news, and risk together keeps you from reacting blindly to a single headline or chart spike.",
        impact="Every card connects directly to live Python analytical engines and PostgreSQL/SQLite persistence.",
        helps="Use the sidebar to switch your Focus Stock and navigate into any of the 22 specialized feature workspaces.",
        limits="Delayed feeds (~15m) or historical EOD prices apply outside exchange hours; all predictions and paper trades are educational decision aids.",
    )


if __name__ == "__main__":
    render()
