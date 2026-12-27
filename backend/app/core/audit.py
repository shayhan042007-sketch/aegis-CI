import hashlib
import uuid
from datetime import datetime, timezone

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog

GENESIS_HASH = "0" * 64


def record_audit_event(
    db: Session,
    *,
    actor_user_id: uuid.UUID | None,
    action: str,
    object_type: str,
    object_id: str,
) -> AuditLog:
    """Append a hash-chained entry to audit_logs."""
    last_entry = db.execute(
        select(AuditLog).order_by(desc(AuditLog.id)).limit(1)
    ).scalar_one_or_none()

    previous_hash = last_entry.entry_hash if last_entry else GENESIS_HASH
    timestamp = datetime.now(timezone.utc)
    actor_str = str(actor_user_id) if actor_user_id else "SYSTEM"
    payload = f"{previous_hash}|{actor_str}|{timestamp.isoformat()}|{action}|{object_type}|{object_id}"
    entry_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        object_type=object_type,
        object_id=object_id,
        timestamp=timestamp,
        previous_hash=previous_hash,
        entry_hash=entry_hash,
    )
    db.add(entry)
    db.flush()
    return entry
