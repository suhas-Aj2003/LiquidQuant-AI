from __future__ import annotations

import math
from typing import Any, Dict, List
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.db.models import PropagationDelayEstimate
from app.services.dependency_network import NETWORK_SYMBOLS
from app.services.market_data import get_ohlcv_dataframe
from app.services.market_regime import detect_market_regime

MAX_LAG_DAYS = 10
MIN_SAMPLES_FOR_DELAY = 35


def estimate_propagation_delays(
    db: Session,
    *,
    source_symbol: str = "HDFCBANK.NS",
    target_symbols: List[str] | None = None,
) -> Dict[str, Any]:
    norm_src = source_symbol.strip().upper()
    if "." not in norm_src and not norm_src.startswith("^"):
        norm_src = f"{norm_src}.NS"

    src_df, _ = get_ohlcv_dataframe(db, norm_src, period="2y")
    src_ret = src_df["close"].pct_change().dropna()

    regime = detect_market_regime(db, "^NSEI")
    regime_label = regime["regime_label"]

    candidates = target_symbols or [s for s, _ in NETWORK_SYMBOLS if s != norm_src][:7]
    results: List[Dict[str, Any]] = []

    # Condition samples by volatility regime when enough observations exist
    src_vol20 = src_ret.rolling(20).std()
    median_vol = float(src_vol20.median()) if len(src_vol20.dropna()) > 0 else 0.015
    high_vol_regime = regime_label in ("High Volatility", "Stress", "Bearish")

    for tgt in candidates:
        try:
            tgt_df, _ = get_ohlcv_dataframe(db, tgt, period="2y")
            tgt_ret = tgt_df["close"].pct_change().dropna()
        except Exception:
            continue

        aligned = pd.concat([src_ret.rename("src"), tgt_ret.rename("tgt")], axis=1).dropna()
        if len(aligned) > 90:
            vol_series = aligned["src"].rolling(20).std()
            mask = (vol_series >= median_vol * 0.9) if high_vol_regime else (vol_series <= median_vol * 1.25)
            cond_df = aligned[mask.fillna(False)]
            if len(cond_df) >= MIN_SAMPLES_FOR_DELAY:
                aligned = cond_df

        n_samples = len(aligned)
        if n_samples < MIN_SAMPLES_FOR_DELAY:
            expl = (
                f"Insufficient historical evidence ({n_samples} overlapping days < {MIN_SAMPLES_FOR_DELAY} required) "
                f"to reliably estimate propagation delay from {norm_src.replace('.NS', '')} to {tgt.replace('.NS', '')}."
            )
            rec = PropagationDelayEstimate(
                source_symbol=norm_src,
                target_symbol=tgt,
                delay_min_days=None,
                delay_max_days=None,
                peak_lag_days=None,
                dependency_strength=0.0,
                regime_context=regime_label,
                uncertainty_score=1.0,
                evidence_sufficient=False,
                historical_sample_count=n_samples,
                explanation=expl,
            )
            db.add(rec)
            results.append({
                "source_symbol": norm_src,
                "target_symbol": tgt,
                "target_label": tgt.replace(".NS", ""),
                "evidence_sufficient": False,
                "delay_window": "Unavailable (insufficient evidence)",
                "delay_min_days": None,
                "delay_max_days": None,
                "peak_lag_days": None,
                "dependency_strength": 0.0,
                "uncertainty_score": 1.0,
                "historical_sample_count": n_samples,
                "lag_profile": [],
                "explanation": expl,
            })
            continue

        # Empirical cross-correlation at lags k=0..10 (source at t -> target at t+k)
        lag_corrs = []
        sig_threshold = 1.96 / math.sqrt(n_samples)
        for lag in range(0, MAX_LAG_DAYS + 1):
            s_shifted = aligned["src"].shift(lag)
            corr_val = float(s_shifted.corr(aligned["tgt"]))
            if np.isnan(corr_val):
                corr_val = 0.0
            lag_corrs.append({"lag_days": lag, "correlation": round(corr_val, 3), "abs_corr": abs(corr_val)})

        best = max(lag_corrs, key=lambda x: x["abs_corr"])
        peak_strength = best["abs_corr"]

        if peak_strength < sig_threshold:
            expl = (
                f"No statistically significant lag relationship detected between {norm_src.replace('.NS', '')} and "
                f"{tgt.replace('.NS', '')} (peak |r|={peak_strength:.2f} < threshold {sig_threshold:.2f} over {n_samples} days)."
            )
            rec = PropagationDelayEstimate(
                source_symbol=norm_src,
                target_symbol=tgt,
                delay_min_days=None,
                delay_max_days=None,
                peak_lag_days=None,
                dependency_strength=round(peak_strength, 3),
                regime_context=regime_label,
                uncertainty_score=0.92,
                evidence_sufficient=False,
                historical_sample_count=n_samples,
                explanation=expl,
            )
            db.add(rec)
            results.append({
                "source_symbol": norm_src,
                "target_symbol": tgt,
                "target_label": tgt.replace(".NS", ""),
                "evidence_sufficient": False,
                "delay_window": "Unreliable / No statistically significant lag",
                "delay_min_days": None,
                "delay_max_days": None,
                "peak_lag_days": None,
                "dependency_strength": round(peak_strength, 3),
                "uncertainty_score": 0.92,
                "historical_sample_count": n_samples,
                "lag_profile": lag_corrs,
                "explanation": expl,
            })
            continue

        qualifying_lags = [lc["lag_days"] for lc in lag_corrs if lc["abs_corr"] >= max(sig_threshold, peak_strength * 0.68)]
        d_min = min(qualifying_lags)
        d_max = max(qualifying_lags)
        # Uncertainty reflects width of lag window & closeness to significance threshold
        spread_unc = (d_max - d_min) / float(MAX_LAG_DAYS)
        signal_unc = max(0.0, 1.0 - (peak_strength / max(sig_threshold * 2.5, 0.35)))
        uncertainty = round(float(np.clip(0.5 * spread_unc + 0.5 * signal_unc, 0.12, 0.90)), 2)

        expl = (
            f"Historical evidence ({n_samples} {regime_label}-conditioned trading days) shows shocks in "
            f"{norm_src.replace('.NS', '')} tend to reach {tgt.replace('.NS', '')} within {d_min}–{d_max} trading day(s) "
            f"(peak at day {best['lag_days']}, |r|={peak_strength:.2f}, uncertainty {uncertainty*100:.0f}%)."
        )
        rec = PropagationDelayEstimate(
            source_symbol=norm_src,
            target_symbol=tgt,
            delay_min_days=d_min,
            delay_max_days=d_max,
            peak_lag_days=best["lag_days"],
            dependency_strength=round(peak_strength, 3),
            regime_context=regime_label,
            uncertainty_score=uncertainty,
            evidence_sufficient=True,
            historical_sample_count=n_samples,
            explanation=expl,
        )
        db.add(rec)
        results.append({
            "source_symbol": norm_src,
            "target_symbol": tgt,
            "target_label": tgt.replace(".NS", ""),
            "evidence_sufficient": True,
            "delay_window": f"{d_min}–{d_max} trading day(s)",
            "delay_min_days": d_min,
            "delay_max_days": d_max,
            "peak_lag_days": best["lag_days"],
            "dependency_strength": round(peak_strength, 3),
            "uncertainty_score": uncertainty,
            "historical_sample_count": n_samples,
            "lag_profile": lag_corrs,
            "explanation": expl,
        })

    db.commit()
    return {
        "source_symbol": norm_src,
        "regime_context": regime_label,
        "estimates": results,
        "methodology": "Regime-conditioned cross-correlation lag windowing with Fisher standard-error significance testing.",
    }
