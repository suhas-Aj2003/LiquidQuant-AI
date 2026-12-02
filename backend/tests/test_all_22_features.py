from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pandas as pd
import pytest

from app.core.config import Settings
from app.db.models import (
    ActionRankingResult,
    BehavioralSimulation,
    ConformalInterval,
    DependencyGraph,
    EdgeWeightHistory,
    GraphArbitrationResult,
    HistoricalPrice,
    PropagationDelayEstimate,
    StockInstrument,
)
from app.db.session import SessionLocal
from app.main import _scheduled_market_refresh
from app.services.audit_log import verify_audit_chain
from app.services.market_data import upsert_historical_bars, validate_and_clean_ohlcv
from app.services.news_sentiment import score_financial_text
from app.services.technical_indicators import compute_indicators_df


def test_health_and_feature_status(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "healthy"
    assert body["ml_models_ready"] is True

    fs = client.get("/api/v1/governance/feature-status")
    assert fs.status_code == 200
    assert fs.json()["total_features"] == 22


def test_feature1_ohlcv_validation_dedup_and_history(client):
    # Unit test duplicate removal & invalid high<low filtering
    idx = pd.to_datetime(["2026-01-01", "2026-01-01", "2026-01-02", "2026-01-03"], utc=True)
    raw = pd.DataFrame({
        "Open": [100.0, 100.0, 102.0, 105.0],
        "High": [103.0, 103.0, 99.0, 107.0],   # row 2 invalid: High < Low
        "Low": [99.0, 99.0, 101.0, 104.0],
        "Close": [101.0, 101.0, 101.5, 106.0],
        "Volume": [1000, 1000, 1200, 1500],
    }, index=idx)
    cleaned, anomalies = validate_and_clean_ohlcv(raw)
    assert len(cleaned) == 2
    assert any("duplicate" in a.lower() for a in anomalies)
    assert any("inconsistent" in a.lower() for a in anomalies)

    r = client.get("/api/v1/market/history/RELIANCE.NS?period=6mo")
    assert r.status_code == 200
    data = r.json()
    assert data["data_mode"] in ("delayed", "historical")
    assert data["bar_count"] >= 100

    ov = client.get("/api/v1/market/overview")
    assert ov.status_code == 200
    assert "market_status" in ov.json()


def test_feature2_four_model_forecasting(client):
    for h in (1, 5, 10, 20):
        r = client.get(f"/api/v1/market/forecast/RELIANCE.NS?horizon_days={h}")
        assert r.status_code == 200
        d = r.json()
        model_names = {m["model_name"] for m in d["models"]}
        assert model_names == {"Random Forest", "XGBoost", "LSTM", "Linear Regression"}
        assert d["prediction_band"]["lower_bound"] <= d["ensemble_predicted_price"] <= d["prediction_band"]["upper_bound"]
        assert 20 <= d["confidence_score"] <= 95

    bad = client.get("/api/v1/market/forecast/RELIANCE.NS?horizon_days=99")
    assert bad.status_code == 400


def test_feature3_news_sentiment_scoring(client):
    lbl_pos, s_pos = score_financial_text("Company reports record profit growth and strong beat")
    lbl_neg, s_neg = score_financial_text("Stock plunges on fraud probe and heavy loss warning")
    assert lbl_pos == "positive" and s_pos > 0
    assert lbl_neg == "negative" and s_neg < 0

    r = client.get("/api/v1/market/news/RELIANCE.NS")
    assert r.status_code == 200
    assert "overall_sentiment" in r.json()


def test_feature4_technical_indicators_math(client):
    dates = pd.date_range("2026-01-01", periods=60, freq="B")
    df = pd.DataFrame({
        "open": [100 + i * 0.5 for i in range(60)],
        "high": [102 + i * 0.5 for i in range(60)],
        "low": [98 + i * 0.5 for i in range(60)],
        "close": [100 + i * 0.5 for i in range(60)],
        "volume": [100000] * 60,
    }, index=dates)
    ind = compute_indicators_df(df)
    assert ind["rsi_14"].iloc[-1] > 90  # strictly monotonic uptrend -> RSI near 100
    assert ind["sma_20"].iloc[-1] > ind["sma_50"].iloc[-1]
    assert ind["bb_upper"].iloc[-1] > ind["bb_middle"].iloc[-1] > ind["bb_lower"].iloc[-1]

    r = client.get("/api/v1/market/indicators/TCS.NS")
    assert r.status_code == 200
    assert r.json()["indicators"]["rsi_14"] is not None


def test_features_5_6_7_8_portfolio_and_virtual_trading(client):
    # Feature 5
    rp = client.post("/api/v1/portfolio/risk-profile", json={
        "investment_duration_years": 7,
        "investment_objective": "wealth_creation",
        "risk_tolerance": "high",
        "investment_amount": 500000,
        "financial_goal": "Retirement corpus",
        "liquidity_need": "low",
    })
    assert rp.status_code == 200
    prof = rp.json()
    assert prof["risk_category"] in ("Growth", "Aggressive")

    # Feature 6
    cons = client.post("/api/v1/portfolio/construct", json={
        "capital": 500000,
        "risk_category": prof["risk_category"],
        "financial_goal": "Retirement corpus",
        "risk_profile_id": prof["profile_id"],
    })
    assert cons.status_code == 200
    total_w = sum(a["weight_pct"] for a in cons.json()["allocations"])
    assert 99.0 <= total_w <= 101.0

    # Feature 7
    opt = client.post("/api/v1/portfolio/optimize", json={"objective": "max_sharpe"})
    assert opt.status_code == 200
    opt_w = sum(a["weight_pct"] for a in opt.json()["allocations"])
    assert 99.0 <= opt_w <= 101.0

    # Feature 8
    client.post("/api/v1/portfolio/virtual/reset", json={"initial_capital": 1000000})
    buy = client.post("/api/v1/portfolio/virtual/order", json={"symbol": "RELIANCE.NS", "side": "BUY", "quantity": 5})
    assert buy.status_code == 200
    assert buy.json()["is_simulation"] is True
    assert len(buy.json()["holdings"]) == 1

    sell = client.post("/api/v1/portfolio/virtual/order", json={"symbol": "RELIANCE.NS", "side": "SELL", "quantity": 5})
    assert sell.status_code == 200
    assert len(sell.json()["holdings"]) == 0


def test_features_9_10_11_12_13_graph_and_stress(client):
    net = client.get("/api/v1/risk/dependency-network?window_days=90")
    assert net.status_code == 200
    assert len(net.json()["nodes"]) >= 5

    reg = client.get("/api/v1/risk/market-regime")
    assert reg.status_code == 200
    assert reg.json()["regime_label"] in ("Bullish", "Bearish", "Sideways", "High Volatility", "Low Volatility", "Stress")

    ctrl = client.get("/api/v1/risk/regime-controls")
    assert ctrl.status_code == 200
    assert ctrl.json()["risk_limits"]["max_single_position_pct"] > 0

    shock = client.post("/api/v1/risk/shock-propagation", json={"source_symbol": "HDFCBANK.NS", "shock_pct": -10.0})
    assert shock.status_code == 200
    assert shock.json()["portfolio_impact_pct"] != 0

    stress = client.post("/api/v1/risk/stress-test", json={
        "scenario_type": "sector_decline",
        "portfolio_value": 1000000,
        "target_sector": "Banking",
        "shock_magnitude_pct": -12.0,
    })
    assert stress.status_code == 200
    assert stress.json()["portfolio_after"] < stress.json()["portfolio_before"]


def test_features_14_15_16_governance_and_audit_chain(client):
    pv = client.get("/api/v1/governance/provenance")
    assert pv.status_code == 200
    assert len(pv.json()["records"]) >= 1

    rc = client.post("/api/v1/governance/recalibrate", json={"symbol": "RELIANCE.NS"})
    assert rc.status_code == 200
    assert rc.json()["recalibrated"] is True

    au = client.get("/api/v1/governance/audit-logs")
    assert au.status_code == 200
    assert au.json()["verification"]["chain_valid"] is True

    db = SessionLocal()
    assert verify_audit_chain(db)["chain_valid"] is True
    db.close()


# ==============================================================================
# DEDICATED TESTS FOR THE 6 HIGHEST-PRIORITY FEATURES (17 - 22)
# ==============================================================================

def test_priority_feature17_error_attributed_edge_reweighting(client):
    r = client.post("/api/v1/priority/edge-reweighting", json={"learning_rate": 0.45, "lookback_days": 30})
    assert r.status_code == 200
    d = r.json()
    assert d["graph_version"] >= 2
    assert len(d["updated_edges"]) > 0
    for m in d["modifications"]:
        assert abs(m["updated_weight"] - m["previous_weight"]) <= 0.1201
        assert 0.05 <= m["updated_weight"] <= 0.95
        assert m["attributed_error_mse"] >= 0
    db = SessionLocal()
    assert db.query(DependencyGraph).count() >= 1
    total_ew = db.query(EdgeWeightHistory).count()
    assert total_ew >= len(d["modifications"])
    assert len(d["history"]) == min(25, total_ew)
    db.close()


def test_priority_feature18_conformal_shock_bands_and_gates(client):
    r = client.post("/api/v1/priority/conformal-shock", json={
        "symbol": "RELIANCE.NS",
        "shock_pct": -10.0,
        "coverage_level": 0.90,
    })
    assert r.status_code == 200
    d = r.json()
    assert d["lower_loss_pct"] <= d["point_loss_estimate_pct"] <= d["upper_loss_pct"]
    assert d["gate_status"] in (
        "Action allowed",
        "Action restricted",
        "Action blocked",
        "Further analysis required",
    )
    assert 0 <= d["empirical_holdout_coverage_pct"] <= 100
    db = SessionLocal()
    row = db.query(ConformalInterval).order_by(ConformalInterval.id.desc()).first()
    assert row is not None and row.symbol == "RELIANCE.NS" and row.gate_status == d["gate_status"]
    db.close()


def test_priority_feature19_behavioral_capitulation_simulation(client):
    calm = client.post("/api/v1/priority/behavioral-sim", json={
        "risk_category": "Aggressive",
        "portfolio_loss_pct": 4.0,
        "market_volatility_pct": 14.0,
        "stress_duration_days": 3,
    }).json()
    panic = client.post("/api/v1/priority/behavioral-sim", json={
        "risk_category": "Conservative",
        "portfolio_loss_pct": 28.0,
        "market_volatility_pct": 42.0,
        "stress_duration_days": 45,
    }).json()
    assert calm["is_simulated_estimate"] is True
    assert panic["simulated_stress_score"] > calm["simulated_stress_score"]
    assert panic["distance_to_threshold"] < calm["distance_to_threshold"]
    db = SessionLocal()
    assert db.query(BehavioralSimulation).count() >= 2
    db.close()


def test_priority_feature20_learned_propagation_delay_windows(client):
    r = client.get("/api/v1/priority/propagation-delay?source_symbol=HDFCBANK.NS")
    assert r.status_code == 200
    d = r.json()
    assert len(d["estimates"]) >= 4
    for est in d["estimates"]:
        if est["evidence_sufficient"]:
            assert 0 <= est["delay_min_days"] <= est["peak_lag_days"] <= est["delay_max_days"] <= 10
        else:
            assert est["delay_min_days"] is None
    db = SessionLocal()
    assert db.query(PropagationDelayEstimate).count() >= 4
    db.close()


def test_priority_feature21_multi_layer_graph_arbitration(client):
    r = client.get("/api/v1/priority/graph-arbitration?symbol=RELIANCE.NS")
    assert r.status_code == 200
    d = r.json()
    assert len(d["active_layers"]) == 5
    assert 0 <= d["arbitrated_risk_score"] <= 100
    assert isinstance(d["conflicting_signals"], list)
    db = SessionLocal()
    row = db.query(GraphArbitrationResult).order_by(GraphArbitrationResult.id.desc()).first()
    assert row is not None and row.target_symbol == "RELIANCE.NS"
    db.close()


def test_priority_feature22_simulation_in_the_loop_action_ranking(client):
    r1 = client.post("/api/v1/priority/action-ranking", json={
        "symbol": "RELIANCE.NS",
        "position_value": 250000,
        "portfolio_value": 1000000,
        "risk_category": "Conservative",
    })
    r2 = client.post("/api/v1/priority/action-ranking", json={
        "symbol": "RELIANCE.NS",
        "position_value": 250000,
        "portfolio_value": 1000000,
        "risk_category": "Conservative",
    })
    assert r1.status_code == 200
    d1, d2 = r1.json(), r2.json()
    assert len(d1["rankings"]) == 6
    assert d1["recommended_action"] == d2["recommended_action"]  # reproducible
    assert d1["simulation_assumptions"]["auto_trade_execution"] is False
    for item in d1["rankings"]:
        assert item["friction_costs"]["total_friction_inr"] >= 0
    db = SessionLocal()
    row = db.query(ActionRankingResult).order_by(ActionRankingResult.id.desc()).first()
    assert row is not None and row.recommended_action == d1["recommended_action"]
    db.close()


def test_websocket_market_stream_and_postgres_url_normalization(client):
    s1 = Settings(DATABASE_URL="postgres://user:pw@host:5432/db")
    s2 = Settings(DATABASE_URL="postgresql://user:pw@host:5432/db")
    assert s1.normalized_database_url == "postgresql+psycopg://user:pw@host:5432/db"
    assert s2.normalized_database_url == "postgresql+psycopg://user:pw@host:5432/db"

    with client.websocket_connect("/ws/market?symbols=RELIANCE.NS,^NSEI") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "market_pulse"
        assert msg["is_real_time"] is False
        assert len(msg["quotes"]) == 2


def test_historical_prices_upsert_idempotency_and_scheduler(client):
    """Verify repeated ingestion, intra-batch dedup, stale/invalid protection, and scheduler refreshes."""
    db = SessionLocal()
    try:
        inst = db.query(StockInstrument).filter(StockInstrument.symbol == "RELIANCE.NS").first()
        assert inst is not None
        ts = datetime(2025, 12, 1, 18, 30, 0, tzinfo=timezone.utc)
        t_initial = datetime(2026, 12, 2, 18, 0, 0, tzinfo=timezone.utc)
        t_newer = datetime(2026, 12, 2, 18, 30, 0, tzinfo=timezone.utc)
        t_stale = datetime(2026, 12, 2, 17, 0, 0, tzinfo=timezone.utc)

        # 1. Batch with intra-batch duplicate + initial valid bar
        count_before = db.query(HistoricalPrice).filter(
            HistoricalPrice.instrument_id == inst.id,
            HistoricalPrice.bar_timestamp == ts,
            HistoricalPrice.timeframe == "1d",
        ).count()
        assert count_before == 0

        upsert_historical_bars(
            db,
            instrument_id=inst.id,
            timeframe="1d",
            bars=[
                {
                    "bar_timestamp": ts,
                    "open": 1550.0,
                    "high": 1560.0,
                    "low": 1530.0,
                    "close": 1540.0,
                    "volume": 1000000.0,
                    "source_name": "Test Batch 1",
                    "data_mode": "historical",
                    "retrieved_at": t_initial,
                },
                {
                    "bar_timestamp": ts,
                    "open": 1551.0,
                    "high": 1561.0,
                    "low": 1531.0,
                    "close": 1542.0,
                    "volume": 1000500.0,
                    "source_name": "Test Batch 1 Dup",
                    "data_mode": "historical",
                    "retrieved_at": t_initial,
                },
            ],
        )
        db.commit()

        # 2. Re-ingest exact same (instrument_id, bar_timestamp, timeframe) with newer timestamp -> upserts cleanly
        upsert_historical_bars(
            db,
            instrument_id=inst.id,
            timeframe="1d",
            bars=[
                {
                    "bar_timestamp": ts,
                    "open": 1553.9,
                    "high": 1560.3,
                    "low": 1534.9,
                    "close": 1539.2,
                    "volume": 11389150.0,
                    "source_name": "Test Batch 2",
                    "data_mode": "historical",
                    "retrieved_at": t_newer,
                }
            ],
        )
        db.commit()

        rows = db.query(HistoricalPrice).filter(
            HistoricalPrice.instrument_id == inst.id,
            HistoricalPrice.bar_timestamp == ts,
            HistoricalPrice.timeframe == "1d",
        ).all()
        assert len(rows) == 1
        assert rows[0].close == pytest.approx(1539.2, abs=0.01)

        # 3. Stale or invalid incoming data must NOT overwrite good row
        upsert_historical_bars(
            db,
            instrument_id=inst.id,
            timeframe="1d",
            bars=[
                {
                    "bar_timestamp": ts,
                    "open": 999.0,
                    "high": 1000.0,
                    "low": 990.0,
                    "close": 995.0,
                    "volume": 100.0,
                    "source_name": "Stale Source",
                    "data_mode": "historical",
                    "retrieved_at": t_stale,
                },
                {
                    "bar_timestamp": ts,
                    "open": -10.0,
                    "high": 5.0,
                    "low": 10.0,
                    "close": -5.0,
                    "volume": 100.0,
                    "source_name": "Invalid Source",
                    "data_mode": "historical",
                    "retrieved_at": t_newer + timedelta(minutes=5),
                },
            ],
        )
        db.commit()
        row_after = db.query(HistoricalPrice).filter(
            HistoricalPrice.instrument_id == inst.id,
            HistoricalPrice.bar_timestamp == ts,
            HistoricalPrice.timeframe == "1d",
        ).one()
        assert row_after.close == pytest.approx(1539.2, abs=0.01)
    finally:
        db.close()

    # 4. Run background scheduler twice + verify endpoints never return 500
    _scheduled_market_refresh()
    _scheduled_market_refresh()
    assert client.get("/api/v1/market/overview").status_code == 200
    assert client.get("/api/v1/market/history/RELIANCE.NS?period=6mo&force_refresh=true").status_code == 200
    assert client.get("/api/v1/market/indicators/RELIANCE.NS").status_code == 200
    assert client.get("/api/v1/market/forecast/RELIANCE.NS?horizon_days=5").status_code == 200
