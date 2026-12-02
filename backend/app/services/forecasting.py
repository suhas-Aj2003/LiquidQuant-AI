from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import joblib
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from tensorflow import keras

from app.db.models import ModelPerformance, Prediction
from app.ml.train_models import FEATURE_COLUMNS, HORIZON_DAYS, SEQUENCE_LENGTH, build_feature_matrix
from app.services.audit_log import append_audit_event
from app.services.market_data import get_ohlcv_dataframe
from app.services.provenance import record_provenance
from app.services.technical_indicators import compute_indicators_df

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "ml" / "artifacts"


@lru_cache(maxsize=1)
def load_trained_models() -> Dict[str, Any]:
    required_files = [
        ARTIFACTS_DIR / "scaler.joblib",
        ARTIFACTS_DIR / "linear_regression.joblib",
        ARTIFACTS_DIR / "random_forest.joblib",
        ARTIFACTS_DIR / "xgboost.joblib",
        ARTIFACTS_DIR / "lstm_model.keras",
        ARTIFACTS_DIR / "metadata.json",
    ]
    missing = [str(p.name) for p in required_files if not p.exists()]
    if missing:
        raise FileNotFoundError(
            f"Trained model artifact(s) missing: {missing}. Run `python -m app.ml.train_models` first."
        )

    metadata = json.loads((ARTIFACTS_DIR / "metadata.json").read_text(encoding="utf-8"))
    return {
        "scaler": joblib.load(ARTIFACTS_DIR / "scaler.joblib"),
        "Linear Regression": joblib.load(ARTIFACTS_DIR / "linear_regression.joblib"),
        "Random Forest": joblib.load(ARTIFACTS_DIR / "random_forest.joblib"),
        "XGBoost": joblib.load(ARTIFACTS_DIR / "xgboost.joblib"),
        "LSTM": keras.models.load_model(ARTIFACTS_DIR / "lstm_model.keras"),
        "metadata": metadata,
    }


def _prepare_inference_features(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, float]:
    ind_df = compute_indicators_df(df)
    c = ind_df["close"]
    feat = pd.DataFrame(index=ind_df.index)
    feat["ret_1d"] = c.pct_change(1)
    feat["ret_5d"] = c.pct_change(5)
    feat["ret_10d"] = c.pct_change(10)
    feat["sma_ratio"] = (ind_df["sma_20"] / ind_df["sma_50"].replace(0, np.nan)) - 1.0
    feat["ema_ratio"] = (ind_df["ema_12"] / ind_df["ema_26"].replace(0, np.nan)) - 1.0
    feat["rsi_norm"] = (ind_df["rsi_14"] - 50.0) / 50.0
    feat["macd_norm"] = ind_df["macd"] / c.replace(0, np.nan)
    bb_span = (ind_df["bb_upper"] - ind_df["bb_lower"]).replace(0, np.nan)
    feat["bb_pos"] = (c - ind_df["bb_lower"]) / bb_span
    feat["atr_pct"] = ind_df["atr_14"] / c.replace(0, np.nan)
    feat["vol_20"] = ind_df["volatility_20"] / 100.0
    feat["vwap_diff"] = (c / ind_df["vwap_20"].replace(0, np.nan)) - 1.0
    vol_ma = ind_df["volume"].rolling(20).mean().replace(0, np.nan)
    feat["vol_ratio"] = (ind_df["volume"] / vol_ma).clip(0, 5)
    feat = feat.replace([np.inf, -np.inf], np.nan).dropna()

    if len(feat) < SEQUENCE_LENGTH + 2:
        raise ValueError(f"Need at least {SEQUENCE_LENGTH + 2} clean feature rows for LSTM & ensemble inference.")

    bundle = load_trained_models()
    scaler = bundle["scaler"]
    X_all = scaler.transform(feat[FEATURE_COLUMNS].values)
    X_last = X_all[-1:]
    X_seq = X_all[-SEQUENCE_LENGTH:].reshape(1, SEQUENCE_LENGTH, len(FEATURE_COLUMNS)).astype(np.float32)
    current_price = float(c.iloc[-1])
    return X_last, X_seq, current_price


def sync_model_performance_to_db(db: Session) -> List[ModelPerformance]:
    bundle = load_trained_models()
    meta = bundle["metadata"]
    version = meta["model_version"]
    existing = db.query(ModelPerformance).filter(ModelPerformance.model_version == version).all()
    if existing:
        return existing

    rows = []
    for model_name, metrics in meta["metrics"].items():
        row = ModelPerformance(
            model_name=model_name,
            model_version=version,
            mae=metrics["mae"],
            rmse=metrics["rmse"],
            mape=metrics["mape"],
            directional_accuracy=metrics["directional_accuracy"],
            sample_count=meta["test_samples"],
            metadata_json={"horizon_days": meta["horizon_days"], "residual_std": meta["residual_std"].get(model_name)},
        )
        db.add(row)
        rows.append(row)
    db.commit()
    return rows


def generate_forecast(db: Session, symbol: str, horizon_days: int = HORIZON_DAYS) -> Dict[str, Any]:
    if horizon_days not in (1, 5, 10, 20):
        raise ValueError("Supported prediction horizons are 1, 5, 10, or 20 trading days.")

    df, meta = get_ohlcv_dataframe(db, symbol, period="2y")
    if df.empty or len(df) < 80:
        raise ValueError(f"Insufficient validated historical data for {symbol} to generate a reliable forecast.")

    bundle = load_trained_models()
    model_meta = bundle["metadata"]
    X_last, X_seq, current_price = _prepare_inference_features(df)

    # Base 5-day return predictions from each trained model
    raw_5d = {
        "Random Forest": float(bundle["Random Forest"].predict(X_last)[0]),
        "XGBoost": float(bundle["XGBoost"].predict(X_last)[0]),
        "LSTM": float(bundle["LSTM"].predict(X_seq, verbose=0).flatten()[0]),
        "Linear Regression": float(bundle["Linear Regression"].predict(X_last)[0]),
    }

    # Scale horizon smoothly from 5-day trained base (sqrt-time scaling for variance/return horizon awareness)
    scale_factor = horizon_days / float(HORIZON_DAYS)
    model_outputs: List[Dict[str, Any]] = []
    weighted_rets = []
    weights = []

    metrics_map = model_meta["metrics"]
    resid_map = model_meta["residual_std"]

    for name, pred_5d in raw_5d.items():
        scaled_ret = float(np.clip(pred_5d * scale_factor, -0.25, 0.25))
        pred_price = current_price * (1.0 + scaled_ret)
        dir_acc = metrics_map[name]["directional_accuracy"]
        rmse = metrics_map[name]["rmse"]
        w = max(dir_acc / 100.0, 0.1) / max(rmse, 0.01)
        weighted_rets.append(scaled_ret)
        weights.append(w)

        model_outputs.append({
            "model_name": name,
            "predicted_return_pct": round(scaled_ret * 100.0, 2),
            "predicted_price": round(pred_price, 2),
            "directional_accuracy_pct": dir_acc,
            "rmse": rmse,
            "mae": metrics_map[name]["mae"],
        })

    w_arr = np.array(weights) / np.sum(weights)
    ensemble_ret = float(np.dot(w_arr, weighted_rets))
    ensemble_price = current_price * (1.0 + ensemble_ret)

    # Uncertainty from cross-model dispersion + historical out-of-sample residual std scaled by sqrt(horizon/5)
    model_dispersion = float(np.std(weighted_rets))
    avg_resid = float(np.mean(list(resid_map.values()))) * np.sqrt(scale_factor)
    combined_sigma = float(np.sqrt(model_dispersion ** 2 + avg_resid ** 2))
    lower_ret = ensemble_ret - 1.645 * combined_sigma
    upper_ret = ensemble_ret + 1.645 * combined_sigma
    lower_price = max(0.01, current_price * (1.0 + lower_ret))
    upper_price = current_price * (1.0 + upper_ret)

    # Confidence score: higher agreement + higher directional accuracy -> higher confidence (capped responsibly at 88%)
    agreement = max(0.0, 1.0 - (model_dispersion / 0.03))
    avg_dir = float(np.mean([m["directional_accuracy_pct"] for m in model_outputs]))
    confidence_score = round(float(np.clip(0.45 * agreement + 0.55 * (avg_dir / 100.0), 0.25, 0.88)) * 100.0, 1)

    direction_word = "upward" if ensemble_ret > 0.003 else ("downward" if ensemble_ret < -0.003 else "mostly flat")
    explanation = (
        f"Across 4 trained models (Random Forest, XGBoost, LSTM, Linear Regression), the weighted estimate points to a "
        f"{direction_word} move of {ensemble_ret * 100:+.2f}% over the next {horizon_days} trading day(s), with a statistical "
        f"90% range of ₹{lower_price:,.2f} to ₹{upper_price:,.2f}. This is a probabilistic estimate based on past price patterns—not a guaranteed future price."
    )

    inst = meta["instrument"]
    sync_model_performance_to_db(db)

    pred_rec = Prediction(
        instrument_id=inst.id,
        horizon_days=horizon_days,
        current_price=round(current_price, 2),
        ensemble_predicted_price=round(ensemble_price, 2),
        ensemble_return_pct=round(ensemble_ret * 100.0, 2),
        confidence_score=confidence_score,
        lower_bound=round(lower_price, 2),
        upper_bound=round(upper_price, 2),
        model_outputs=model_outputs,
        explanation=explanation,
        data_mode=meta["data_mode"],
        model_version=model_meta["model_version"],
    )
    db.add(pred_rec)
    db.commit()
    db.refresh(pred_rec)

    record_provenance(
        db,
        entity_type="prediction",
        entity_ref=f"{inst.symbol}:{horizon_days}d",
        data_source=meta["source"],
        retrieval_timestamp=datetime.now(timezone.utc),
        data_version=f"bars-{len(df)}",
        model_version=model_meta["model_version"],
        feature_version="ta-features-v1.0",
        payload={"ensemble_price": round(ensemble_price, 2), "confidence": confidence_score},
    )
    append_audit_event(
        db,
        event_type="PREDICTION_GENERATED",
        actor="forecasting_engine",
        summary=f"Generated {horizon_days}d forecast for {inst.symbol}: ₹{ensemble_price:,.2f} ({ensemble_ret*100:+.2f}%)",
        payload={"symbol": inst.symbol, "horizon_days": horizon_days, "model_version": model_meta["model_version"]},
    )

    return {
        "prediction_id": pred_rec.id,
        "symbol": inst.symbol,
        "display_symbol": inst.display_symbol,
        "horizon_days": horizon_days,
        "current_price": round(current_price, 2),
        "ensemble_predicted_price": round(ensemble_price, 2),
        "ensemble_return_pct": round(ensemble_ret * 100.0, 2),
        "confidence_score": confidence_score,
        "prediction_band": {
            "lower_bound": round(lower_price, 2),
            "upper_bound": round(upper_price, 2),
            "level": "90% statistical interval",
        },
        "models": model_outputs,
        "model_version": model_meta["model_version"],
        "data_mode": meta["data_mode"],
        "explanation": explanation,
        "disclaimer": "Forecasts reflect historical statistical patterns and model uncertainty. Future stock prices are never guaranteed.",
    }
