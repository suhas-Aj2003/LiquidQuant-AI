from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db.base import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), default="investor", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    preferences = relationship("UserPreference", back_populates="user", uselist=False, cascade="all, delete-orphan")
    risk_profiles = relationship("InvestorRiskProfile", back_populates="user", cascade="all, delete-orphan")
    virtual_portfolios = relationship("VirtualPortfolio", back_populates="user", cascade="all, delete-orphan")
    watchlist = relationship("WatchlistItem", back_populates="user", cascade="all, delete-orphan")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    beginner_mode = Column(Boolean, default=True, nullable=False)
    preferred_exchange = Column(String(16), default="NSE", nullable=False)
    currency = Column(String(8), default="INR", nullable=False)
    theme_variant = Column(String(32), default="liquid-glass-dark", nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="preferences")


class StockInstrument(Base):
    __tablename__ = "stock_instruments"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String(32), unique=True, nullable=False, index=True)  # e.g. RELIANCE.NS
    display_symbol = Column(String(24), nullable=False, index=True)       # e.g. RELIANCE
    exchange = Column(String(16), nullable=False, index=True)             # NSE / BSE
    segment = Column(String(32), default="EQUITY", nullable=False)
    company_name = Column(String(200), nullable=False)
    sector = Column(String(100), nullable=False, index=True)
    isin = Column(String(32), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (UniqueConstraint("user_id", "instrument_id", name="uq_user_watchlist"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    instrument_id = Column(Integer, ForeignKey("stock_instruments.id", ondelete="CASCADE"), nullable=False)
    added_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="watchlist")
    instrument = relationship("StockInstrument")


class MarketDataSnapshot(Base):
    __tablename__ = "market_data_snapshots"

    id = Column(Integer, primary_key=True)
    instrument_id = Column(Integer, ForeignKey("stock_instruments.id", ondelete="CASCADE"), nullable=False, index=True)
    price = Column(Float, nullable=False)
    previous_close = Column(Float, nullable=False)
    change_pct = Column(Float, nullable=False)
    day_high = Column(Float, nullable=False)
    day_low = Column(Float, nullable=False)
    volume = Column(Float, nullable=False)
    data_mode = Column(String(24), nullable=False)   # delayed | historical | simulated | live
    source_name = Column(String(64), nullable=False)
    market_status = Column(String(32), nullable=False)  # open | closed
    data_timestamp = Column(DateTime(timezone=True), nullable=False)
    retrieved_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    is_validated = Column(Boolean, default=True, nullable=False)


class HistoricalPrice(Base):
    __tablename__ = "historical_prices"
    __table_args__ = (
        UniqueConstraint("instrument_id", "bar_timestamp", "timeframe", name="uq_hist_bar"),
        Index("ix_hist_inst_ts", "instrument_id", "bar_timestamp"),
    )

    id = Column(Integer, primary_key=True)
    instrument_id = Column(Integer, ForeignKey("stock_instruments.id", ondelete="CASCADE"), nullable=False)
    bar_timestamp = Column(DateTime(timezone=True), nullable=False)
    timeframe = Column(String(16), default="1d", nullable=False)
    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    volume = Column(Float, nullable=False)
    source_name = Column(String(64), nullable=False)
    data_mode = Column(String(24), default="historical", nullable=False)
    retrieved_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class TechnicalIndicator(Base):
    __tablename__ = "technical_indicators"

    id = Column(Integer, primary_key=True)
    instrument_id = Column(Integer, ForeignKey("stock_instruments.id", ondelete="CASCADE"), nullable=False, index=True)
    computed_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    sma_20 = Column(Float, nullable=True)
    sma_50 = Column(Float, nullable=True)
    ema_12 = Column(Float, nullable=True)
    ema_26 = Column(Float, nullable=True)
    rsi_14 = Column(Float, nullable=True)
    macd = Column(Float, nullable=True)
    macd_signal = Column(Float, nullable=True)
    bb_upper = Column(Float, nullable=True)
    bb_middle = Column(Float, nullable=True)
    bb_lower = Column(Float, nullable=True)
    atr_14 = Column(Float, nullable=True)
    support_level = Column(Float, nullable=True)
    resistance_level = Column(Float, nullable=True)
    momentum_10 = Column(Float, nullable=True)
    obv = Column(Float, nullable=True)
    vwap_20 = Column(Float, nullable=True)
    summary_payload = Column(JSON, nullable=False, default=dict)


class Prediction(Base):
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True)
    instrument_id = Column(Integer, ForeignKey("stock_instruments.id", ondelete="CASCADE"), nullable=False, index=True)
    horizon_days = Column(Integer, nullable=False)
    current_price = Column(Float, nullable=False)
    ensemble_predicted_price = Column(Float, nullable=False)
    ensemble_return_pct = Column(Float, nullable=False)
    confidence_score = Column(Float, nullable=False)
    lower_bound = Column(Float, nullable=False)
    upper_bound = Column(Float, nullable=False)
    model_outputs = Column(JSON, nullable=False)
    explanation = Column(Text, nullable=False)
    data_mode = Column(String(24), nullable=False)
    model_version = Column(String(32), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelPerformance(Base):
    __tablename__ = "model_performance"

    id = Column(Integer, primary_key=True)
    model_name = Column(String(64), nullable=False, index=True)
    model_version = Column(String(32), nullable=False)
    mae = Column(Float, nullable=False)
    rmse = Column(Float, nullable=False)
    mape = Column(Float, nullable=False)
    directional_accuracy = Column(Float, nullable=False)
    sample_count = Column(Integer, nullable=False)
    evaluated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    metadata_json = Column(JSON, nullable=False, default=dict)


class NewsSentiment(Base):
    __tablename__ = "news_sentiment"
    __table_args__ = (UniqueConstraint("content_hash", name="uq_news_content_hash"),)

    id = Column(Integer, primary_key=True)
    instrument_id = Column(Integer, ForeignKey("stock_instruments.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(400), nullable=False)
    source = Column(String(120), nullable=False)
    url = Column(String(600), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=False, index=True)
    sentiment_label = Column(String(16), nullable=False)  # positive | negative | neutral
    sentiment_score = Column(Float, nullable=False)       # -1 to +1
    relevance_score = Column(Float, nullable=False)       # 0 to 1
    explanation = Column(Text, nullable=False)
    content_hash = Column(String(64), nullable=False)
    retrieved_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class InvestorRiskProfile(Base):
    __tablename__ = "investor_risk_profiles"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    session_key = Column(String(64), nullable=True, index=True)
    investment_duration_years = Column(Float, nullable=False)
    investment_objective = Column(String(64), nullable=False)
    risk_tolerance = Column(String(32), nullable=False)
    investment_amount = Column(Float, nullable=False)
    financial_goal = Column(String(120), nullable=False)
    liquidity_need = Column(String(32), nullable=False)
    risk_score = Column(Float, nullable=False)
    risk_category = Column(String(32), nullable=False)  # Conservative | Moderate | Growth | Aggressive
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="risk_profiles")


class PortfolioRecommendation(Base):
    __tablename__ = "portfolio_recommendations"

    id = Column(Integer, primary_key=True)
    risk_profile_id = Column(Integer, ForeignKey("investor_risk_profiles.id", ondelete="SET NULL"), nullable=True)
    capital = Column(Float, nullable=False)
    risk_category = Column(String(32), nullable=False)
    expected_annual_return = Column(Float, nullable=False)
    expected_volatility = Column(Float, nullable=False)
    diversification_score = Column(Float, nullable=False)
    disclaimer = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    allocations = relationship("PortfolioAllocation", back_populates="recommendation", cascade="all, delete-orphan")


class PortfolioAllocation(Base):
    __tablename__ = "portfolio_allocations"

    id = Column(Integer, primary_key=True)
    recommendation_id = Column(Integer, ForeignKey("portfolio_recommendations.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(32), nullable=False)
    sector = Column(String(100), nullable=False)
    weight_pct = Column(Float, nullable=False)
    allocated_amount = Column(Float, nullable=False)
    asset_risk_label = Column(String(32), nullable=False)
    rationale = Column(Text, nullable=False)

    recommendation = relationship("PortfolioRecommendation", back_populates="allocations")


class VirtualPortfolio(Base):
    __tablename__ = "virtual_portfolios"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(120), default="Paper Portfolio (Simulated)", nullable=False)
    initial_capital = Column(Float, default=1000000.0, nullable=False)
    cash_balance = Column(Float, default=1000000.0, nullable=False)
    realized_pnl = Column(Float, default=0.0, nullable=False)
    holdings_json = Column(JSON, default=dict, nullable=False)
    is_simulation = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="virtual_portfolios")
    transactions = relationship("VirtualTransaction", back_populates="portfolio", cascade="all, delete-orphan")


class VirtualTransaction(Base):
    __tablename__ = "virtual_transactions"

    id = Column(Integer, primary_key=True)
    portfolio_id = Column(Integer, ForeignKey("virtual_portfolios.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(32), nullable=False)
    side = Column(String(8), nullable=False)  # BUY | SELL
    quantity = Column(Float, nullable=False)
    execution_price = Column(Float, nullable=False)
    total_value = Column(Float, nullable=False)
    realized_pnl_delta = Column(Float, default=0.0, nullable=False)
    note = Column(String(255), default="Simulated order (not a real brokerage trade)", nullable=False)
    executed_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    portfolio = relationship("VirtualPortfolio", back_populates="transactions")


class DependencyGraph(Base):
    __tablename__ = "dependency_graphs"

    id = Column(Integer, primary_key=True)
    graph_version = Column(Integer, default=1, nullable=False)
    window_days = Column(Integer, default=90, nullable=False)
    nodes_json = Column(JSON, nullable=False)
    edges_json = Column(JSON, nullable=False)
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class MarketRegime(Base):
    __tablename__ = "market_regimes"

    id = Column(Integer, primary_key=True)
    benchmark_symbol = Column(String(32), default="^NSEI", nullable=False)
    regime_label = Column(String(32), nullable=False)  # Bullish | Bearish | Sideways | High Volatility | Low Volatility | Stress
    volatility_state = Column(String(32), nullable=False)
    confidence = Column(Float, nullable=False)
    indicators_json = Column(JSON, nullable=False)
    explanation = Column(Text, nullable=False)
    detected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ShockSimulation(Base):
    __tablename__ = "shock_simulations"

    id = Column(Integer, primary_key=True)
    source_symbol = Column(String(32), nullable=False)
    initial_shock_pct = Column(Float, nullable=False)
    portfolio_impact_pct = Column(Float, nullable=False)
    affected_assets_json = Column(JSON, nullable=False)
    propagation_paths_json = Column(JSON, nullable=False)
    assumptions = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class StressScenario(Base):
    __tablename__ = "stress_scenarios"

    id = Column(Integer, primary_key=True)
    scenario_name = Column(String(120), nullable=False)
    scenario_type = Column(String(64), nullable=False)
    portfolio_before = Column(Float, nullable=False)
    portfolio_after = Column(Float, nullable=False)
    estimated_loss = Column(Float, nullable=False)
    estimated_loss_pct = Column(Float, nullable=False)
    details_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class DataProvenance(Base):
    __tablename__ = "data_provenance"

    id = Column(Integer, primary_key=True)
    entity_type = Column(String(64), nullable=False, index=True)
    entity_ref = Column(String(120), nullable=False, index=True)
    data_source = Column(String(120), nullable=False)
    retrieval_timestamp = Column(DateTime(timezone=True), nullable=False)
    processing_timestamp = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    data_version = Column(String(48), nullable=False)
    model_version = Column(String(48), nullable=True)
    feature_version = Column(String(48), nullable=False)
    calculation_status = Column(String(32), nullable=False)  # verified | degraded | corrupted | incomplete
    integrity_hash = Column(String(64), nullable=False)
    anomalies_json = Column(JSON, default=list, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    seq_num = Column(Integer, unique=True, nullable=False, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    actor = Column(String(120), nullable=False)
    summary = Column(String(500), nullable=False)
    payload_json = Column(JSON, default=dict, nullable=False)
    prev_hash = Column(String(64), nullable=False)
    record_hash = Column(String(64), nullable=False, unique=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PredictionErrorRecord(Base):
    __tablename__ = "prediction_errors"

    id = Column(Integer, primary_key=True)
    symbol = Column(String(32), nullable=False, index=True)
    model_name = Column(String(64), nullable=False)
    predicted_value = Column(Float, nullable=False)
    observed_value = Column(Float, nullable=False)
    abs_error = Column(Float, nullable=False)
    pct_error = Column(Float, nullable=False)
    error_type = Column(String(32), default="prediction", nullable=False)  # prediction | scenario
    recorded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class RecalibrationHistory(Base):
    __tablename__ = "recalibration_history"

    id = Column(Integer, primary_key=True)
    trigger_reason = Column(String(255), nullable=False)
    previous_version = Column(String(32), nullable=False)
    new_version = Column(String(32), nullable=False)
    validation_passed = Column(Boolean, nullable=False)
    metrics_before_json = Column(JSON, nullable=False)
    metrics_after_json = Column(JSON, nullable=False)
    decision_note = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class EdgeWeightHistory(Base):
    __tablename__ = "edge_weight_history"

    id = Column(Integer, primary_key=True)
    source_symbol = Column(String(32), nullable=False, index=True)
    target_symbol = Column(String(32), nullable=False, index=True)
    previous_weight = Column(Float, nullable=False)
    updated_weight = Column(Float, nullable=False)
    attributed_error = Column(Float, nullable=False)
    clamped = Column(Boolean, default=False, nullable=False)
    graph_version = Column(Integer, nullable=False)
    reason = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ConformalInterval(Base):
    __tablename__ = "conformal_intervals"

    id = Column(Integer, primary_key=True)
    symbol = Column(String(32), nullable=False, index=True)
    coverage_level = Column(Float, nullable=False)
    point_loss_estimate_pct = Column(Float, nullable=False)
    lower_loss_pct = Column(Float, nullable=False)
    upper_loss_pct = Column(Float, nullable=False)
    interval_width_pct = Column(Float, nullable=False)
    empirical_coverage = Column(Float, nullable=False)
    gate_status = Column(String(32), nullable=False)  # Action allowed | Action restricted | Action blocked | Further analysis required
    gate_reason = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class BehavioralSimulation(Base):
    __tablename__ = "behavioral_simulations"

    id = Column(Integer, primary_key=True)
    risk_category = Column(String(32), nullable=False)
    portfolio_loss_pct = Column(Float, nullable=False)
    market_volatility_pct = Column(Float, nullable=False)
    stress_duration_days = Column(Integer, nullable=False)
    simulated_stress_score = Column(Float, nullable=False)
    capitulation_threshold = Column(Float, nullable=False)
    distance_to_threshold = Column(Float, nullable=False)
    potential_response = Column(String(64), nullable=False)
    explanation = Column(Text, nullable=False)
    is_simulated_estimate = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PropagationDelayEstimate(Base):
    __tablename__ = "propagation_delay_estimates"

    id = Column(Integer, primary_key=True)
    source_symbol = Column(String(32), nullable=False, index=True)
    target_symbol = Column(String(32), nullable=False, index=True)
    delay_min_days = Column(Integer, nullable=True)
    delay_max_days = Column(Integer, nullable=True)
    peak_lag_days = Column(Integer, nullable=True)
    dependency_strength = Column(Float, nullable=False)
    regime_context = Column(String(32), nullable=False)
    uncertainty_score = Column(Float, nullable=False)
    evidence_sufficient = Column(Boolean, nullable=False)
    historical_sample_count = Column(Integer, nullable=False)
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class GraphArbitrationResult(Base):
    __tablename__ = "graph_arbitration_results"

    id = Column(Integer, primary_key=True)
    target_symbol = Column(String(32), nullable=False, index=True)
    active_layers_json = Column(JSON, nullable=False)
    layer_signals_json = Column(JSON, nullable=False)
    layer_reliabilities_json = Column(JSON, nullable=False)
    conflicting_signals_json = Column(JSON, nullable=False)
    selected_decision = Column(String(64), nullable=False)
    arbitrated_risk_score = Column(Float, nullable=False)
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ActionRankingResult(Base):
    __tablename__ = "action_rankings"

    id = Column(Integer, primary_key=True)
    target_symbol = Column(String(32), nullable=False, index=True)
    risk_category = Column(String(32), nullable=False)
    regime_label = Column(String(32), nullable=False)
    recommended_action = Column(String(64), nullable=False)
    rankings_json = Column(JSON, nullable=False)
    assumptions_json = Column(JSON, nullable=False)
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
