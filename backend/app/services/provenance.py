import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.db.models import DataProvenance


def compute_integrity_hash(payload: Any) -> str:
    serialized = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def record_provenance(
    db: Session,
    *,
    entity_type: str,
    entity_ref: str,
    data_source: str,
    retrieval_timestamp: datetime,
    data_version: str,
    feature_version: str,
    payload: Any,
    model_version: Optional[str] = None,
    anomalies: Optional[List[str]] = None,
    calculation_status: str = "verified",
) -> DataProvenance:
    anomalies_list = anomalies or []
    if anomalies_list and calculation_status == "verified":
        calculation_status = "degraded"

    rec = DataProvenance(
        entity_type=entity_type,
        entity_ref=entity_ref,
        data_source=data_source,
        retrieval_timestamp=retrieval_timestamp,
        processing_timestamp=datetime.now(timezone.utc),
        data_version=data_version,
        model_version=model_version,
        feature_version=feature_version,
        calculation_status=calculation_status,
        integrity_hash=compute_integrity_hash(payload),
        anomalies_json=anomalies_list,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def get_provenance_records(db: Session, limit: int = 50, entity_type: Optional[str] = None) -> List[DataProvenance]:
    q = db.query(DataProvenance)
    if entity_type:
        q = q.filter(DataProvenance.entity_type == entity_type)
    return q.order_by(DataProvenance.id.desc()).limit(limit).all()
