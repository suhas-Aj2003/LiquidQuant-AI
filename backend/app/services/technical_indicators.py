from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.db.models import TechnicalIndicator
from app.services.market_data import get_ohlcv_dataframe
from app.services.provenance import record_provenance


def compute_indicators_df(df: pd.DataFrame) -> pd.DataFrame:
    """Compute exact, leakage-free technical indicators from validated OHLCV data."""
    if df.empty or len(df) < 30:
        raise ValueError("Insufficient validated OHLCV bars (need at least 30) to compute technical indicators.")

    out = df.copy()
    close = out["close"].astype(float)
    high = out["high"].astype(float)
    low = out["low"].astype(float)
    vol = out["volume"].astype(float)

    # Trend: SMA & EMA
    out["sma_20"] = close.rolling(20).mean()
    out["sma_50"] = close.rolling(50).mean()
    out["ema_12"] = close.ewm(span=12, adjust=False).mean()
    out["ema_26"] = close.ewm(span=26, adjust=False).mean()

    # MACD
    out["macd"] = out["ema_12"] - out["ema_26"]
    out["macd_signal"] = out["macd"].ewm(span=9, adjust=False).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]

    # Wilder's RSI (14)
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    out["rsi_14"] = np.where(
        avg_gain.isna() | avg_loss.isna(),
        50.0,
        np.where((avg_gain == 0.0) & (avg_loss == 0.0), 50.0, np.where(avg_loss == 0.0, 100.0, rsi)),
    )

    # Bollinger Bands (20, 2 sigma)
    bb_std = close.rolling(20).std(ddof=0)
    out["bb_middle"] = out["sma_20"]
    out["bb_upper"] = out["bb_middle"] + 2.0 * bb_std
    out["bb_lower"] = out["bb_middle"] - 2.0 * bb_std

    # ATR (14)
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            (high - low),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    out["atr_14"] = tr.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()

    # Support & Resistance (20-day structural bounds)
    out["support_level"] = low.rolling(20).min()
    out["resistance_level"] = high.rolling(20).max()

    # Price Momentum (10-day % change) & 20d volatility
    out["momentum_10"] = close.pct_change(10) * 100.0
    out["volatility_20"] = close.pct_change().rolling(20).std() * np.sqrt(252) * 100.0

    # Volume-based: OBV and 20-day VWAP
    direction = np.sign(close.diff().fillna(0.0))
    out["obv"] = (direction * vol).cumsum()
    typical_price = (high + low + close) / 3.0
    vol_sum_20 = vol.rolling(20).sum().replace(0.0, np.nan)
    out["vwap_20"] = (typical_price * vol).rolling(20).sum() / vol_sum_20

    return out


def _safe_float(val: Any) -> Optional[float]:
    if val is None or (isinstance(val, float) and (np.isnan(val) or np.isinf(val))):
        return None
    return round(float(val), 4)


def analyze_technical_indicators(db: Session, symbol: str) -> Dict[str, Any]:
    df, meta = get_ohlcv_dataframe(db, symbol, period="1y")
    ind_df = compute_indicators_df(df)
    latest = ind_df.iloc[-1]
    close_price = float(latest["close"])

    rsi = _safe_float(latest["rsi_14"]) or 50.0
    macd = _safe_float(latest["macd"]) or 0.0
    macd_sig = _safe_float(latest["macd_signal"]) or 0.0
    sma_20 = _safe_float(latest["sma_20"])
    sma_50 = _safe_float(latest["sma_50"])
    bb_upper = _safe_float(latest["bb_upper"])
    bb_lower = _safe_float(latest["bb_lower"])
    atr = _safe_float(latest["atr_14"])
    support = _safe_float(latest["support_level"])
    resistance = _safe_float(latest["resistance_level"])
    momentum_10 = _safe_float(latest["momentum_10"]) or 0.0
    obv = _safe_float(latest["obv"])
    vwap_20 = _safe_float(latest["vwap_20"])

    # Beginner-friendly signals
    rsi_signal = "Overbought (prices rose fast recently)" if rsi > 70 else ("Oversold (prices fell fast recently)" if rsi < 30 else "Balanced / Neutral")
    trend_signal = "Uptrend" if (sma_20 and sma_50 and close_price > sma_20 > sma_50) else ("Downtrend" if (sma_20 and sma_50 and close_price < sma_20 < sma_50) else "Mixed / Sideways")
    macd_trend = "Positive momentum crossover" if macd > macd_sig else "Cooling momentum"

    summary = {
        "trend_signal": trend_signal,
        "rsi_signal": rsi_signal,
        "macd_signal_text": macd_trend,
        "volatility_note": f"Average daily price swing (ATR-14) is ₹{round(atr, 2) if atr else 0:.2f}.",
        "beginner_summary": (
            f"The stock shows a {trend_signal.lower()} pattern. RSI is {rsi:.1f} ({rsi_signal.split(' ')[0]}), "
            f"with recent support near ₹{support:.2f} and resistance near ₹{resistance:.2f}."
            if support and resistance else f"RSI is {rsi:.1f} ({rsi_signal})."
        ),
    }

    inst = meta["instrument"]
    rec = TechnicalIndicator(
        instrument_id=inst.id,
        sma_20=sma_20,
        sma_50=sma_50,
        ema_12=_safe_float(latest["ema_12"]),
        ema_26=_safe_float(latest["ema_26"]),
        rsi_14=rsi,
        macd=macd,
        macd_signal=macd_sig,
        bb_upper=bb_upper,
        bb_middle=_safe_float(latest["bb_middle"]),
        bb_lower=bb_lower,
        atr_14=atr,
        support_level=support,
        resistance_level=resistance,
        momentum_10=momentum_10,
        obv=obv,
        vwap_20=vwap_20,
        summary_payload=summary,
    )
    db.add(rec)
    db.commit()

    record_provenance(
        db,
        entity_type="technical_indicators",
        entity_ref=inst.symbol,
        data_source=meta["source"],
        retrieval_timestamp=datetime.now(timezone.utc),
        data_version=f"bars-{len(ind_df)}",
        feature_version="ta-engine-v1.0",
        payload={"rsi_14": rsi, "macd": macd, "sma_20": sma_20, "sma_50": sma_50},
    )

    series = []
    tail_df = ind_df.tail(90)
    for ts, row in tail_df.iterrows():
        series.append({
            "date": ts.strftime("%Y-%m-%d"),
            "close": round(float(row["close"]), 2),
            "sma_20": _safe_float(row["sma_20"]),
            "sma_50": _safe_float(row["sma_50"]),
            "bb_upper": _safe_float(row["bb_upper"]),
            "bb_lower": _safe_float(row["bb_lower"]),
            "rsi_14": _safe_float(row["rsi_14"]),
            "macd": _safe_float(row["macd"]),
            "macd_signal": _safe_float(row["macd_signal"]),
            "vwap_20": _safe_float(row["vwap_20"]),
            "volume": float(row["volume"]),
        })

    return {
        "symbol": inst.symbol,
        "display_symbol": inst.display_symbol,
        "data_mode": meta["data_mode"],
        "current_price": round(close_price, 2),
        "indicators": {
            "sma_20": sma_20,
            "sma_50": sma_50,
            "ema_12": _safe_float(latest["ema_12"]),
            "ema_26": _safe_float(latest["ema_26"]),
            "rsi_14": rsi,
            "macd": macd,
            "macd_signal": macd_sig,
            "macd_hist": _safe_float(latest["macd_hist"]),
            "bb_upper": bb_upper,
            "bb_middle": _safe_float(latest["bb_middle"]),
            "bb_lower": bb_lower,
            "atr_14": atr,
            "support_level": support,
            "resistance_level": resistance,
            "momentum_10": momentum_10,
            "obv": obv,
            "vwap_20": vwap_20,
        },
        "summary": summary,
        "series": series,
    }
