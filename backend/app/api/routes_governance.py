from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.security import verify_admin_key
from app.db.session import get_db
from app.schemas.requests import RecalibrateRequest
from app.services.governance_service import (
    add_admin_oversight_note_service,
    get_audit_logs_payload,
    get_feature_status_matrix,
    get_provenance_payload,
)
from app.services.recalibration import run_controlled_recalibration

router = APIRouter(prefix="/governance", tags=["Provenance, Audit Oversight & Recalibration"])


@router.get("/provenance")
def list_provenance(
    limit: int = Query(default=40, ge=1, le=200),
    entity_type: str | None = None,
    db: Session = Depends(get_db),
):
    return get_provenance_payload(db, limit=limit, entity_type=entity_type)


@router.get("/audit-logs")
def list_audit_logs(limit: int = Query(default=40, ge=1, le=200), db: Session = Depends(get_db)):
    return get_audit_logs_payload(db, limit=limit)


@router.post("/audit-oversight-note")
def add_admin_oversight_note(
    note: str = Query(min_length=3, max_length=300),
    _: bool = Depends(verify_admin_key),
    db: Session = Depends(get_db),
):
    from app.core.config import get_settings

    return add_admin_oversight_note_service(db, note=note, admin_key=get_settings().API_ADMIN_KEY)


@router.post("/recalibrate")
def trigger_recalibration(req: RecalibrateRequest, db: Session = Depends(get_db)):
    try:
        return run_controlled_recalibration(db, symbol=req.symbol)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/feature-status")
def feature_status_matrix():
    return get_feature_status_matrix()
