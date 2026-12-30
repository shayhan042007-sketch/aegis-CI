"""Append-only history and deterministic identity for guidance decisions."""

import hashlib
import json
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.intelligence import IntelGuidanceItem, IntelGuidanceStatusHistory
from app.models.intelligence import IntelEntity


def guidance_fingerprint(db: Session, item: IntelGuidanceItem) -> str:
    raw_entity_refs = [str(value) for value in (item.entity_refs or [])]
    entity_ids = []
    for value in raw_entity_refs:
        try:
            entity_ids.append(uuid.UUID(value))
        except ValueError:
            pass
    entity_rows = (
        db.execute(select(IntelEntity).where(IntelEntity.id.in_(entity_ids))).scalars().all()
        if entity_ids
        else []
    )
    entity_keys_by_id = {
        str(entity.id): f"{entity.entity_type}:{entity.canonical_value}" for entity in entity_rows
    }
    entity_refs = sorted(entity_keys_by_id.get(value, value) for value in raw_entity_refs)
    evidence_refs = sorted(str(value) for value in (item.evidence_refs or []))
    payload = [
        str(item.case_id),
        item.title.strip().casefold(),
        entity_refs,
        evidence_refs,
    ]
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def find_guidance_item_by_fingerprint(
    db: Session, case_id: uuid.UUID, fingerprint: str
) -> IntelGuidanceItem | None:
    items = db.execute(
        select(IntelGuidanceItem)
        .where(IntelGuidanceItem.case_id == case_id)
        .order_by(IntelGuidanceItem.created_at, IntelGuidanceItem.id)
    ).scalars().all()
    return next((item for item in items if guidance_fingerprint(db, item) == fingerprint), None)


def latest_guidance_decision(
    db: Session, case_id: uuid.UUID, fingerprint: str
) -> IntelGuidanceStatusHistory | None:
    return db.execute(
        select(IntelGuidanceStatusHistory)
        .where(
            IntelGuidanceStatusHistory.case_id == case_id,
            IntelGuidanceStatusHistory.guidance_fingerprint == fingerprint,
        )
        .order_by(desc(IntelGuidanceStatusHistory.decision_number))
        .limit(1)
    ).scalar_one_or_none()


def append_guidance_decision(
    db: Session,
    *,
    item: IntelGuidanceItem,
    reviewed_by_user_id: uuid.UUID | None,
    rationale: str | None = None,
    migration_backfill: bool = False,
    request_key: uuid.UUID | None = None,
    request_hash: str | None = None,
) -> IntelGuidanceStatusHistory:
    decision = IntelGuidanceStatusHistory(
        case_id=item.case_id,
        guidance_fingerprint=guidance_fingerprint(db, item),
        source_guidance_id=item.id,
        status=item.status,
        reviewed_by_user_id=reviewed_by_user_id,
        rationale=rationale,
        migration_backfill=migration_backfill,
        request_key=request_key,
        request_hash=request_hash,
    )
    db.add(decision)
    db.flush()
    return decision


def archive_current_guidance_decisions(db: Session, case_id: uuid.UUID) -> None:
    """Capture legacy/current statuses before a run replaces entity rows."""
    items = db.execute(
        select(IntelGuidanceItem).where(IntelGuidanceItem.case_id == case_id)
    ).scalars().all()
    for item in items:
        fingerprint = guidance_fingerprint(db, item)
        prior = latest_guidance_decision(db, case_id, fingerprint)
        if prior is not None and prior.status == item.status and prior.reviewed_by_user_id == item.updated_by_user_id:
            continue
        if item.status == "OPEN" and item.updated_by_user_id is None:
            continue
        decision = IntelGuidanceStatusHistory(
            case_id=case_id,
            guidance_fingerprint=fingerprint,
            source_guidance_id=item.id,
            status=item.status,
            reviewed_by_user_id=item.updated_by_user_id,
            rationale="Current guidance state captured before an intelligence rerun.",
            migration_backfill=True,
        )
        db.add(decision)
    db.flush()
