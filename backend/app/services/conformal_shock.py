from __future__ import annotations

import math
from typing import Any, Dict
import numpy as np
from sqlalchemy.orm import Session

from app.db.models import ConformalInterval
from app.services.audit_log import append_audit_event
from app.services.market_data import get_ohlcv_dataframe
from app.services.market_regime import detect_market_regime


def compute_conformal_shock_bands(
    db: Session,
    *,
    symbol: str,
    shock_pct: float = -10.0,
    coverage_level: float = 0.90,
) -> Dict[str, Any]:
    if not (0.70 <= coverage_level <= 0.98):
        raise ValueError("Coverage level must be between 0.70 and 0.98.")

    df, meta = get_ohlcv_dataframe(db, symbol, period="2y")
    if len(df) < 90:
        raise ValueError(f"Insufficient historical bars for {symbol} to calibrate conformal prediction bands.")

    closes = df["close"].values
    # 5-day rolling returns (%)
    rets_5d = ((closes[5:] / closes[:-5]) - 1.0) * 100.0
    # Rolling 20-day volatility proxy for conditional point expectation
    daily_rets = np.diff(closes) / closes[:-1]
    vol_5d = np.array([np.std(daily_rets[max(0, i - 20) : i + 1]) * np.sqrt(5.0) * 100.0 for i in range(5, len(daily_rets) + 1)])

    min_len = min(len(rets_5d), len(vol_5d))
    rets_5d = rets_5d[-min_len:]
    vol_5d = vol_5d[-min_len:]

    # Split conformal calibration: first 70% calibration, last 30% validation coverage check
    split_idx = int(min_len * 0.7)
    cal_y = rets_5d[:split_idx]
    cal_hat = -0.5 * vol_5d[:split_idx]  # conservative downside baseline
    nonconformity = np.abs(cal_y - cal_hat)

    n_cal = len(nonconformity)
    q_level = min(1.0, math.ceil((n_cal + 1) * coverage_level) / n_cal)
    q_radius = float(np.quantile(nonconformity, q_level))

    # Empirical holdout coverage validation
    val_y = rets_5d[split_idx:]
    val_hat = -0.5 * vol_5d[split_idx:]
    covered = np.abs(val_y - val_hat) <= q_radius
    empirical_cov = float(np.mean(covered)) if len(covered) > 0 else coverage_level

    # Current shock-conditioned point loss estimate
    curr_vol_scale = float(vol_5d[-1] / max(np.mean(vol_5d), 1.0))
    point_loss_pct = round(shock_pct * min(1.5, max(0.75, curr_vol_scale)), 2)
    lower_loss_pct = round(point_loss_pct - q_radius, 2)
    upper_loss_pct = round(point_loss_pct + q_radius, 2)
    width_pct = round(upper_loss_pct - lower_loss_pct, 2)

    regime = detect_market_regime(db, "^NSEI")
    anomalies = meta.get("anomalies", [])

    # Gated action decision engine
    reasons = []
    if anomalies:
        gate_status = "Further analysis required"
        reasons.append(f"Data quality flags present: {'; '.join(anomalies)}")
    elif width_pct > 18.0 or abs(lower_loss_pct) > 22.0:
        gate_status = "Action blocked"
        reasons.append(
            f"Uncertainty band width ({width_pct:.1f}%) or worst-case tail loss ({lower_loss_pct:.1f}%) exceeds safety ceiling."
        )
    elif regime["regime_label"] in ("Stress", "High Volatility") or width_pct > 12.0 or empirical_cov < (coverage_level - 0.12):
        gate_status = "Action restricted"
        reasons.append(
            f"Market regime is '{regime['regime_label']}' with band width {width_pct:.1f}% and empirical coverage {empirical_cov*100:.1f}%."
        )
    else:
        gate_status = "Action allowed"
        reasons.append(
            f"Uncertainty width ({width_pct:.1f}%) and empirical calibration ({empirical_cov*100:.1f}%) are within acceptable limits."
        )

    gate_reason = " ".join(reasons)
    inst = meta["instrument"]

    rec = ConformalInterval(
        symbol=inst.symbol,
        coverage_level=coverage_level,
        point_loss_estimate_pct=point_loss_pct,
        lower_loss_pct=lower_loss_pct,
        upper_loss_pct=upper_loss_pct,
        interval_width_pct=width_pct,
        empirical_coverage=round(empirical_cov, 4),
        gate_status=gate_status,
        gate_reason=gate_reason,
    )
    db.add(rec)
    db.commit()

    append_audit_event(
        db,
        event_type="CONFORMAL_GATE_EVALUATED",
        actor="conformal_shock_engine",
        summary=f"{inst.symbol} conformal gate -> {gate_status} (band [{lower_loss_pct:.1f}%, {upper_loss_pct:.1f}%])",
        payload={"symbol": inst.symbol, "gate_status": gate_status, "coverage": coverage_level},
    )

    return {
        "symbol": inst.symbol,
        "display_symbol": inst.display_symbol,
        "coverage_level_pct": round(coverage_level * 100.0, 1),
        "empirical_holdout_coverage_pct": round(empirical_cov * 100.0, 1),
        "calibration_samples": n_cal,
        "point_loss_estimate_pct": point_loss_pct,
        "lower_loss_pct": lower_loss_pct,
        "upper_loss_pct": upper_loss_pct,
        "interval_width_pct": width_pct,
        "conformal_radius_pct": round(q_radius, 2),
        "market_regime": regime["regime_label"],
        "gate_status": gate_status,
        "gate_reason": gate_reason,
        "beginner_explanation": (
            f"Under a {shock_pct:+.1f}% market shock, {inst.display_symbol} could plausibly drop between "
            f"{abs(upper_loss_pct):.1f}% and {abs(lower_loss_pct):.1f}% ({coverage_level*100:.0f}% calibrated band). "
            f"Because of this risk level, the safety gate status is '{gate_status}'."
        ),
        "disclaimer": "Conformal intervals are calibrated from past volatility and do not guarantee protection against unprecedented market crashes.",
    }
