from __future__ import annotations

from typing import Any, Dict
import numpy as np
from sklearn.mixture import GaussianMixture
from sqlalchemy.orm import Session

from app.db.models import MarketRegime
from app.services.market_data import get_ohlcv_dataframe
from app.services.technical_indicators import compute_indicators_df


def detect_market_regime(db: Session, benchmark_symbol: str = "^NSEI") -> Dict[str, Any]:
    df, meta = get_ohlcv_dataframe(db, benchmark_symbol, period="2y")
    ind_df = compute_indicators_df(df)

    close = ind_df["close"]
    rets = close.pct_change().dropna()
    vol_20 = float(rets.tail(20).std() * np.sqrt(252.0) * 100.0)
    vol_all = float(rets.std() * np.sqrt(252.0) * 100.0)
    ret_20d = float((close.iloc[-1] / close.iloc[-21] - 1.0) * 100.0) if len(close) > 21 else 0.0
    sma_20 = float(ind_df["sma_20"].iloc[-1])
    sma_50 = float(ind_df["sma_50"].iloc[-1])
    rsi_14 = float(ind_df["rsi_14"].iloc[-1])

    # Rolling drawdown from 60-day peak
    peak_60 = float(close.tail(60).max())
    drawdown_60 = float((close.iloc[-1] / peak_60 - 1.0) * 100.0)

    # Fit 3-state Gaussian Mixture on daily returns & 10d realized volatility
    feat_df = (
        rets.to_frame("ret")
        .assign(vol10=rets.rolling(10).std().fillna(rets.std()))
        .dropna()
    )
    gmm_confidence = 0.72
    if len(feat_df) >= 60:
        gmm = GaussianMixture(n_components=3, covariance_type="full", random_state=42)
        gmm.fit(feat_df.values)
        probs = gmm.predict_proba(feat_df.iloc[-1:].values)[0]
        gmm_confidence = float(np.max(probs))

    # Deterministic regime classification backed by statistical thresholds + GMM confidence
    if drawdown_60 <= -9.0 or vol_20 >= max(24.0, vol_all * 1.65):
        regime = "Stress"
        vol_state = "High Volatility"
        beginner_label = "Market Under Stress"
    elif vol_20 >= max(19.0, vol_all * 1.3):
        regime = "High Volatility"
        vol_state = "High Volatility"
        beginner_label = "Market Uncertain / Choppy"
    elif ret_20d >= 2.2 and close.iloc[-1] > sma_20 >= sma_50 * 0.995:
        regime = "Bullish"
        vol_state = "Low Volatility" if vol_20 < 13.0 else "Moderate Volatility"
        beginner_label = "Market Trending Up"
    elif ret_20d <= -2.2 and close.iloc[-1] < sma_20:
        regime = "Bearish"
        vol_state = "Moderate-High Volatility"
        beginner_label = "Market Trending Down"
    elif vol_20 <= 11.5:
        regime = "Low Volatility"
        vol_state = "Low Volatility"
        beginner_label = "Market Calm & Steady"
    else:
        regime = "Sideways"
        vol_state = "Moderate Volatility"
        beginner_label = "Market Moving Sideways"

    confidence = round(float(np.clip(0.5 * gmm_confidence + 0.5 * min(1.0, abs(ret_20d) / 8.0 + 0.45), 0.52, 0.94)) * 100.0, 1)

    indicators = {
        "benchmark_close": round(float(close.iloc[-1]), 2),
        "return_20d_pct": round(ret_20d, 2),
        "annualized_vol_20d_pct": round(vol_20, 2),
        "historical_avg_vol_pct": round(vol_all, 2),
        "drawdown_60d_pct": round(drawdown_60, 2),
        "rsi_14": round(rsi_14, 1),
        "sma_20": round(sma_20, 2),
        "sma_50": round(sma_50, 2),
    }

    explanation = (
        f"NIFTY 50 is currently in a {regime} condition ({beginner_label}) with {confidence}% statistical confidence. "
        f"20-day return is {ret_20d:+.2f}%, 20-day annualized volatility is {vol_20:.1f}%, and 60-day drawdown is {drawdown_60:.2f}%."
    )

    rec = MarketRegime(
        benchmark_symbol=benchmark_symbol,
        regime_label=regime,
        volatility_state=vol_state,
        confidence=confidence,
        indicators_json=indicators,
        explanation=explanation,
    )
    db.add(rec)
    db.commit()

    return {
        "benchmark_symbol": benchmark_symbol,
        "regime_label": regime,
        "beginner_label": beginner_label,
        "volatility_state": vol_state,
        "confidence_pct": confidence,
        "indicators": indicators,
        "data_mode": meta["data_mode"],
        "explanation": explanation,
    }
