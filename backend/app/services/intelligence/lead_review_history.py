"""Append-only, case-scoped investigator dispositions for ranked leads."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.intelligence import IntelLeadReviewHistory

SUPPORTED_DISPOSITIONS = frozenset({"investigating", "useful", "not_actionable", "deferred"})


class LeadReviewConflict(ValueError):
    """Raised when an idempotency key is reused for a different request."""


@dataclass(frozen=True)
class LeadReviewSubmissionIdentity:
    case_id: uuid.UUID
    source_node_ref: str
    target_node_ref: str
    graph_snapshot_ref: str
    model_version: str
    model_artifact_sha256: str
    feature_schema_version: str
    disposition: str
    rationale: str | None
    investigator_user_id: uuid.UUID
    request_key: uuid.UUID


def lead_fingerprint(case_id: uuid.UUID | str, source_node_ref: str, target_node_ref: str) -> str:
    """Return a stable undirected candidate identity within a case."""
    if not source_node_ref or not target_node_ref or source_node_ref == target_node_ref:
        raise ValueError("lead endpoints must be non-empty and distinct")
    endpoints = sorted((source_node_ref, target_node_ref))
    encoded = json.dumps(
        [str(case_id), endpoints[0], endpoints[1]], ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def request_hash(identity: LeadReviewSubmissionIdentity) -> str:
    canonical = json.dumps(
        [
            str(identity.case_id),
            str(identity.investigator_user_id),
            lead_fingerprint(identity.case_id, identity.source_node_ref, identity.target_node_ref),
            identity.graph_snapshot_ref,
            identity.model_version,
            identity.model_artifact_sha256,
            identity.feature_schema_version,
            identity.disposition,
            identity.rationale,
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_review_by_request_key(
    db: Session, case_id: uuid.UUID, request_key: uuid.UUID
) -> IntelLeadReviewHistory | None:
    return db.execute(
        select(IntelLeadReviewHistory).where(
            IntelLeadReviewHistory.case_id == case_id,
            IntelLeadReviewHistory.request_key == request_key,
        )
    ).scalar_one_or_none()


def check_idempotent_replay(
    db: Session,
    *,
    identity: LeadReviewSubmissionIdentity,
) -> IntelLeadReviewHistory | None:
    prior = get_review_by_request_key(db, identity.case_id, identity.request_key)
    if prior is None:
        return None
    if prior.request_hash != request_hash(identity):
        raise LeadReviewConflict("Idempotency-Key was already used for a different lead disposition.")
    return prior


def append_lead_disposition(
    db: Session,
    *,
    identity: LeadReviewSubmissionIdentity,
    model_score: float,
    explanation_snapshot: dict,
    source_event_ids: list[str],
    source_evidence_ids: list[str],
) -> tuple[IntelLeadReviewHistory, bool]:
    """Append one decision event; return (row, replayed)."""
    if identity.disposition not in SUPPORTED_DISPOSITIONS:
        raise ValueError("unsupported lead disposition")
    if not 0.0 <= model_score <= 1.0:
        raise ValueError("model score must be between zero and one")
    prior = check_idempotent_replay(db, identity=identity)
    if prior is not None:
        return prior, True
    row = IntelLeadReviewHistory(
        case_id=identity.case_id,
        lead_fingerprint=lead_fingerprint(
            identity.case_id, identity.source_node_ref, identity.target_node_ref
        ),
        source_node_ref=identity.source_node_ref,
        target_node_ref=identity.target_node_ref,
        disposition=identity.disposition,
        rationale=identity.rationale,
        investigator_user_id=identity.investigator_user_id,
        model_version=identity.model_version,
        model_artifact_sha256=identity.model_artifact_sha256,
        feature_schema_version=identity.feature_schema_version,
        graph_snapshot_ref=identity.graph_snapshot_ref,
        model_score=model_score,
        explanation_snapshot=explanation_snapshot,
        source_event_ids=sorted(set(source_event_ids)),
        source_evidence_ids=sorted(set(source_evidence_ids)),
        request_key=identity.request_key,
        request_hash=request_hash(identity),
    )
    db.add(row)
    db.flush()
    return row, False


def latest_lead_dispositions(db: Session, case_id: uuid.UUID) -> dict[str, IntelLeadReviewHistory]:
    rows = db.execute(
        select(IntelLeadReviewHistory)
        .where(IntelLeadReviewHistory.case_id == case_id)
        .order_by(IntelLeadReviewHistory.decision_number)
    ).scalars().all()
    latest: dict[str, IntelLeadReviewHistory] = {}
    for row in rows:
        latest[row.lead_fingerprint] = row
    return latest


def list_lead_disposition_history(
    db: Session,
    *,
    case_id: uuid.UUID,
    fingerprint: str | None = None,
    limit: int = 500,
) -> list[IntelLeadReviewHistory]:
    statement = select(IntelLeadReviewHistory).where(IntelLeadReviewHistory.case_id == case_id)
    if fingerprint is not None:
        statement = statement.where(IntelLeadReviewHistory.lead_fingerprint == fingerprint)
    return list(
        db.execute(statement.order_by(desc(IntelLeadReviewHistory.decision_number)).limit(limit))
        .scalars()
        .all()
    )
