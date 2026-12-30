import copy
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

import app.api.v1.police_intelligence as police_intelligence
from app.models.intelligence import IntelLeadReviewHistory
from app.schemas.intelligence import LeadDispositionRequest
from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.lead_ranking_dataset import CandidateProvenance
from app.services.intelligence.lead_ranking_inference import (
    ExplainedRankedLead,
    LeadRankingInferenceResult,
)
from app.services.intelligence.lead_ranking_model import RankingResult
from app.services.intelligence.lead_review_history import (
    LeadReviewSubmissionIdentity,
    append_lead_disposition,
    lead_fingerprint,
)


class _Result:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalars(self):
        return self

    def all(self):
        return self.value


class _Db:
    def __init__(self):
        self.rows = []
        self.added = []

    def execute(self, statement):
        params = statement.compile().params
        case_id = next((value for key, value in params.items() if key.startswith("case_id")), None)
        request_key = next((value for key, value in params.items() if key.startswith("request_key")), None)
        fingerprint = next((value for key, value in params.items() if key.startswith("lead_fingerprint")), None)
        found = [row for row in self.rows if row.case_id == case_id]
        if request_key is not None:
            found = [row for row in found if row.request_key == request_key]
        if fingerprint is not None:
            found = [row for row in found if row.lead_fingerprint == fingerprint]
        found.sort(key=lambda item: item.decision_number, reverse="DESC" in str(statement).upper())
        return _Result((found[0] if found else None) if request_key is not None else found)

    def add(self, row):
        assert isinstance(row, IntelLeadReviewHistory)
        row.id = uuid.uuid4()
        row.decision_number = len(self.rows) + 1
        row.created_at = datetime.now(timezone.utc)
        self.rows.append(row)
        self.added.append(row)

    def flush(self):
        return None

    def commit(self):
        return None

    def refresh(self, row):
        return None


def _graph(case_id):
    graph = copy.deepcopy(generate_synthetic_flow_cases(cases_per_template=1, seed=9801)[0].graph)
    graph.case_id = str(case_id)
    return graph


def _setup(monkeypatch, case_id, graph, *, result_snapshot="sha256:" + "1" * 64, artifact="2" * 64):
    entities = sorted((node_id, node) for node_id, node in graph.nodes.items() if node.node_kind == "ENTITY")
    left, left_node = entities[0]
    right, right_node = entities[1]
    lead = ExplainedRankedLead(
        lead_fingerprint=lead_fingerprint(case_id, left, right),
        left_node_id=left,
        right_node_id=right,
        left_entity_type=left_node.entity_type,
        right_entity_type=right_node.entity_type,
        relevance_score=0.64,
        provenance=CandidateProvenance(("event-id",), ("evidence-id",)),
        explanation={"additivity_verified": True, "positive_contributions": [], "negative_contributions": []},
    )
    inference_result = LeadRankingInferenceResult(
        case_id=str(case_id),
        model_version="aegis-lead-ranker-lgbm-v1",
        model_artifact_sha256=artifact,
        feature_schema_version="aegis-lead-ranking-v1",
        graph_snapshot_ref=result_snapshot,
        ranking=RankingResult(10, 10, 0, False, 50, ()),
        leads=(lead,),
    )

    class Engine:
        @classmethod
        def from_artifact(cls, *args, **kwargs):
            return cls()

        def infer(self, requested_graph, *, top_k):
            assert requested_graph is graph
            assert top_k == 50
            return inference_result

    @contextmanager
    def case_lock(db, requested_case_id):
        assert requested_case_id == case_id
        yield db

    monkeypatch.setattr(police_intelligence, "verify_io_case_access", lambda db, requested, user: requested == case_id)
    monkeypatch.setattr(police_intelligence, "case_lifecycle_lock", case_lock)
    monkeypatch.setattr(police_intelligence, "build_flow_graph", lambda db, requested: graph)
    monkeypatch.setattr(police_intelligence, "LeadRankingInferenceEngine", Engine)
    monkeypatch.setattr(police_intelligence.settings, "LEAD_RANKER_ARTIFACT_DIR", "local-artifact")
    monkeypatch.setattr(police_intelligence, "record_audit_event", lambda *args, **kwargs: None)
    return lead, inference_result


def _payload(case_id, lead, result, *, disposition="investigating"):
    return LeadDispositionRequest(
        source_node_ref=lead.left_node_id,
        target_node_ref=lead.right_node_id,
        lead_fingerprint=lead.lead_fingerprint,
        graph_snapshot_ref=result.graph_snapshot_ref,
        model_version=result.model_version,
        model_artifact_sha256=result.model_artifact_sha256,
        feature_schema_version=result.feature_schema_version,
        disposition=disposition,
        rationale="Reviewing linked records.",
    )


@pytest.mark.parametrize("disposition", ["investigating", "useful", "not_actionable", "deferred"])
def test_authorized_disposition_stores_verified_snapshot_and_does_not_change_relationships_or_evidence(
    monkeypatch, disposition
):
    case_id = uuid.uuid4()
    user = type("User", (), {"id": uuid.uuid4()})()
    graph = _graph(case_id)
    graph_before = copy.deepcopy(graph)
    lead, result = _setup(monkeypatch, case_id, graph)
    db = _Db()

    response = police_intelligence.record_lead_disposition(
        case_id, _payload(case_id, lead, result, disposition=disposition), user, db, uuid.uuid4()
    )

    assert response.disposition == disposition
    assert response.investigator_user_id == user.id
    assert response.model_artifact_sha256 == "2" * 64
    assert response.model_score == lead.relevance_score
    assert response.source_event_ids == ["event-id"]
    assert response.source_evidence_ids == ["evidence-id"]
    assert response.explanation_snapshot == lead.explanation
    assert len(db.added) == 1
    assert graph == graph_before


def test_same_idempotency_request_replays_once_and_key_reuse_with_changed_payload_conflicts(monkeypatch):
    case_id = uuid.uuid4()
    user = type("User", (), {"id": uuid.uuid4()})()
    graph = _graph(case_id)
    lead, result = _setup(monkeypatch, case_id, graph)
    db = _Db()
    key = uuid.uuid4()
    payload = _payload(case_id, lead, result)
    first = police_intelligence.record_lead_disposition(case_id, payload, user, db, key)
    replay = police_intelligence.record_lead_disposition(case_id, payload, user, db, key)
    assert replay.id == first.id
    assert len(db.rows) == 1

    changed = _payload(case_id, lead, result, disposition="useful")
    with pytest.raises(HTTPException) as error:
        police_intelligence.record_lead_disposition(case_id, changed, user, db, key)
    assert error.value.status_code == 409
    assert len(db.rows) == 1


@pytest.mark.parametrize("stale", ["graph", "model"])
def test_stale_graph_or_artifact_is_rejected_without_writing(monkeypatch, stale):
    case_id = uuid.uuid4()
    user = type("User", (), {"id": uuid.uuid4()})()
    graph = _graph(case_id)
    lead, result = _setup(monkeypatch, case_id, graph)
    payload = _payload(case_id, lead, result)
    if stale == "graph":
        payload.graph_snapshot_ref = "sha256:" + "9" * 64
    else:
        payload.model_artifact_sha256 = "9" * 64
    db = _Db()

    with pytest.raises(HTTPException) as error:
        police_intelligence.record_lead_disposition(case_id, payload, user, db, uuid.uuid4())
    assert error.value.status_code == 409
    assert db.rows == []


def test_unauthorized_and_cross_case_history_access_are_rejected(monkeypatch):
    case_id = uuid.uuid4()
    db = _Db()
    monkeypatch.setattr(
        police_intelligence,
        "verify_io_case_access",
        lambda *args: (_ for _ in ()).throw(HTTPException(status_code=403, detail="not assigned")),
    )
    with pytest.raises(HTTPException) as error:
        police_intelligence.get_lead_disposition_history(case_id, None, 100, object(), db)
    assert error.value.status_code == 403
    assert db.rows == []

    other_case = uuid.uuid4()
    first_identity = LeadReviewSubmissionIdentity(
        case_id=case_id, source_node_ref="entity:a", target_node_ref="entity:b",
        graph_snapshot_ref="sha256:" + "1" * 64, model_version="m1",
        model_artifact_sha256="2" * 64, feature_schema_version="s1",
        disposition="investigating", rationale=None, investigator_user_id=uuid.uuid4(),
        request_key=uuid.uuid4(),
    )
    other_identity = LeadReviewSubmissionIdentity(
        **{**first_identity.__dict__, "case_id": other_case, "request_key": uuid.uuid4()}
    )
    for identity in (first_identity, other_identity):
        append_lead_disposition(
            db, identity=identity, model_score=0.5, explanation_snapshot={},
            source_event_ids=[], source_evidence_ids=[],
        )
    monkeypatch.setattr(police_intelligence, "verify_io_case_access", lambda *args: None)
    response = police_intelligence.get_lead_disposition_history(case_id, None, 100, object(), db)
    assert len(response) == 1
    assert response[0].case_id == case_id


def test_route_contracts_are_separate_case_scoped_routes():
    routes = {route.path: route.methods for route in police_intelligence.router.routes}
    assert routes["/police/cases/{case_id}/intelligence/lead-ranking-reviews"] == {"POST"}
    assert routes["/police/cases/{case_id}/intelligence/lead-ranking-review-history"] == {"GET"}
