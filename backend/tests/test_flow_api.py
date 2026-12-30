import copy
import uuid

import pytest
from fastapi import HTTPException

import app.api.v1.police_intelligence as police_intelligence
from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.flow_graph import FlowGraph
from app.services.intelligence.flow_inference import (
    ArtifactCompatibilityError,
    CandidateLead,
    EvidenceProvenance,
    InferenceInputError,
    InferenceResult,
    NodeReference,
)


class _ReadOnlyDb:
    def execute(self, *args, **kwargs):
        raise AssertionError("API test must not query the database after graph construction is stubbed")

    def add(self, *args, **kwargs):
        raise AssertionError("suggestion endpoint must not write database state")

    def commit(self):
        raise AssertionError("suggestion endpoint must not commit database state")


def _graph(case_id: str | None = None):
    graph = copy.deepcopy(generate_synthetic_flow_cases(cases_per_template=1, seed=9021)[0].graph)
    graph.case_id = case_id or str(uuid.uuid4())
    return graph


def _configure_case(monkeypatch, case_id, graph):
    monkeypatch.setattr(police_intelligence, "verify_io_case_access", lambda db, requested, user: requested == case_id)
    monkeypatch.setattr(police_intelligence, "build_flow_graph", lambda db, requested: graph)


def _stub_engine(monkeypatch, leads):
    class StubEngine:
        @classmethod
        def from_artifact(cls, *args, **kwargs):
            return cls()

        def infer(self, graph, *, top_k):
            return InferenceResult(
                case_id=graph.case_id,
                model_version="aegis-flow-sage-v1",
                feature_schema_version="aegis-flow-node-v1",
                graph_snapshot_ref="sha256:test-snapshot",
                candidate_count=len(leads),
                candidates_scored=len(leads),
                invalid_candidate_count=0,
                candidate_set_truncated=False,
                top_k=top_k,
                leads=tuple(leads[:top_k]),
            )

    monkeypatch.setattr(police_intelligence, "FlowInferenceEngine", StubEngine)


def _request(case_id):
    return police_intelligence.get_case_flow_suggestions(
        case_id=case_id,
        top_k=20,
        current_user=object(),
        db=_ReadOnlyDb(),
    )


def test_authorized_inference_response_preserves_provenance_and_does_not_mutate_data(monkeypatch):
    case_id = uuid.uuid4()
    graph = _graph(str(case_id))
    before = copy.deepcopy(graph)
    _configure_case(monkeypatch, case_id, graph)
    entity_ids = sorted(node_id for node_id, node in graph.nodes.items() if node.node_kind == "ENTITY")[:2]
    _stub_engine(
        monkeypatch,
        [
            CandidateLead(
                source=NodeReference(entity_ids[0], graph.nodes[entity_ids[0]].entity_type),
                target=NodeReference(entity_ids[1], graph.nodes[entity_ids[1]].entity_type),
                relationship_score=0.81,
                evidence_provenance=EvidenceProvenance(("event-a",), ("evidence-a",)),
            )
        ],
    )
    monkeypatch.setattr(police_intelligence.settings, "FLOW_SAGE_ARTIFACT_DIR", "local-model")

    body = _request(case_id)

    assert body.available is True
    assert body.case_id == case_id
    assert body.model_version
    assert body.feature_schema_version
    assert body.graph_snapshot_ref.startswith("sha256:")
    assert body.top_k == 20
    assert body.is_unverified_lead is True
    assert len(body.leads) <= 20
    assert body.leads
    assert body.leads[0].evidence_provenance.source_event_ids
    assert body.leads[0].evidence_provenance.source_evidence_ids
    assert graph == before


def test_unauthorized_case_access_is_rejected_before_graph_or_model_access(monkeypatch):
    case_id = uuid.uuid4()

    def deny(*args):
        raise HTTPException(status_code=403, detail="not assigned")

    monkeypatch.setattr(police_intelligence, "verify_io_case_access", deny)
    monkeypatch.setattr(police_intelligence, "build_flow_graph", lambda *args: pytest.fail("graph built before access"))

    with pytest.raises(HTTPException) as error:
        _request(case_id)
    assert error.value.status_code == 403


def test_missing_artifact_returns_explicit_unavailable_response(monkeypatch):
    case_id = uuid.uuid4()
    _configure_case(monkeypatch, case_id, _graph(str(case_id)))
    monkeypatch.setattr(police_intelligence.settings, "FLOW_SAGE_ARTIFACT_DIR", None)

    response = _request(case_id)
    assert response.available is False
    assert "FLOW_SAGE_ARTIFACT_DIR" in response.message
    assert response.leads == []


def test_configured_but_missing_model_files_return_unavailable(monkeypatch, tmp_path):
    case_id = uuid.uuid4()
    _configure_case(monkeypatch, case_id, _graph(str(case_id)))
    monkeypatch.setattr(police_intelligence.settings, "FLOW_SAGE_ARTIFACT_DIR", str(tmp_path / "not-present"))

    response = _request(case_id)
    assert response.available is False
    assert "missing or incompatible" in response.message
    assert response.leads == []


def test_incompatible_artifact_returns_safe_unavailable_response(monkeypatch):
    case_id = uuid.uuid4()
    _configure_case(monkeypatch, case_id, _graph(str(case_id)))
    monkeypatch.setattr(police_intelligence.settings, "FLOW_SAGE_ARTIFACT_DIR", "local-model")

    class IncompatibleEngine:
        @classmethod
        def from_artifact(cls, *args, **kwargs):
            raise ArtifactCompatibilityError("details")

    monkeypatch.setattr(police_intelligence, "FlowInferenceEngine", IncompatibleEngine)
    response = _request(case_id)
    assert response.available is False
    assert "incompatible" in response.message


def test_inference_failure_returns_service_unavailable_without_internal_details(monkeypatch):
    case_id = uuid.uuid4()
    _configure_case(monkeypatch, case_id, _graph(str(case_id)))
    monkeypatch.setattr(police_intelligence.settings, "FLOW_SAGE_ARTIFACT_DIR", "local-model")

    class BrokenEngine:
        @classmethod
        def from_artifact(cls, *args, **kwargs):
            return cls()

        def infer(self, graph, *, top_k):
            raise InferenceInputError("sensitive internal details")

    monkeypatch.setattr(police_intelligence, "FlowInferenceEngine", BrokenEngine)
    with pytest.raises(HTTPException) as error:
        _request(case_id)
    assert error.value.status_code == 503
    assert "sensitive internal details" not in error.value.detail


def test_empty_candidates_return_successful_empty_suggestion_list(monkeypatch):
    case_id = uuid.uuid4()
    _configure_case(monkeypatch, case_id, FlowGraph(case_id=str(case_id)))
    monkeypatch.setattr(police_intelligence.settings, "FLOW_SAGE_ARTIFACT_DIR", "local-model")
    _stub_engine(monkeypatch, [])

    response = _request(case_id)
    assert response.available is True
    assert response.leads == []
    assert response.candidates_scored == 0


def test_case_graph_mismatch_is_rejected_to_preserve_case_isolation(monkeypatch):
    case_id = uuid.uuid4()
    _configure_case(monkeypatch, case_id, _graph(str(uuid.uuid4())))
    monkeypatch.setattr(police_intelligence.settings, "FLOW_SAGE_ARTIFACT_DIR", "local-model")
    _stub_engine(monkeypatch, [])

    with pytest.raises(HTTPException) as error:
        _request(case_id)
    assert error.value.status_code == 503


def test_route_is_registered_as_case_scoped_get():
    matching = [
        route
        for route in police_intelligence.router.routes
        if getattr(route, "path", None) == "/police/cases/{case_id}/intelligence/flow-suggestions"
    ]
    assert len(matching) == 1
    assert matching[0].methods == {"GET"}
