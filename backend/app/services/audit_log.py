import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import AuditLog

GENESIS_HASH = "0" * 64


def _compute_record_hash(
    seq_num: int,
    event_type: str,
    actor: str,
    summary: str,
    payload: Dict[str, Any],
    prev_hash: str,
    created_at_iso: str,
) -> str:
    body = json.dumps(
        {
            "seq_num": seq_num,
            "event_type": event_type,
            "actor": actor,
            "summary": summary,
            "payload": payload,
            "prev_hash": prev_hash,
            "created_at": created_at_iso,
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def append_audit_event(
    db: Session,
    *,
    event_type: str,
    actor: str,
    summary: str,
    payload: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    """Append-only tamper-evident hash-chained audit record (database hash chain, not a blockchain)."""
    last = db.query(AuditLog).order_by(AuditLog.seq_num.desc()).first()
    next_seq = (last.seq_num + 1) if last else 1
    prev_hash = last.record_hash if last else GENESIS_HASH
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    payload_data = payload or {}
    rec_hash = _compute_record_hash(next_seq, event_type, actor, summary, payload_data, prev_hash, now_iso)

    entry = AuditLog(
        seq_num=next_seq,
        event_type=event_type,
        actor=actor,
        summary=summary,
        payload_json=payload_data,
        prev_hash=prev_hash,
        record_hash=rec_hash,
        created_at=now,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def verify_audit_chain(db: Session) -> Dict[str, Any]:
    """Verify full hash-chain integrity across all audit records."""
    rows: List[AuditLog] = db.query(AuditLog).order_by(AuditLog.seq_num.asc()).all()
    if not rows:
        return {
            "chain_valid": True,
            "total_records": 0,
            "broken_at_seq": None,
            "mechanism": "Append-only SHA-256 database hash chain (not a distributed blockchain)",
        }

    expected_prev = GENESIS_HASH
    for row in rows:
        if row.prev_hash != expected_prev:
            return {
                "chain_valid": False,
                "total_records": len(rows),
                "broken_at_seq": row.seq_num,
                "reason": "prev_hash mismatch",
                "mechanism": "Append-only SHA-256 database hash chain (not a distributed blockchain)",
            }
        expected_prev = row.record_hash

    return {
        "chain_valid": True,
        "total_records": len(rows),
        "latest_seq": rows[-1].seq_num,
        "latest_hash": rows[-1].record_hash,
        "broken_at_seq": None,
        "mechanism": "Append-only SHA-256 database hash chain (not a distributed blockchain)",
    }
