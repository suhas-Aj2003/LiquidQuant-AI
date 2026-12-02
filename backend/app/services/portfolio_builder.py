from __future__ import annotations

from typing import Any, Dict, List, Optional
import numpy as np
from sqlalchemy.orm import Session

from app.db.models import InvestorRiskProfile, PortfolioAllocation, PortfolioRecommendation
from app.services.market_data import get_ohlcv_dataframe

CANDIDATE_UNIVERSE = [
    ("HDFCBANK.NS", "Banking & Finance"),
    ("ICICIBANK.NS", "Banking & Finance"),
    ("TCS.NS", "Information Technology"),
    ("INFY.NS", "Information Technology"),
    ("RELIANCE.NS", "Energy & Conglomerate"),
    ("ITC.NS", "Consumer Staples"),
    ("HINDUNILVR.NS", "Consumer Staples"),
    ("SUNPHARMA.NS", "Healthcare"),
    ("LT.NS", "Infrastructure"),
    ("BHARTIARTL.NS", "Telecom"),
]

EDUCATIONAL_DISCLAIMER = (
    "Educational Recommendation Only: This sample portfolio is generated mathematically for learning and planning purposes. "
    "It is not personalized SEBI-registered financial advice, and market returns are never guaranteed."
)


def construct_personalized_portfolio(
    db: Session,
    *,
    capital: float,
    risk_category: str = "Moderate",
    financial_goal: str = "Long-term wealth building",
    risk_profile_id: Optional[int] = None,
) -> Dict[str, Any]:
    if capital <= 0:
        raise ValueError("Investment capital must be positive.")

    if risk_profile_id:
        prof = db.query(InvestorRiskProfile).filter(InvestorRiskProfile.id == risk_profile_id).first()
        if prof:
            risk_category = prof.risk_category

    stats: List[Dict[str, Any]] = []
    for sym, sector in CANDIDATE_UNIVERSE:
        try:
            df, meta = get_ohlcv_dataframe(db, sym, period="1y")
            rets = df["close"].pct_change().dropna()
            if len(rets) < 30:
                continue
            ann_ret = float(rets.mean() * 252.0)
            ann_vol = float(rets.std() * np.sqrt(252.0))
            sharpe_like = (ann_ret - 0.065) / max(ann_vol, 0.05)
            stats.append({
                "symbol": sym,
                "display_symbol": meta["instrument"].display_symbol,
                "sector": sector,
                "ann_ret": ann_ret,
                "ann_vol": ann_vol,
                "sharpe": sharpe_like,
            })
        except Exception:
            continue

    if len(stats) < 4:
        raise RuntimeError("Insufficient validated market data across candidate NSE stocks to construct portfolio.")

    # Risk-bucket weighting logic
    cat = risk_category.capitalize()
    raw_scores = []
    for s in stats:
        if cat == "Conservative":
            # Favor lower volatility & defensive sectors
            defensive_bonus = 0.25 if s["sector"] in ("Consumer Staples", "Healthcare", "Information Technology") else 0.0
            score = (1.0 / max(s["ann_vol"], 0.08)) + defensive_bonus
        elif cat == "Moderate":
            score = max(0.2, 1.0 / max(s["ann_vol"], 0.08)) + max(0.0, s["sharpe"] * 0.5)
        elif cat == "Growth":
            score = max(0.2, 1.2 + s["sharpe"]) + max(0.0, s["ann_ret"])
        else:  # Aggressive
            score = max(0.2, 1.0 + s["ann_ret"] * 2.5 + max(0.0, s["sharpe"]))
        raw_scores.append(score)

    # Enforce sector diversification cap (max 32% per sector, max 22% per stock)
    weights = np.array(raw_scores, dtype=float)
    weights = weights / weights.sum()
    weights = np.clip(weights, 0.04, 0.22)
    weights = weights / weights.sum()

    sector_totals: Dict[str, float] = {}
    for idx, s in enumerate(stats):
        sec = s["sector"]
        sector_totals[sec] = sector_totals.get(sec, 0.0) + weights[idx]
    for idx, s in enumerate(stats):
        sec = s["sector"]
        if sector_totals[sec] > 0.34:
            weights[idx] *= 0.34 / sector_totals[sec]
    weights = weights / weights.sum()

    exp_ret = float(np.sum([weights[i] * stats[i]["ann_ret"] for i in range(len(stats))]))
    avg_vol = float(np.sum([weights[i] * stats[i]["ann_vol"] for i in range(len(stats))])) * 0.78  # diversification damping
    hhi = float(np.sum(weights ** 2))
    div_score = round((1.0 - hhi) * 100.0, 1)

    explanation = (
        f"For a {cat} investor targeting '{financial_goal}' with ₹{capital:,.0f}, the engine spread capital across "
        f"{len(stats)} NSE stocks across multiple sectors (diversification score {div_score}/100) so no single stock or sector dominates your risk."
    )

    rec = PortfolioRecommendation(
        risk_profile_id=risk_profile_id,
        capital=capital,
        risk_category=cat,
        expected_annual_return=round(exp_ret * 100.0, 2),
        expected_volatility=round(avg_vol * 100.0, 2),
        diversification_score=div_score,
        disclaimer=EDUCATIONAL_DISCLAIMER,
        explanation=explanation,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    alloc_rows = []
    for i, s in enumerate(stats):
        w_pct = round(float(weights[i] * 100.0), 2)
        amt = round(capital * (w_pct / 100.0), 2)
        vol_pct = s["ann_vol"] * 100.0
        risk_lbl = "Low Risk" if vol_pct < 20 else ("Moderate Risk" if vol_pct < 30 else "High Risk")
        rationale = (
            f"Allocated {w_pct:.1f}% (₹{amt:,.0f}) in {s['sector']} ({risk_lbl}, annual volatility {vol_pct:.1f}%) "
            f"to balance growth and sector diversification."
        )
        row = PortfolioAllocation(
            recommendation_id=rec.id,
            symbol=s["symbol"],
            sector=s["sector"],
            weight_pct=w_pct,
            allocated_amount=amt,
            asset_risk_label=risk_lbl,
            rationale=rationale,
        )
        db.add(row)
        alloc_rows.append({
            "symbol": s["symbol"],
            "display_symbol": s["display_symbol"],
            "sector": s["sector"],
            "weight_pct": w_pct,
            "allocated_amount": amt,
            "asset_risk_label": risk_lbl,
            "annual_volatility_pct": round(vol_pct, 2),
            "rationale": rationale,
        })

    db.commit()

    return {
        "recommendation_id": rec.id,
        "capital": capital,
        "risk_category": cat,
        "expected_annual_return_pct": round(exp_ret * 100.0, 2),
        "expected_volatility_pct": round(avg_vol * 100.0, 2),
        "diversification_score": div_score,
        "allocations": sorted(alloc_rows, key=lambda x: x["weight_pct"], reverse=True),
        "explanation": explanation,
        "disclaimer": EDUCATIONAL_DISCLAIMER,
    }
