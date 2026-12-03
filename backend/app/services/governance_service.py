from __future__ import annotations

from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.db.models import AuditLog, User
from app.db.session import get_db_diagnostics
from app.services.audit_log import append_audit_event, verify_audit_chain
from app.services.auth_service import authorize_admin_action
from app.services.provenance import get_provenance_records


def get_provenance_payload(
    db: Session,
    *,
    limit: int = 40,
    entity_type: Optional[str] = None,
) -> Dict[str, Any]:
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
                "integrity_hash_full": r.integrity_hash,
                "anomalies": r.anomalies_json,
            }
            for r in rows
        ]
    }


def get_audit_logs_payload(db: Session, *, limit: int = 40) -> Dict[str, Any]:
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
                "prev_hash_full": r.prev_hash,
                "record_hash_full": r.record_hash,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


def add_admin_oversight_note_service(
    db: Session,
    *,
    note: str,
    admin_key: Optional[str] = None,
    user: Optional[User] = None,
) -> Dict[str, Any]:
    clean_note = note.strip()
    if len(clean_note) < 3:
        raise ValueError("Oversight note must be at least 3 characters.")
    if not authorize_admin_action(admin_key=admin_key, user=user):
        raise PermissionError("Valid Admin Key or Admin role required for administrative oversight actions.")
    actor = f"admin:{user.email}" if user and user.role.lower() == "admin" else "admin"
    entry = append_audit_event(
        db,
        event_type="ADMIN_OVERSIGHT_NOTE",
        actor=actor,
        summary=clean_note[:500],
        payload={"verified_admin": True, "actor": actor},
    )
    return {"seq_num": entry.seq_num, "record_hash": entry.record_hash}


def get_feature_status_matrix() -> Dict[str, Any]:
    diag = get_db_diagnostics()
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
        "database_backend": diag["backend"],
        "database_connected": diag["connected"],
        "total_features": len(features),
        "features": [
            {"id": fid, "name": name, "status": status, "engine": engine}
            for fid, name, status, engine in features
        ],
    }
