from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

st.set_page_config(
    page_title="LiquidQuant AI — NSE/BSE Investment & Risk Intelligence",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

from ui.runtime import init_session_state, initialize_application_once  # noqa: E402
from ui.sidebar import render_sidebar_controls  # noqa: E402
from ui.theme import inject_custom_css  # noqa: E402


def _build_navigation():
    return st.navigation(
        {
            "Overview": [
                st.Page("pages/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True, url_path="dashboard"),
            ],
            "Market, AI & Technicals (1–4)": [
                st.Page("pages/market_overview.py", title="Market Overview", icon=":material/candlestick_chart:", url_path="market-overview"),
                st.Page("pages/stock_prediction.py", title="Stock Prediction", icon=":material/psychology:", url_path="stock-prediction"),
                st.Page("pages/news_sentiment.py", title="News Sentiment", icon=":material/newspaper:", url_path="news-sentiment"),
                st.Page("pages/technical_indicators.py", title="Technical Indicators", icon=":material/show_chart:", url_path="technical-indicators"),
            ],
            "Portfolio & Paper Trading (5–8)": [
                st.Page("pages/risk_assessment.py", title="Risk Assessment", icon=":material/assignment_ind:", url_path="risk-assessment"),
                st.Page("pages/portfolio_construction.py", title="Portfolio Construction", icon=":material/pie_chart:", url_path="portfolio-construction"),
                st.Page("pages/portfolio_optimization.py", title="Portfolio Optimization", icon=":material/tune:", url_path="portfolio-optimization"),
                st.Page("pages/virtual_trading.py", title="Virtual Trading", icon=":material/account_balance_wallet:", url_path="virtual-trading"),
            ],
            "Graph, Regimes & Stress (9–13)": [
                st.Page("pages/dependency_network.py", title="Dependency Network", icon=":material/hub:", url_path="dependency-network"),
                st.Page("pages/market_regime.py", title="Market Regime", icon=":material/waves:", url_path="market-regime"),
                st.Page("pages/shock_propagation.py", title="Shock Propagation", icon=":material/bolt:", url_path="shock-propagation"),
                st.Page("pages/stress_testing.py", title="Stress Testing", icon=":material/warning:", url_path="stress-testing"),
            ],
            "Governance & Calibration (14–16)": [
                st.Page("pages/data_provenance.py", title="Data Provenance", icon=":material/verified:", url_path="data-provenance"),
                st.Page("pages/audit_governance.py", title="Audit and Governance", icon=":material/security:", url_path="audit-governance"),
                st.Page("pages/scenario_recalibration.py", title="Scenario Recalibration", icon=":material/autorenew:", url_path="scenario-recalibration"),
            ],
            "Priority Engines (17–22)": [
                st.Page("pages/edge_reweighting.py", title="Error-Attributed Edge Re-Weighting", icon=":material/device_hub:", url_path="edge-reweighting"),
                st.Page("pages/conformal_shock.py", title="Conformal Shock Analysis", icon=":material/shield:", url_path="conformal-shock"),
                st.Page("pages/behavioral_simulation.py", title="Behavioral Simulation", icon=":material/sentiment_stressed:", url_path="behavioral-simulation"),
                st.Page("pages/propagation_delay.py", title="Propagation Delay", icon=":material/schedule:", url_path="propagation-delay"),
                st.Page("pages/graph_arbitration.py", title="Graph Arbitration", icon=":material/gavel:", url_path="graph-arbitration"),
                st.Page("pages/action_ranking.py", title="Action Ranking", icon=":material/leaderboard:", url_path="action-ranking"),
            ],
            "Account & System": [
                st.Page("pages/settings_account.py", title="Settings and Account", icon=":material/settings:", url_path="settings-account"),
            ],
        },
        position="sidebar",
    )


def main() -> None:
    inject_custom_css()
    init_session_state()

    st.sidebar.markdown("## LiquidQuant AI")
    st.sidebar.caption("NSE / BSE Quantitative Planner")

    startup = initialize_application_once()
    pg = _build_navigation()

    if not startup["ready"]:
        st.error(f"Database Initialization Notice: {startup['error']}")
        if pg.url_path != "settings-account":
            st.warning(
                "Please configure `DATABASE_URL` in Streamlit Secrets (or local `.env`), ensure PostgreSQL is reachable, "
                "and run initial Alembic migrations (`python scripts/init_db.py`) or open **Settings and Account**."
            )
            import pages.settings_account as settings_account
            render_sidebar_controls()
            settings_account.render()
            return

    render_sidebar_controls()
    pg.run()


if __name__ == "__main__":
    main()
