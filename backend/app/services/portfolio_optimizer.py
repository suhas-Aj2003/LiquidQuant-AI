from __future__ import annotations

from typing import Any, Dict, List
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sqlalchemy.orm import Session

from app.services.market_data import get_ohlcv_dataframe

DEFAULT_OPT_SYMBOLS = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ITC.NS", "SUNPHARMA.NS"]


def optimize_portfolio(
    db: Session,
    *,
    symbols: List[str] | None = None,
    objective: str = "max_sharpe",
    max_weight_per_asset: float = 0.35,
    min_weight_per_asset: float = 0.05,
    risk_free_rate: float = 0.065,
) -> Dict[str, Any]:
    chosen = symbols or DEFAULT_OPT_SYMBOLS
    if len(chosen) < 2:
        raise ValueError("Select at least 2 stocks for portfolio optimization.")
    if min_weight_per_asset * len(chosen) > 1.0:
        min_weight_per_asset = round(0.5 / len(chosen), 3)

    price_series = {}
    for sym in chosen:
        df, _ = get_ohlcv_dataframe(db, sym, period="1y")
        if not df.empty:
            price_series[sym] = df["close"]

    aligned = pd.DataFrame(price_series).dropna()
    if len(aligned) < 40 or aligned.shape[1] < 2:
        raise ValueError("Insufficient overlapping historical price bars to optimize portfolio.")

    returns = aligned.pct_change().dropna()
    mu = returns.mean().values * 252.0
    cov = returns.cov().values * 252.0
    n = len(aligned.columns)

    def port_stats(w: np.ndarray):
        ret = float(np.dot(w, mu))
        vol = float(np.sqrt(np.dot(w.T, np.dot(cov, w))))
        sharpe = (ret - risk_free_rate) / max(vol, 1e-6)
        return ret, vol, sharpe

    if objective == "min_volatility":
        obj_fn = lambda w: port_stats(w)[1]
    elif objective == "risk_parity":
        def obj_fn(w):
            vol = port_stats(w)[1]
            mrc = np.dot(cov, w) / max(vol, 1e-6)
            rc = w * mrc
            target = vol / n
            return float(np.sum((rc - target) ** 2))
    else:  # max_sharpe
        obj_fn = lambda w: -port_stats(w)[2]

    bounds = tuple((min_weight_per_asset, max_weight_per_asset) for _ in range(n))
    constraints = ({"type": "eq", "fun": lambda w: np.sum(w) - 1.0},)
    init_w = np.array([1.0 / n] * n)

    res = minimize(obj_fn, init_w, method="SLSQP", bounds=bounds, constraints=constraints)
    opt_w = res.x if res.success else init_w
    opt_w = np.clip(opt_w, 0.0, 1.0)
    opt_w = opt_w / opt_w.sum()

    exp_ret, exp_vol, sharpe = port_stats(opt_w)
    corr_mat = returns.corr()
    avg_corr = float((corr_mat.values.sum() - n) / max(n * (n - 1), 1))

    # Efficient frontier sample points for visualization
    frontier = []
    for target_alpha in np.linspace(0.0, 1.0, 8):
        min_v_res = minimize(
            lambda w: port_stats(w)[1] - target_alpha * 0.25 * port_stats(w)[0],
            init_w,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
        )
        fw = min_v_res.x if min_v_res.success else opt_w
        fr, fv, fs = port_stats(fw)
        frontier.append({
            "expected_return_pct": round(fr * 100.0, 2),
            "volatility_pct": round(fv * 100.0, 2),
            "sharpe": round(fs, 2),
        })

    allocations = []
    for idx, sym in enumerate(aligned.columns):
        w_pct = round(float(opt_w[idx] * 100.0), 2)
        allocations.append({
            "symbol": sym,
            "weight_pct": w_pct,
            "annual_return_pct": round(float(mu[idx] * 100.0), 2),
            "annual_volatility_pct": round(float(np.sqrt(cov[idx, idx]) * 100.0), 2),
        })

    vol_label = "Low Risk" if exp_vol < 0.16 else ("Moderate Risk" if exp_vol < 0.24 else "High Risk")
    explanation = (
        f"Using {objective.replace('_', ' ')} mathematical optimization with a {max_weight_per_asset*100:.0f}% per-stock cap, "
        f"this mix achieves an estimated yearly fluctuation (volatility) of {exp_vol*100:.1f}% ({vol_label}) and historical "
        f"average return of {exp_ret*100:.1f}%. Average stock correlation is {avg_corr:.2f}, helping cushion single-stock drops."
    )

    return {
        "objective": objective,
        "expected_return_pct": round(exp_ret * 100.0, 2),
        "expected_volatility_pct": round(exp_vol * 100.0, 2),
        "sharpe_ratio": round(sharpe, 2),
        "average_pairwise_correlation": round(avg_corr, 3),
        "volatility_label": vol_label,
        "allocations": sorted(allocations, key=lambda x: x["weight_pct"], reverse=True),
        "efficient_frontier": frontier,
        "explanation": explanation,
        "disclaimer": "Optimization uses historical returns and covariances; past relationships can change during market shocks.",
    }
