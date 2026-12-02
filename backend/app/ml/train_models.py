"""
Train and persist the 4 forecasting models required by Feature 2:
1. Random Forest Regressor
2. XGBoost Regressor
3. LSTM Neural Network (TensorFlow/Keras)
4. Linear Regression (Ridge-stabilized OLS pipeline)

All models predict 5-trading-day forward log/percentage return using strictly causal
technical & statistical features computed from real NSE historical OHLCV bars.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import joblib
import numpy as np
import pandas as pd
import yfinance as yf
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.preprocessing import StandardScaler
from tensorflow import keras
from xgboost import XGBRegressor

from app.services.market_data import validate_and_clean_ohlcv
from app.services.technical_indicators import compute_indicators_df

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

TRAINING_UNIVERSE = [
    "RELIANCE.NS",
    "TCS.NS",
    "HDFCBANK.NS",
    "INFY.NS",
    "ICICIBANK.NS",
    "SBIN.NS",
    "ITC.NS",
    "LT.NS",
]

FEATURE_COLUMNS = [
    "ret_1d",
    "ret_5d",
    "ret_10d",
    "sma_ratio",
    "ema_ratio",
    "rsi_norm",
    "macd_norm",
    "bb_pos",
    "atr_pct",
    "vol_20",
    "vwap_diff",
    "vol_ratio",
]

SEQUENCE_LENGTH = 15
HORIZON_DAYS = 5
MODEL_VERSION = "v1.0.0"


def build_feature_matrix(ind_df: pd.DataFrame) -> pd.DataFrame:
    df = ind_df.copy()
    c = df["close"]
    feat = pd.DataFrame(index=df.index)
    feat["ret_1d"] = c.pct_change(1)
    feat["ret_5d"] = c.pct_change(5)
    feat["ret_10d"] = c.pct_change(10)
    feat["sma_ratio"] = (df["sma_20"] / df["sma_50"].replace(0, np.nan)) - 1.0
    feat["ema_ratio"] = (df["ema_12"] / df["ema_26"].replace(0, np.nan)) - 1.0
    feat["rsi_norm"] = (df["rsi_14"] - 50.0) / 50.0
    feat["macd_norm"] = df["macd"] / c.replace(0, np.nan)
    bb_span = (df["bb_upper"] - df["bb_lower"]).replace(0, np.nan)
    feat["bb_pos"] = (c - df["bb_lower"]) / bb_span
    feat["atr_pct"] = df["atr_14"] / c.replace(0, np.nan)
    feat["vol_20"] = df["volatility_20"] / 100.0
    feat["vwap_diff"] = (c / df["vwap_20"].replace(0, np.nan)) - 1.0
    vol_ma = df["volume"].rolling(20).mean().replace(0, np.nan)
    feat["vol_ratio"] = (df["volume"] / vol_ma).clip(0, 5)
    feat["target_5d_ret"] = (c.shift(-HORIZON_DAYS) / c) - 1.0
    feat = feat.replace([np.inf, -np.inf], np.nan).dropna()
    return feat


def _build_sequences(X_scaled: np.ndarray, y: np.ndarray, seq_len: int = SEQUENCE_LENGTH) -> Tuple[np.ndarray, np.ndarray]:
    xs, ys = [], []
    for i in range(seq_len, len(X_scaled)):
        xs.append(X_scaled[i - seq_len : i])
        ys.append(y[i])
    return np.array(xs, dtype=np.float32), np.array(ys, dtype=np.float32)


def _eval_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    denom = np.maximum(np.abs(y_true), 0.005)
    mape = float(np.mean(np.abs(y_true - y_pred) / denom) * 100.0)
    dir_acc = float(np.mean((y_true >= 0) == (y_pred >= 0)) * 100.0)
    return {
        "mae": round(mae, 5),
        "rmse": round(rmse, 5),
        "mape": round(min(mape, 999.0), 2),
        "directional_accuracy": round(dir_acc, 2),
    }


def train_all_models() -> Dict[str, Dict]:
    frames: List[pd.DataFrame] = []
    seq_train_X, seq_train_y = [], []
    seq_test_X, seq_test_y = [], []
    data_sources_used = []

    raw_frames_by_symbol: Dict[str, pd.DataFrame] = {}
    for sym in TRAINING_UNIVERSE:
        try:
            raw = yf.Ticker(sym).history(period="5y", interval="1d", auto_adjust=True)
            cleaned, _ = validate_and_clean_ohlcv(raw)
            if len(cleaned) > 120:
                cleaned = cleaned.rename(columns=str.lower)
                ind = compute_indicators_df(cleaned)
                feat = build_feature_matrix(ind)
                if len(feat) > 60:
                    raw_frames_by_symbol[sym] = feat
                    data_sources_used.append(sym)
        except Exception as exc:
            print(f"Skipping {sym} during training due to fetch issue: {exc}")

    if not raw_frames_by_symbol:
        raise RuntimeError("Could not fetch real NSE market history from yfinance for model training.")

    # Chronological 80/20 split per stock so there is zero future leakage
    train_parts, test_parts = [], []
    for sym, feat in raw_frames_by_symbol.items():
        split_idx = int(len(feat) * 0.8)
        train_parts.append(feat.iloc[:split_idx])
        test_parts.append(feat.iloc[split_idx:])

    train_df = pd.concat(train_parts, axis=0)
    test_df = pd.concat(test_parts, axis=0)

    scaler = StandardScaler()
    X_train = scaler.fit_transform(train_df[FEATURE_COLUMNS].values)
    y_train = train_df["target_5d_ret"].values
    X_test = scaler.transform(test_df[FEATURE_COLUMNS].values)
    y_test = test_df["target_5d_ret"].values

    # Build LSTM sequences per stock
    for sym, feat in raw_frames_by_symbol.items():
        split_idx = int(len(feat) * 0.8)
        X_s = scaler.transform(feat[FEATURE_COLUMNS].values)
        y_s = feat["target_5d_ret"].values
        sx_tr, sy_tr = _build_sequences(X_s[:split_idx], y_s[:split_idx], SEQUENCE_LENGTH)
        sx_te, sy_te = _build_sequences(X_s[split_idx:], y_s[split_idx:], SEQUENCE_LENGTH)
        if len(sx_tr) > 0:
            seq_train_X.append(sx_tr)
            seq_train_y.append(sy_tr)
        if len(sx_te) > 0:
            seq_test_X.append(sx_te)
            seq_test_y.append(sy_te)

    X_seq_train = np.concatenate(seq_train_X, axis=0)
    y_seq_train = np.concatenate(seq_train_y, axis=0)
    X_seq_test = np.concatenate(seq_test_X, axis=0)
    y_seq_test = np.concatenate(seq_test_y, axis=0)

    # 1. Linear Regression (Ridge with alpha=1.0 for numerical stability)
    lr_model = Ridge(alpha=1.0, random_state=42)
    lr_model.fit(X_train, y_train)
    lr_pred = lr_model.predict(X_test)
    lr_metrics = _eval_metrics(y_test, lr_pred)

    # 2. Random Forest
    rf_model = RandomForestRegressor(
        n_estimators=160,
        max_depth=8,
        min_samples_leaf=10,
        random_state=42,
        n_jobs=-1,
    )
    rf_model.fit(X_train, y_train)
    rf_pred = rf_model.predict(X_test)
    rf_metrics = _eval_metrics(y_test, rf_pred)

    # 3. XGBoost
    xgb_model = XGBRegressor(
        n_estimators=180,
        max_depth=4,
        learning_rate=0.04,
        subsample=0.85,
        colsample_bytree=0.85,
        reg_lambda=2.0,
        random_state=42,
        n_jobs=-1,
    )
    xgb_model.fit(X_train, y_train)
    xgb_pred = xgb_model.predict(X_test)
    xgb_metrics = _eval_metrics(y_test, xgb_pred)

    # 4. LSTM (Keras)
    keras.utils.set_random_seed(42)
    lstm_model = keras.Sequential([
        keras.layers.Input(shape=(SEQUENCE_LENGTH, len(FEATURE_COLUMNS))),
        keras.layers.LSTM(32, return_sequences=False, dropout=0.15),
        keras.layers.Dense(16, activation="relu"),
        keras.layers.Dense(1),
    ])
    lstm_model.compile(optimizer=keras.optimizers.Adam(learning_rate=1e-3), loss="huber")
    early_stop = keras.callbacks.EarlyStopping(monitor="val_loss", patience=3, restore_best_weights=True)
    lstm_model.fit(
        X_seq_train,
        y_seq_train,
        validation_split=0.15,
        epochs=14,
        batch_size=64,
        callbacks=[early_stop],
        verbose=0,
    )
    lstm_pred = lstm_model.predict(X_seq_test, verbose=0).flatten()
    lstm_metrics = _eval_metrics(y_seq_test, lstm_pred)

    # Save all artifacts
    joblib.dump(scaler, ARTIFACTS_DIR / "scaler.joblib")
    joblib.dump(lr_model, ARTIFACTS_DIR / "linear_regression.joblib")
    joblib.dump(rf_model, ARTIFACTS_DIR / "random_forest.joblib")
    joblib.dump(xgb_model, ARTIFACTS_DIR / "xgboost.joblib")
    lstm_model.save(ARTIFACTS_DIR / "lstm_model.keras")

    metadata = {
        "model_version": MODEL_VERSION,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "horizon_days": HORIZON_DAYS,
        "sequence_length": SEQUENCE_LENGTH,
        "feature_columns": FEATURE_COLUMNS,
        "training_symbols": data_sources_used,
        "train_samples": int(len(X_train)),
        "test_samples": int(len(X_test)),
        "metrics": {
            "Random Forest": rf_metrics,
            "XGBoost": xgb_metrics,
            "LSTM": lstm_metrics,
            "Linear Regression": lr_metrics,
        },
        "residual_std": {
            "Random Forest": round(float(np.std(y_test - rf_pred)), 5),
            "XGBoost": round(float(np.std(y_test - xgb_pred)), 5),
            "LSTM": round(float(np.std(y_seq_test - lstm_pred)), 5),
            "Linear Regression": round(float(np.std(y_test - lr_pred)), 5),
        },
    }
    (ARTIFACTS_DIR / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


if __name__ == "__main__":
    meta = train_all_models()
    print(json.dumps(meta, indent=2))
