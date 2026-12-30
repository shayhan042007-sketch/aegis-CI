import copy
import uuid

import pytest
from fastapi import HTTPException

import app.api.v1.police_intelligence as police_intelligence
from app.schemas.intelligence import LeadRankingSuggestionsResponse
from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.flow_graph import FlowGraph
from app.services.intelligence.lead_ranking_inference import (
    ExplainedRankedLead,
    LeadRankingInferenceResult,
)
from app.services.intelligence.lead_ranking_dataset import CandidateProvenance
from app.services.intelligence.lead_ranking_model import RankingResult


class ReadOnlyDb:
    def execute(self, *args, **kwargs):
        raise AssertionError("the endpoint should use the stubbed graph and must not write")

    def add(self, *args, **kwargs):
        raise AssertionError("suggestions must not write database state")

    def commit(self):
        raise AssertionError("suggestions must not commit database state")


def _graph(case_id):
    graph = copy.deepcopy(generate_synthetic_flow_cases(cases_per_template=1, seed=9201)[0].graph)
    graph.case_id = str(case_id)
    return graph


def _request(case_id, top_k=20):
    return police_intelligence.get_case_lead_ranking_suggestions(
        case_id=case_id, top_k=top_k, current_user=object(), db=ReadOnlyDb()
    )


def _configure(monkeypatch, case_id, graph):
    monkeypatch.setattr(police_intelligence, "verify_io_case_access", lambda db, requested, user: requested == case_id)
    monkeypatch.setattr(police_intelligence, "build_flow_graph", lambda db, requested: graph)
    monkeypatch.setattr(police_intelligence.settings, "LEAD_RANKER_ARTIFACT_DIR", "local-ranker")


def _stub_engine(monkeypatch, graph):
    nodes = [node for node in graph.nodes.values() if node.node_kind == "ENTITY"]
    lead = ExplainedRankedLead(
        lead_fingerprint="a" * 64,
        left_node_id=nodes[0].node_id,
        right_node_id=nodes[1].node_id,
        left_entity_type=nodes[0].entity_type,
        right_entity_type=nodes[1].entity_type,
        relevance_score=0.73,
        provenance=CandidateProvenance(("event-source",), ("evidence-source",)),
        explanation={
            "contribution_space": "raw LightGBM margin (log-odds)",
            "expected_value": -0.1,
            "raw_model_output": 0.8,
            "additivity_verified": True,
            "positive_contributions": [{
                "feature_index": 2, "feature_name": "shared_event_count_log1p",
                "display_name": "Shared Event Count", "feature_value": 0.2,
                "shap_contribution": 0.9,
            }],
            "negative_contributions": [],
        },
    )

    class StubEngine:
        @classmethod
        def from_artifact(cls, *args, **kwargs):
            return cls()

        def infer(self, requested_graph, *, top_k):
            assert requested_graph is graph
            return LeadRankingInferenceResult(
                case_id=str(requested_graph.case_id),
                model_version="aegis-lead-ranker-lgbm-v1",
                model_artifact_sha256="b" * 64,
                feature_schema_version="aegis-lead-ranking-v1",
                graph_snapshot_ref="sha256:stub",
                ranking=RankingResult(3, 3, 0, False, top_k, ()),
                leads=(lead,),
            )

    monkeypatch.setattr(police_intelligence, "LeadRankingInferenceEngine", StubEngine)


def test_authorized_suggestions_preserve_explanation_and_provenance_without_mutation(monkeypatch):
    case_id = uuid.uuid4()
    graph = _graph(case_id)
    before = copy.deepcopy(graph)
    _configure(monkeypatch, case_id, graph)
    _stub_engine(monkeypatch, graph)

    response = _request(case_id)

    assert isinstance(response, LeadRankingSuggestionsResponse)
    assert response.available is True
    assert response.suggestions[0].label == "UNVERIFIED INVESTIGATIVE LEAD"
    assert response.suggestions[0].evidence_provenance.source_event_ids == ["event-source"]
    assert response.suggestions[0].evidence_provenance.source_evidence_ids == ["evidence-source"]
    assert response.suggestions[0].explanation.additivity_verified is True
    assert response.suggestions[0].explanation.positive_contributions[0].feature_index == 2
    assert graph == before


def test_unauthorized_case_access_is_rejected_before_artifact_or_graph_access(monkeypatch):
    case_id = uuid.uuid4()
    monkeypatch.setattr(
        police_intelligence, "verify_io_case_access",
        lambda *args: (_ for _ in ()).throw(HTTPException(status_code=403, detail="not assigned")),
    )
    monkeypatch.setattr(police_intelligence, "build_flow_graph", lambda *args: pytest.fail("graph accessed"))

    with pytest.raises(HTTPException) as error:
        _request(case_id)
    assert error.value.status_code == 403


def test_missing_and_incompatible_artifact_return_unavailable(monkeypatch, tmp_path):
    case_id = uuid.uuid4()
    _configure(monkeypatch, case_id, _graph(case_id))
    monkeypatch.setattr(police_intelligence.settings, "LEAD_RANKER_ARTIFACT_DIR", None)
    assert _request(case_id).available is False

    monkeypatch.setattr(
        police_intelligence.settings,
        "LEAD_RANKER_ARTIFACT_DIR",
        str(tmp_path / "missing-model-files"),
    )
    missing_files = _request(case_id)
    assert missing_files.available is False
    assert "missing or incompatible" in missing_files.message

    class IncompatibleEngine:
        @classmethod
        def from_artifact(cls, *args, **kwargs):
            raise police_intelligence.ModelCompatibilityError("private detail")

    monkeypatch.setattr(police_intelligence.settings, "LEAD_RANKER_ARTIFACT_DIR", "bad-artifact")
    monkeypatch.setattr(police_intelligence, "LeadRankingInferenceEngine", IncompatibleEngine)
    response = _request(case_id)
    assert response.available is False
    assert "incompatible" in response.message


def test_route_is_separate_get_and_flow_sage_route_remains_registered():
    routes = {route.path: route.methods for route in police_intelligence.router.routes}
    assert routes["/police/cases/{case_id}/intelligence/lead-ranking-suggestions"] == {"GET"}
    assert routes["/police/cases/{case_id}/intelligence/flow-suggestions"] == {"GET"}
