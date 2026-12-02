from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class PreferencesUpdateRequest(BaseModel):
    beginner_mode: bool = True
    preferred_exchange: str = Field(default="NSE", pattern="^(NSE|BSE)$")


class WatchlistAddRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)


class RiskProfileRequest(BaseModel):
    investment_duration_years: float = Field(gt=0, le=50)
    investment_objective: str = Field(min_length=2, max_length=64)
    risk_tolerance: str = Field(pattern="^(low|moderate|high)$")
    investment_amount: float = Field(gt=0, le=1_000_000_000)
    financial_goal: str = Field(min_length=2, max_length=120)
    liquidity_need: str = Field(pattern="^(low|medium|high)$")


class PortfolioConstructRequest(BaseModel):
    capital: float = Field(gt=0, le=1_000_000_000)
    risk_category: str = Field(default="Moderate", pattern="^(Conservative|Moderate|Growth|Aggressive)$")
    financial_goal: str = Field(default="Long-term wealth building", max_length=120)
    risk_profile_id: Optional[int] = None


class PortfolioOptimizeRequest(BaseModel):
    symbols: Optional[List[str]] = None
    objective: str = Field(default="max_sharpe", pattern="^(max_sharpe|min_volatility|risk_parity)$")
    max_weight_per_asset: float = Field(default=0.35, gt=0.1, le=0.8)
    min_weight_per_asset: float = Field(default=0.05, ge=0.0, le=0.25)


class VirtualOrderRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    side: str = Field(pattern="^(BUY|SELL|buy|sell)$")
    quantity: float = Field(gt=0, le=1_000_000)
    portfolio_id: Optional[int] = None


class VirtualResetRequest(BaseModel):
    portfolio_id: Optional[int] = None
    initial_capital: float = Field(default=1_000_000.0, gt=1000, le=100_000_000)


class ShockPropagationRequest(BaseModel):
    source_symbol: str = Field(default="HDFCBANK.NS", min_length=1, max_length=32)
    shock_pct: float = Field(default=-10.0, ge=-60.0, le=60.0)
    max_hops: int = Field(default=3, ge=1, le=5)
    damping_factor: float = Field(default=0.65, gt=0.1, le=0.95)


class StressTestRequest(BaseModel):
    scenario_type: str = Field(
        default="single_stock_drop",
        pattern="^(single_stock_drop|sector_decline|volatility_spike|correlated_selloff|market_wide_stress)$",
    )
    portfolio_value: float = Field(default=1_000_000.0, gt=1000)
    target_symbol: str = "HDFCBANK.NS"
    target_sector: str = "Banking"
    shock_magnitude_pct: float = Field(default=-10.0, ge=-60.0, le=20.0)
    holdings_weights: Optional[Dict[str, float]] = None


class RecalibrateRequest(BaseModel):
    symbol: str = Field(default="RELIANCE.NS", min_length=1, max_length=32)


class EdgeReweightRequest(BaseModel):
    learning_rate: float = Field(default=0.45, gt=0.05, le=1.5)
    lookback_days: int = Field(default=30, ge=15, le=120)


class ConformalShockRequest(BaseModel):
    symbol: str = Field(default="RELIANCE.NS", min_length=1, max_length=32)
    shock_pct: float = Field(default=-10.0, ge=-50.0, le=10.0)
    coverage_level: float = Field(default=0.90, ge=0.70, le=0.98)


class BehavioralSimRequest(BaseModel):
    risk_category: str = Field(default="Moderate", pattern="^(Conservative|Moderate|Growth|Aggressive)$")
    portfolio_loss_pct: float = Field(default=12.0, ge=0.0, le=80.0)
    market_volatility_pct: float = Field(default=22.0, ge=0.0, le=120.0)
    stress_duration_days: int = Field(default=14, ge=0, le=365)


class ActionRankingRequest(BaseModel):
    symbol: str = Field(default="RELIANCE.NS", min_length=1, max_length=32)
    position_value: float = Field(default=200_000.0, gt=1000)
    portfolio_value: float = Field(default=1_000_000.0, gt=1000)
    risk_category: str = Field(default="Moderate", pattern="^(Conservative|Moderate|Growth|Aggressive)$")
