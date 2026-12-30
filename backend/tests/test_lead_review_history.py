import uuid
from datetime import datetime, timezone

import pytest

from app.models.intelligence import IntelLeadReviewHistory
from app.services.intelligence.lead_review_history import (
    LeadReviewConflict,
    LeadReviewSubmissionIdentity,
    append_lead_disposition,
    lead_fingerprint,
    latest_lead_dispositions,
    list_lead_disposition_history,
)


class _Result:
    def __init__(self, row):
        self.row = row

    def scalar_one_or_none(self):
        return self.row

    def scalars(self):
        return self

    def all(self):
        return self.row


class _MemoryDb:
    def __init__(self):
        self.rows = []

    def execute(self, statement):
        params = statement.compile().params
        case_id = next((value for key, value in params.items() if key.startswith("case_id")), None)
        request_key = next((value for key, value in params.items() if key.startswith("request_key")), None)
        fingerprint = next((value for key, value in params.items() if key.startswith("lead_fingerprint")), None)
        rows = [row for row in self.rows if row.case_id == case_id]
        if request_key is not None:
            rows = [row for row in rows if row.request_key == request_key]
        if fingerprint is not None:
            rows = [row for row in rows if row.lead_fingerprint == fingerprint]
        rows.sort(key=lambda row: row.decision_number, reverse="DESC" in str(statement).upper())
        return _Result((rows[0] if rows else None) if request_key is not None else rows)

    def add(self, row):
        row.id = uuid.uuid4()
        row.decision_number = len(self.rows) + 1
        row.created_at = datetime.now(timezone.utc)
        self.rows.append(row)

    def flush(self):
        return None


def _identity(disposition="investigating", *, request_key=None, case_id=None, user_id=None, rationale="review"):
    return LeadReviewSubmissionIdentity(
        case_id=case_id or uuid.uuid4(),
        source_node_ref="entity:a",
        target_node_ref="entity:b",
        graph_snapshot_ref="sha256:" + "1" * 64,
        model_version="aegis-lead-ranker-lgbm-v1",
        model_artifact_sha256="2" * 64,
        feature_schema_version="aegis-lead-ranking-v1",
        disposition=disposition,
        rationale=rationale,
        investigator_user_id=user_id or uuid.uuid4(),
        request_key=request_key or uuid.uuid4(),
    )


@pytest.mark.parametrize("disposition", ["investigating", "useful", "not_actionable", "deferred"])
def test_all_supported_dispositions_append_immutable_events(disposition):
    db = _MemoryDb()
    identity = _identity(disposition)
    row, replayed = append_lead_disposition(
        db,
        identity=identity,
        model_score=0.72,
        explanation_snapshot={"additivity_verified": True},
        source_event_ids=["event-1", "event-1"],
        source_evidence_ids=["evidence-1"],
    )
    assert replayed is False
    assert row.disposition == disposition
    assert row.source_event_ids == ["event-1"]
    assert row.source_evidence_ids == ["evidence-1"]
    assert len(db.rows) == 1


def test_same_idempotency_key_replays_and_conflicting_reuse_is_rejected():
    db = _MemoryDb()
    identity = _identity()
    first, replayed = append_lead_disposition(
        db, identity=identity, model_score=0.4, explanation_snapshot={},
        source_event_ids=[], source_evidence_ids=[],
    )
    replay, was_replayed = append_lead_disposition(
        db, identity=identity, model_score=0.4, explanation_snapshot={},
        source_event_ids=[], source_evidence_ids=[],
    )
    assert not replayed and was_replayed
    assert replay is first
    assert len(db.rows) == 1
    changed = LeadReviewSubmissionIdentity(**{
        **identity.__dict__, "disposition": "useful"
    })
    with pytest.raises(LeadReviewConflict):
        append_lead_disposition(
            db, identity=changed, model_score=0.4, explanation_snapshot={},
            source_event_ids=[], source_evidence_ids=[],
        )


def test_lead_fingerprint_is_stable_for_endpoint_order_and_case_scoped():
    case_id = uuid.uuid4()
    first = lead_fingerprint(case_id, "entity:a", "entity:b")
    assert first == lead_fingerprint(case_id, "entity:b", "entity:a")
    assert first != lead_fingerprint(uuid.uuid4(), "entity:a", "entity:b")


def test_latest_lookup_and_history_are_case_scoped():
    db = _MemoryDb()
    case_id = uuid.uuid4()
    first = _identity("investigating", case_id=case_id)
    second = LeadReviewSubmissionIdentity(**{**first.__dict__, "disposition": "deferred", "request_key": uuid.uuid4()})
    other_case = _identity("useful")
    for identity in (first, second, other_case):
        append_lead_disposition(
            db, identity=identity, model_score=0.5, explanation_snapshot={},
            source_event_ids=[], source_evidence_ids=[],
        )
    latest = latest_lead_dispositions(db, case_id)
    assert latest[lead_fingerprint(case_id, first.source_node_ref, first.target_node_ref)].disposition == "deferred"
    history = list_lead_disposition_history(db, case_id=case_id)
    assert len(history) == 2
    assert all(row.case_id == case_id for row in history)
