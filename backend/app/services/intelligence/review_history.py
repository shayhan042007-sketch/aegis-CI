"""Stable fingerprints and persistence helpers for relationship review decisions."""

import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.intelligence import (
    IntelEntity,
    IntelEntityRelationship,
    IntelRelationshipReviewHistory,
)

UNDIRECTED_RELATIONSHIP_TYPES = {"POSSIBLE_MATCH"}


def entity_review_key(entity: IntelEntity) -> str:
    return f"{entity.entity_type}:{entity.canonical_value}"


def relationship_review_identity(
    case_id: uuid.UUID,
    relationship_type: str,
    source_entity_key: str,
    target_entity_key: str,
) -> tuple[str, str, str]:
    """Return fingerprint and stable endpoints, preserving directed relationship order."""
    if relationship_type in UNDIRECTED_RELATIONSHIP_TYPES and target_entity_key < source_entity_key:
        source_entity_key, target_entity_key = target_entity_key, source_entity_key
    canonical = json.dumps(
        [str(case_id), relationship_type, source_entity_key, target_entity_key],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (
        hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        source_entity_key,
        target_entity_key,
    )


def relationship_fingerprint(
    case_id: uuid.UUID,
    relationship_type: str,
    source_entity: IntelEntity,
    target_entity: IntelEntity,
) -> tuple[str, str, str]:
    return relationship_review_identity(
        case_id,
        relationship_type,
        entity_review_key(source_entity),
        entity_review_key(target_entity),
    )


def find_relationship_by_fingerprint(
    db: Session,
    case_id: uuid.UUID,
    fingerprint: str,
) -> tuple[IntelEntityRelationship, IntelEntity, IntelEntity] | None:
    """Re-resolve a relationship after a rerun replaces its generated row ID."""
    relationships = db.execute(
        select(IntelEntityRelationship)
        .where(IntelEntityRelationship.case_id == case_id)
        .order_by(IntelEntityRelationship.created_at, IntelEntityRelationship.id)
    ).scalars().all()
    entity_ids = {
        entity_id
        for relationship in relationships
        for entity_id in (relationship.source_entity_id, relationship.target_entity_id)
    }
    entities = {
        entity.id: entity
        for entity in db.execute(select(IntelEntity).where(IntelEntity.id.in_(entity_ids))).scalars().all()
    } if entity_ids else {}
    for relationship in relationships:
        source = entities.get(relationship.source_entity_id)
        target = entities.get(relationship.target_entity_id)
        if source is None or target is None:
            continue
        current, _, _ = relationship_fingerprint(case_id, relationship.relationship_type, source, target)
        if current == fingerprint:
            return relationship, source, target
    return None


def get_latest_reviews(db: Session, case_id: uuid.UUID) -> dict[str, IntelRelationshipReviewHistory]:
    rows = db.execute(
        select(IntelRelationshipReviewHistory)
        .where(IntelRelationshipReviewHistory.case_id == case_id)
        .order_by(IntelRelationshipReviewHistory.decision_number)
    ).scalars().all()
    latest: dict[str, IntelRelationshipReviewHistory] = {}
    for row in rows:
        latest[row.relationship_fingerprint] = row
    return latest


def archive_current_relationship_reviews(db: Session, case_id: uuid.UUID) -> dict[str, IntelRelationshipReviewHistory]:
    """Ensure current reviewed rows have history before entity-resolution replacement."""
    latest = get_latest_reviews(db, case_id)
    relationships = db.execute(
        select(IntelEntityRelationship).where(
            IntelEntityRelationship.case_id == case_id,
            IntelEntityRelationship.review_status != "PENDING_REVIEW",
            # Some deterministic observed relationships use a legacy
            # CONFIRMED_BY_IO display status without an investigator action.
            # Only archive decisions that carry an actual reviewer identity.
            IntelEntityRelationship.reviewed_by_user_id.is_not(None),
        )
    ).scalars().all()
    entity_ids = {
        entity_id
        for rel in relationships
        for entity_id in (rel.source_entity_id, rel.target_entity_id)
    }
    entities = {
        entity.id: entity
        for entity in db.execute(select(IntelEntity).where(IntelEntity.id.in_(entity_ids))).scalars().all()
    } if entity_ids else {}

    for rel in relationships:
        source = entities.get(rel.source_entity_id)
        target = entities.get(rel.target_entity_id)
        if source is None or target is None:
            continue
        fingerprint, source_key, target_key = relationship_fingerprint(
            case_id, rel.relationship_type, source, target
        )
        old = latest.get(fingerprint)
        if old is not None and old.review_status == rel.review_status and old.reviewed_by_user_id == rel.reviewed_by_user_id:
            continue
        row = IntelRelationshipReviewHistory(
            case_id=case_id,
            relationship_id=rel.id,
            relationship_fingerprint=fingerprint,
            relationship_type=rel.relationship_type,
            source_entity_key=source_key,
            target_entity_key=target_key,
            review_status=rel.review_status,
            reviewed_by_user_id=rel.reviewed_by_user_id,
            rationale="Existing review captured before an intelligence rerun.",
        )
        db.add(row)
        latest[fingerprint] = row
    db.flush()
    return latest


def append_relationship_review(
    db: Session,
    *,
    relationship: IntelEntityRelationship,
    source_entity: IntelEntity,
    target_entity: IntelEntity,
    review_status: str,
    reviewed_by_user_id: uuid.UUID,
    rationale: str | None,
    request_key: uuid.UUID | None = None,
    request_hash: str | None = None,
) -> IntelRelationshipReviewHistory:
    fingerprint, source_key, target_key = relationship_fingerprint(
        relationship.case_id, relationship.relationship_type, source_entity, target_entity
    )
    row = IntelRelationshipReviewHistory(
        case_id=relationship.case_id,
        relationship_id=relationship.id,
        relationship_fingerprint=fingerprint,
        relationship_type=relationship.relationship_type,
        source_entity_key=source_key,
        target_entity_key=target_key,
        review_status=review_status,
        reviewed_by_user_id=reviewed_by_user_id,
        rationale=rationale,
        request_key=request_key,
        request_hash=request_hash,
    )
    db.add(row)
    return row


def restore_relationship_reviews(
    db: Session,
    case_id: uuid.UUID,
    relationships: list[IntelEntityRelationship],
) -> None:
    latest = get_latest_reviews(db, case_id)
    if not latest:
        return
    entity_ids = {
        entity_id
        for rel in relationships
        for entity_id in (rel.source_entity_id, rel.target_entity_id)
    }
    entities = {
        entity.id: entity
        for entity in db.execute(select(IntelEntity).where(IntelEntity.id.in_(entity_ids))).scalars().all()
    } if entity_ids else {}
    for rel in relationships:
        source = entities.get(rel.source_entity_id)
        target = entities.get(rel.target_entity_id)
        if source is None or target is None:
            continue
        fingerprint, _, _ = relationship_fingerprint(case_id, rel.relationship_type, source, target)
        review = latest.get(fingerprint)
        if review is None:
            continue
        rel.review_status = review.review_status
        rel.reviewed_by_user_id = review.reviewed_by_user_id
        if review.review_status == "CONFIRMED_BY_IO":
            rel.confidence_category = "CONFIRMED"
