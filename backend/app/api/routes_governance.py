from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.security import verify_admin_key
from app.db.models import AuditLog
from app.db.session import ACTIVE_DB_BACKEND, get_db
from app.schemas.requests import RecalibrateRequest
from app.services.audit_log import append_audit_event, verify_audit_chain
from app.services.provenance import get_provenance_records
from app.services.recalibration import run_controlled_recalibration

router = APIRouter(prefix="/governance", tags=["Provenance, Audit Oversight & Recalibration"])


@router.get("/provenance")
def list_provenance(
    limit: int = Query(default=40, ge=1, le=200),
    entity_type: str | None = None,
    db: Session = Depends(get_db),
):
    rows = get_provenance_records(db, limit=limit, entity_type=entity_type)
    return {
        "records": [
            {
                "id": r.id,
                "entity_type": r.entity_type,
                "entity_ref": r.entity_ref,
                "data_source": r.data_source,
                "retrieval_timestamp": r.retrieval_timestamp.isoformat(),
                "processing_timestamp": r.processing_timestamp.isoformat(),
                "data_version": r.data_version,
                "model_version": r.model_version,
                "feature_version": r.feature_version,
                "calculation_status": r.calculation_status,
                "integrity_hash": r.integrity_hash[:16] + "...",
                "anomalies": r.anomalies_json,
            }
            for r in rows
        ]
    }


@router.get("/audit-logs")
def list_audit_logs(limit: int = Query(default=40, ge=1, le=200), db: Session = Depends(get_db)):
    rows = db.query(AuditLog).order_by(AuditLog.seq_num.desc()).limit(limit).all()
    verification = verify_audit_chain(db)
    return {
        "verification": verification,
        "logs": [
            {
                "seq_num": r.seq_num,
                "event_type": r.event_type,
                "actor": r.actor,
                "summary": r.summary,
                "payload": r.payload_json,
                "prev_hash": r.prev_hash[:16] + "...",
                "record_hash": r.record_hash[:16] + "...",
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.post("/audit-oversight-note")
def add_admin_oversight_note(
    note: str = Query(min_length=3, max_length=300),
    _: bool = Depends(verify_admin_key),
    db: Session = Depends(get_db),
):
    entry = append_audit_event(
        db,
        event_type="ADMIN_OVERSIGHT_NOTE",
        actor="admin",
        summary=note,
        payload={"verified_admin_key": True},
    )
    return {"seq_num": entry.seq_num, "record_hash": entry.record_hash}


@router.post("/recalibrate")
def trigger_recalibration(req: RecalibrateRequest, db: Session = Depends(get_db)):
    try:
        return run_controlled_recalibration(db, symbol=req.symbol)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/feature-status")
def feature_status_matrix():
    features = [
        (1, "Market-Data Acquisition & Processing", "operational", "yfinance NSE/BSE + OHLCV validator"),
        (2, "Market & Asset Forecasting", "operational", "Trained RF, XGBoost, LSTM, Linear Regression"),
        (3, "News Sentiment Analysis", "operational", "Yahoo Finance + Google News RSS + lexicon scorer"),
        (4, "Technical-Indicator Engineering", "operational", "SMA, EMA, RSI, MACD, BB, ATR, OBV, VWAP"),
        (5, "Investor Risk-Profile Assessment", "operational", "Multi-factor risk questionnaire"),
        (6, "Personalized Portfolio Construction", "operational", "Sector-capped risk-bucket builder"),
        (7, "Portfolio Optimization & Allocation", "operational", "SciPy SLSQP Sharpe / Min-Vol / Risk-Parity"),
        (8, "Virtual-Capital Market Simulation", "operational", "Simulated paper portfolio & ledger"),
        (9, "Inter-Asset Dependency Network", "operational", "NetworkX rolling & lag-1 directional graph"),
        (10, "Market-Regime Classification", "operational", "GaussianMixture + trend/vol classifier"),
        (11, "Regime-Conditioned Risk Controls", "operational", "Dynamic exposure limits & action multipliers"),
        (12, "Graph-Based Shock Propagation", "operational", "Damped multi-hop network diffusion"),
        (13, "Counterfactual Stress Scenarios", "operational", "5 stress scenarios + loss contribution"),
        (14, "Data Provenance & Integrity", "operational", "SHA-256 checksums & anomaly tracking"),
        (15, "Tamper-Evident Audit & Oversight", "operational", "Append-only SHA-256 hash chain"),
        (16, "Scenario-Error Feedback Recalibration", "operational", "Integrity-guarded ensemble weight updates"),
        (17, "Error-Attributed Edge Re-Weighting", "priority", "Bounded MSE gradient edge updates + history"),
        (18, "Conformal Shock-Loss Bands & Gates", "priority", "Split conformal bands + Allowed/Restricted/Blocked gates"),
        (19, "Behavioral Reaction & Capitulation", "priority", "Prospect-theory stress & capitulation model"),
        (20, "Learned Propagation-Delay Windows", "priority", "Regime-conditioned CCF lag window estimator"),
        (21, "Error-Driven Multi-Layer Arbitration", "priority", "5-layer conflict detection & reliability resolution"),
        (22, "Simulation-in-the-Loop Action Ranking", "priority", "Friction, slippage & uncertainty-aware ranking"),
    ]
    return {
        "database_backend": ACTIVE_DB_BACKEND,
        "total_features": len(features),
        "features": [
            {"id": fid, "name": name, "status": status, "engine": engine}
            for fid, name, status, engine in features
        ],
    }
