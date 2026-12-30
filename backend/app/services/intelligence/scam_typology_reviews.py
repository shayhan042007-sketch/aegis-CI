"""Append-only investigator decisions about advisory scam-typology results."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.intelligence import IntelScamTypologyReview

SUPPORTED_DECISIONS = frozenset({"supported_for_review", "not_supported", "needs_more_information"})


class ScamTypologyReviewConflict(ValueError):
    """The submitted review is stale or an idempotency key was reused."""


@dataclass(frozen=True)
class ScamTypologyReviewSubmission:
    case_id: uuid.UUID
    classification_fingerprint: str
    typology_key: str
    decision: str
    rationale: str | None
    investigator_user_id: uuid.UUID
    model_version: str
    taxonomy_version: str
    classification_score: float
    source_event_ids: tuple[str, ...]
    source_evidence_ids: tuple[str, ...]
    request_key: uuid.UUID


def _request_hash(identity: ScamTypologyReviewSubmission) -> str:
    body = {
        "case_id": str(identity.case_id),
        "fingerprint": identity.classification_fingerprint,
        "typology_key": identity.typology_key,
        "decision": identity.decision,
        "rationale": identity.rationale,
        "investigator_user_id": str(identity.investigator_user_id),
        "model_version": identity.model_version,
        "taxonomy_version": identity.taxonomy_version,
        "score": identity.classification_score,
    }
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def append_scam_typology_review(
    db: Session,
    *,
    identity: ScamTypologyReviewSubmission,
) -> tuple[IntelScamTypologyReview, bool]:
    if identity.decision not in SUPPORTED_DECISIONS:
        raise ValueError("unsupported typology review decision")
    if not 0.0 <= identity.classification_score <= 100.0:
        raise ValueError("classification score must be between zero and 100")
    expected_hash = _request_hash(identity)
    prior = db.execute(
        select(IntelScamTypologyReview).where(
            IntelScamTypologyReview.case_id == identity.case_id,
            IntelScamTypologyReview.request_key == identity.request_key,
        )
    ).scalar_one_or_none()
    if prior is not None:
        if prior.request_hash != expected_hash:
            raise ScamTypologyReviewConflict("Idempotency-Key was already used for a different typology review.")
        return prior, True
    row = IntelScamTypologyReview(
        case_id=identity.case_id,
        classification_fingerprint=identity.classification_fingerprint,
        typology_key=identity.typology_key,
        decision=identity.decision,
        rationale=identity.rationale,
        investigator_user_id=identity.investigator_user_id,
        model_version=identity.model_version,
        taxonomy_version=identity.taxonomy_version,
        classification_score=identity.classification_score,
        source_event_ids=sorted(set(identity.source_event_ids)),
        source_evidence_ids=sorted(set(identity.source_evidence_ids)),
        request_key=identity.request_key,
        request_hash=expected_hash,
    )
    db.add(row)
    db.flush()
    return row, False


def list_scam_typology_reviews(db: Session, *, case_id: uuid.UUID, limit: int = 200) -> list[IntelScamTypologyReview]:
    return list(
        db.execute(
            select(IntelScamTypologyReview)
            .where(IntelScamTypologyReview.case_id == case_id)
            .order_by(desc(IntelScamTypologyReview.decision_number))
            .limit(limit)
        ).scalars().all()
    )
