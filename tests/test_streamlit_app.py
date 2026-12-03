from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
TEST_DB_PATH = ROOT_DIR / "tests" / "test_streamlit_e2e.db"

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Configure isolated test DB before importing backend DB session
os.environ["ENVIRONMENT"] = "test"
os.environ["DEV_SQLITE_FALLBACK"] = "true"
os.environ["SQLITE_PATH"] = str(TEST_DB_PATH)
os.environ["NEWS_RSS_ENABLED"] = "false"

from streamlit.testing.v1 import AppTest  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.models import (  # noqa: E402
    ActionRankingResult,
    AuditLog,
    BehavioralSimulation,
    ConformalInterval,
    DataProvenance,
    EdgeWeightHistory,
    GraphArbitrationResult,
    HistoricalPrice,
    InvestorRiskProfile,
    PortfolioRecommendation,
    Prediction,
    PropagationDelayEstimate,
    StockInstrument,
    User,
    VirtualPortfolio,
    VirtualTransaction,
)
from app.db.session import SessionLocal, engine, reinitialize_database_engine, sanitize_db_error  # noqa: E402
from app.ml.train_models import FEATURE_COLUMNS, SEQUENCE_LENGTH  # noqa: E402
from app.services.audit_log import verify_audit_chain  # noqa: E402
from app.services.forecasting import _prepare_inference_features, generate_forecast, load_trained_models  # noqa: E402
from app.services.market_data import get_ohlcv_dataframe, seed_instruments  # noqa: E402


def _seed_ohlcv(db, symbol: str, base_price: float = 1500.0, seed: int = 1, n_days: int = 260) -> None:
    rng = np.random.default_rng(seed)
    inst = db.query(StockInstrument).filter(StockInstrument.symbol == symbol).first()
    if not inst:
        inst = StockInstrument(
            symbol=symbol,
            display_symbol=symbol.replace(".NS", ""),
            exchange="NSE",
            segment="EQUITY",
            company_name=symbol,
            sector="Test Sector",
        )
        db.add(inst)
        db.commit()
        db.refresh(inst)

    dates = pd.bdate_range(end=pd.Timestamp.now(tz="UTC").normalize(), periods=n_days)
    mkt_rng = np.random.default_rng(100)
    mkt_ret = mkt_rng.normal(0.0005, 0.011, size=n_days)
    stock_ret = 0.65 * mkt_ret + rng.normal(0.0002, 0.009, size=n_days)
    if seed != 1:
        stock_ret[1:] += 0.25 * mkt_ret[:-1]

    prices = base_price * np.cumprod(1.0 + stock_ret)
    now_utc = pd.Timestamp.now(tz="UTC").to_pydatetime()
    for dt, px in zip(dates, prices):
        o = round(float(px * (1.0 + rng.normal(0, 0.003))), 2)
        c = round(float(px), 2)
        h = round(max(o, c) * 1.012, 2)
        l = round(min(o, c) * 0.988, 2)
        vol = float(rng.integers(500_000, 3_500_000))
        db.add(
            HistoricalPrice(
                instrument_id=inst.id,
                bar_timestamp=dt.to_pydatetime(),
                timeframe="1d",
                open=o,
                high=h,
                low=l,
                close=c,
                volume=vol,
                source_name="Streamlit Test Fixture",
                data_mode="historical",
                retrieved_at=now_utc,
            )
        )
    db.commit()


@pytest.fixture(scope="module", autouse=True)
def isolated_test_database():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    reinitialize_database_engine()
    from app.db.session import engine as active_eng

    Base.metadata.create_all(bind=active_eng)
    db = SessionLocal()
    seed_instruments(db)
    test_syms = [
        "^NSEI",
        "^BSESN",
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
    ]
    for idx, sym in enumerate(test_syms, start=1):
        _seed_ohlcv(db, sym, base_price=1200.0 + idx * 140.0, seed=idx)
    db.close()

    yield

    from app.db.session import engine as cur_eng

    if cur_eng is not None:
        cur_eng.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


ALL_23_PAGES = [
    "pages/dashboard.py",
    "pages/market_overview.py",
    "pages/stock_prediction.py",
    "pages/news_sentiment.py",
    "pages/technical_indicators.py",
    "pages/risk_assessment.py",
    "pages/portfolio_construction.py",
    "pages/portfolio_optimization.py",
    "pages/virtual_trading.py",
    "pages/dependency_network.py",
    "pages/market_regime.py",
    "pages/shock_propagation.py",
    "pages/stress_testing.py",
    "pages/data_provenance.py",
    "pages/audit_governance.py",
    "pages/scenario_recalibration.py",
    "pages/edge_reweighting.py",
    "pages/conformal_shock.py",
    "pages/behavioral_simulation.py",
    "pages/propagation_delay.py",
    "pages/graph_arbitration.py",
    "pages/action_ranking.py",
    "pages/settings_account.py",
]


def test_01_all_23_pages_render_without_exceptions():
    at = AppTest.from_file(str(ROOT_DIR / "streamlit_app.py"), default_timeout=90)
    at.run()
    assert not at.exception, f"Dashboard raised exception: {[e.value for e in at.exception]}"
    assert not at.error, f"Dashboard displayed error: {[e.value for e in at.error]}"

    subheaders = [s.value for s in at.subheader]
    assert "All 22 Implemented Features — Live Operational Matrix" in subheaders
    assert "Priority Engines (17–22) — Latest Database Status" in subheaders

    for page_path in ALL_23_PAGES[1:]:
        at.switch_page(page_path).run()
        assert not at.exception, f"{page_path} raised exception: {[e.value for e in at.exception]}"
        assert not at.error, f"{page_path} displayed error: {[e.value for e in at.error]}"


def test_02_ml_models_parity_and_prediction_page():
    # Direct artifact parity test (Random Forest, XGBoost, LSTM, Linear Regression)
    bundle = load_trained_models()
    assert set(bundle.keys()) >= {"scaler", "Linear Regression", "Random Forest", "XGBoost", "LSTM", "metadata"}

    db = SessionLocal()
    try:
        df, _ = get_ohlcv_dataframe(db, "RELIANCE.NS", period="2y")
        X_last, X_seq, curr_px = _prepare_inference_features(df)
        assert X_last.shape == (1, len(FEATURE_COLUMNS))
        assert X_seq.shape == (1, SEQUENCE_LENGTH, len(FEATURE_COLUMNS))

        direct_5d = {
            "Random Forest": float(bundle["Random Forest"].predict(X_last)[0]),
            "XGBoost": float(bundle["XGBoost"].predict(X_last)[0]),
            "LSTM": float(bundle["LSTM"].predict(X_seq, verbose=0).flatten()[0]),
            "Linear Regression": float(bundle["Linear Regression"].predict(X_last)[0]),
        }
        fc_5 = generate_forecast(db, "RELIANCE.NS", horizon_days=5)
        for m in fc_5["models"]:
            expected_ret_pct = round(float(np.clip(direct_5d[m["model_name"]], -0.25, 0.25)) * 100.0, 2)
            assert m["predicted_return_pct"] == expected_ret_pct
            assert m["predicted_price"] == round(curr_px * (1.0 + np.clip(direct_5d[m["model_name"]], -0.25, 0.25)), 2)
    finally:
        db.close()

    # Interactive Stock Prediction page test
    at = AppTest.from_file(str(ROOT_DIR / "streamlit_app.py"), default_timeout=60).run()
    at.switch_page("pages/stock_prediction.py").run()
    assert not at.exception
    assert any(r.label == "Prediction Horizon (Trading Days)" for r in at.radio)
    at.radio[0].set_value(10).run()
    assert not at.exception
    assert not at.error
    db = SessionLocal()
    try:
        latest = db.query(Prediction).order_by(Prediction.id.desc()).first()
        assert latest is not None and latest.horizon_days == 10
    finally:
        db.close()


def test_03_interactive_portfolio_virtual_trading_and_priority_engines():
    at = AppTest.from_file(str(ROOT_DIR / "streamlit_app.py"), default_timeout=60).run()

    # Feature 5: Risk Assessment form submission
    at.switch_page("pages/risk_assessment.py").run()
    assert not at.exception
    at.button(key="FormSubmitter:risk_profile_form-Calculate & Save Risk Profile").click().run()
    assert not at.exception
    assert any("Assigned Risk Category" in s.value for s in at.success)

    # Feature 6: Portfolio Construction
    at.switch_page("pages/portfolio_construction.py").run()
    assert not at.exception
    assert not at.error

    # Feature 8: Virtual Trading persistence across reruns
    at.switch_page("pages/virtual_trading.py").run()
    assert not at.exception
    at.button(key="FormSubmitter:virtual_order_form-Execute Paper Order").click().run()
    assert not at.exception
    assert not at.error

    db = SessionLocal()
    try:
        assert db.query(InvestorRiskProfile).count() >= 1
        assert db.query(PortfolioRecommendation).count() >= 1
        assert db.query(VirtualPortfolio).count() >= 1
        assert db.query(VirtualTransaction).count() >= 1
    finally:
        db.close()

    # Priority Features 17-22 interactive execution & DB persistence
    for page_path in (
        "pages/edge_reweighting.py",
        "pages/conformal_shock.py",
        "pages/behavioral_simulation.py",
        "pages/propagation_delay.py",
        "pages/graph_arbitration.py",
        "pages/action_ranking.py",
    ):
        at.switch_page(page_path).run()
        assert not at.exception, f"Exception on {page_path}: {at.exception}"
        assert not at.error, f"Error on {page_path}: {at.error}"

    db = SessionLocal()
    try:
        assert db.query(EdgeWeightHistory).count() >= 1
        assert db.query(ConformalInterval).count() >= 1
        assert db.query(BehavioralSimulation).count() >= 1
        assert db.query(PropagationDelayEstimate).count() >= 1
        assert db.query(GraphArbitrationResult).count() >= 1
        assert db.query(ActionRankingResult).count() >= 1
        assert db.query(DataProvenance).count() >= 1
        assert verify_audit_chain(db)["chain_valid"] is True
    finally:
        db.close()


def test_04_auth_registration_login_and_admin_oversight():
    at = AppTest.from_file(str(ROOT_DIR / "streamlit_app.py"), default_timeout=60).run()
    at.switch_page("pages/settings_account.py").run()
    assert not at.exception

    # Register a new investor account
    at.text_input(key="reg_name").set_value("Test Investor")
    at.text_input(key="reg_email").set_value("investor_test@liquidquant.ai")
    at.text_input(key="reg_pw").set_value("StrongPass123!")
    at.button(key="FormSubmitter:register_form-Register Account").click().run()
    assert not at.exception
    assert not at.error

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "investor_test@liquidquant.ai").first()
        assert user is not None
        assert user.password_hash != "StrongPass123!"
        assert user.password_hash.startswith("$2")
    finally:
        db.close()

    # Sign out and sign back in
    signout_btns = [b for b in at.sidebar.button if b.label == "Sign Out"]
    assert signout_btns, "Expected Sign Out button in sidebar when authenticated"
    signout_btns[0].click().run()
    assert not at.exception

    at.text_input(key="login_email").set_value("investor_test@liquidquant.ai")
    at.text_input(key="login_pw").set_value("StrongPass123!")
    at.button(key="FormSubmitter:login_form-Sign In").click().run()
    assert not at.exception
    assert not at.error

    # Admin Oversight Note in Audit & Governance
    at.switch_page("pages/audit_governance.py").run()
    assert not at.exception
    settings = get_settings()
    at.text_area[0].set_value("Verified end-to-end governance audit check.")
    at.text_input[0].set_value(settings.API_ADMIN_KEY)
    at.button(key="FormSubmitter:admin_oversight_form-Append Signed Oversight Note to Hash Chain").click().run()
    assert not at.exception
    assert not at.error

    db = SessionLocal()
    try:
        note_row = db.query(AuditLog).filter(AuditLog.event_type == "ADMIN_OVERSIGHT_NOTE").first()
        assert note_row is not None
        assert verify_audit_chain(db)["chain_valid"] is True
    finally:
        db.close()


def test_05_strict_postgres_mode_no_silent_fallback_and_secret_redaction():
    # Sanitizer must never expose passwords
    raw_exc = RuntimeError("connection failed for postgresql+psycopg://dbadmin:SuperSecretPass99@db.example.com:5432/prod")
    cleaned = sanitize_db_error(raw_exc)
    assert "SuperSecretPass99" not in cleaned
    assert "***@" in cleaned

    # Strict production mode must NEVER silently fall back to SQLite
    prev_env = os.environ.get("ENVIRONMENT")
    prev_fb = os.environ.get("DEV_SQLITE_FALLBACK")
    prev_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["ENVIRONMENT"] = "production"
        os.environ["DEV_SQLITE_FALLBACK"] = "false"
        os.environ["DATABASE_URL"] = "postgresql+psycopg://produser:VerySecretPw123@127.0.0.1:59999/liquidquant_prod"
        eng, backend, err = reinitialize_database_engine()
        assert eng is None
        assert backend == "unavailable"
        assert err is not None
        assert "VerySecretPw123" not in err
        assert "SQLite fallback disabled" in err
    finally:
        if prev_env is None:
            os.environ.pop("ENVIRONMENT", None)
        else:
            os.environ["ENVIRONMENT"] = prev_env
        if prev_fb is None:
            os.environ.pop("DEV_SQLITE_FALLBACK", None)
        else:
            os.environ["DEV_SQLITE_FALLBACK"] = prev_fb
        if prev_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_url
        reinitialize_database_engine()


def test_06_remaining_interactive_features_and_st_secrets_resolution():
    # Verify st.secrets resolution path in backend/app/core/config.py
    from unittest.mock import patch
    from app.core.config import Settings

    fake_secrets = {
        "DATABASE_URL": "postgresql+psycopg://secuser:secpass@db.cloud.internal:5432/cloud_db",
        "JWT_SECRET_KEY": "st-secrets-jwt-key-for-cloud-testing-32chars",
        "API_ADMIN_KEY": "st-secrets-admin-key-999",
    }
    prev_env = os.environ.get("ENVIRONMENT")
    prev_db = os.environ.get("DATABASE_URL")
    try:
        os.environ.pop("DATABASE_URL", None)
        with patch("app.core.config._read_streamlit_secret", side_effect=lambda k: fake_secrets.get(k)):
            s = Settings()
            assert s.DATABASE_URL == fake_secrets["DATABASE_URL"]
            assert s.JWT_SECRET_KEY == fake_secrets["JWT_SECRET_KEY"]
            assert s.API_ADMIN_KEY == fake_secrets["API_ADMIN_KEY"]
    finally:
        if prev_env is not None:
            os.environ["ENVIRONMENT"] = prev_env
        if prev_db is not None:
            os.environ["DATABASE_URL"] = prev_db

    # Interactive test of Features 1, 3, 4, 7, 9, 10, 11, 12, 13, 14, 16 via AppTest
    at = AppTest.from_file(str(ROOT_DIR / "streamlit_app.py"), default_timeout=60).run()

    # Feature 1: Market Overview symbol switch & watchlist add
    at.switch_page("pages/market_overview.py").run()
    assert not at.exception
    add_btns = [b for b in at.button if "Add " in b.label and "Watchlist" in b.label]
    if add_btns:
        add_btns[0].click().run()
        assert not at.exception

    # Feature 3 & 4: News Sentiment & Technical Indicators recompute buttons
    at.switch_page("pages/news_sentiment.py").run()
    assert not at.exception
    at.switch_page("pages/technical_indicators.py").run()
    assert not at.exception
    ta_btns = [b for b in at.button if "Recompute Technical Indicators" in b.label]
    if ta_btns:
        ta_btns[0].click().run()
        assert not at.exception

    # Feature 7: Portfolio Optimization objective switching
    at.switch_page("pages/portfolio_optimization.py").run()
    assert not at.exception
    opt_sb = [s for s in at.selectbox if "Optimization Objective" in s.label]
    if opt_sb:
        opt_sb[0].set_value("min_volatility").run()
        assert not at.exception

    # Feature 9, 10, 11, 12, 13: Graph, Regime + Controls, Shock, Stress
    at.switch_page("pages/dependency_network.py").run()
    assert not at.exception
    at.switch_page("pages/market_regime.py").run()
    assert not at.exception
    at.switch_page("pages/shock_propagation.py").run()
    assert not at.exception
    at.switch_page("pages/stress_testing.py").run()
    assert not at.exception
    stress_sb = [s for s in at.selectbox if "Stress Scenario Type" in s.label]
    if stress_sb:
        stress_sb[0].set_value("sector_decline").run()
        assert not at.exception

    # Feature 14 & 16: Provenance & Recalibration
    at.switch_page("pages/data_provenance.py").run()
    assert not at.exception
    at.switch_page("pages/scenario_recalibration.py").run()
    assert not at.exception
    recal_btns = [b for b in at.button if "Run Controlled Recalibration" in b.label]
    if recal_btns:
        recal_btns[0].click().run()
        assert not at.exception
        assert not at.error


def test_07_cloud_deployment_hardening():
    from types import SimpleNamespace
    from unittest.mock import patch

    from streamlit.runtime.secrets import AttrDict

    from app.core.config import Settings
    from app.db.models import NewsSentiment
    from app.services.news_sentiment import analyze_stock_news
    from ui.runtime import initialize_application_once

    # 1. Nested Streamlit AttrDict [database] / [auth] secrets and psycopg2 normalization
    nested_secrets = AttrDict({
        "database": AttrDict({
            "DATABASE_URL": "postgresql+psycopg2://secuser:secpass@db.cloud.internal:5432/cloud_db?sslmode=require",
        }),
        "auth": AttrDict({
            "JWT_SECRET_KEY": "nested-jwt-secret-key-for-testing-32chars",
            "API_ADMIN_KEY": "nested-admin-key-777",
        }),
    })
    prev_db = os.environ.get("DATABASE_URL")
    try:
        os.environ.pop("DATABASE_URL", None)
        with patch("streamlit.secrets", nested_secrets):
            s = Settings()
            assert s.normalized_database_url == "postgresql+psycopg://secuser:secpass@db.cloud.internal:5432/cloud_db?sslmode=require"
            assert s.JWT_SECRET_KEY == "nested-jwt-secret-key-for-testing-32chars"
            assert s.API_ADMIN_KEY == "nested-admin-key-777"
            assert s.has_external_database_secret is True
    finally:
        if prev_db is not None:
            os.environ["DATABASE_URL"] = prev_db

    # 2. Cross-symbol NewsSentiment deduplication and naive pubDate handling (no IntegrityError / TypeError)
    shared_news = [
        {
            "content": {
                "title": "Nifty surges on strong RBI liquidity outlook",
                "provider": {"displayName": "MarketWire"},
                "pubDate": "2026-12-01T10:30:00",  # naive ISO timestamp
                "canonicalUrl": {"url": "https://example.com/rbi-news"},
            }
        }
    ]
    fake_ticker_cls = lambda _sym: SimpleNamespace(news=shared_news)
    db = SessionLocal()
    try:
        with patch("app.services.news_sentiment.yf.Ticker", side_effect=fake_ticker_cls):
            res1 = analyze_stock_news(db, "RELIANCE.NS", limit=5, force_refresh=True)
            res2 = analyze_stock_news(db, "TCS.NS", limit=5, force_refresh=True)
            assert res1["article_count"] >= 1
            assert isinstance(res2["articles"], list)
            assert db.query(NewsSentiment).filter(NewsSentiment.title == "Nifty surges on strong RBI liquidity outlook").count() == 1
    finally:
        db.close()

    # 3. initialize_application_once must not permanently cache ready=False on transient DB failure
    initialize_application_once.clear()
    with patch("ui.runtime.get_db_diagnostics", return_value={"connected": False, "backend": "unavailable", "tables_count": 0, "error": "transient timeout"}):
        failed = initialize_application_once()
        assert failed["ready"] is False
    recovered = initialize_application_once()
    assert recovered["ready"] is True


