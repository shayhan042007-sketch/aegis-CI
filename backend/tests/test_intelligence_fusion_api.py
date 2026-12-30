import uuid

import pytest
from fastapi import HTTPException

import app.api.v1.police_intelligence as police_intelligence
from app.services.intelligence.flow_graph import FlowGraph
from app.services.intelligence.flow_inference import (
    CandidateLead,
    EvidenceProvenance,
    InferenceResult,
    NodeReference,
)
from app.services.intelligence.lead_ranking_dataset import CandidateProvenance
from app.services.intelligence.lead_ranking_inference import (
    ExplainedRankedLead,
    LeadRankingInferenceResult,
)
from app.services.intelligence.lead_ranking_model import ModelCompatibilityError, RankingResult


class _ReadOnlyDb:
    def execute(self, *args, **kwargs):
        raise AssertionError("fusion endpoint must use a stubbed graph and perform no DB writes")

    add = execute
    commit = execute


def _flow_result(case_id, *, snapshot="sha256:shared"):
    lead = CandidateLead(
        source=NodeReference("entity:a", "PHONE"),
        target=NodeReference("entity:b", "PHONE"),
        relationship_score=0.8,
        evidence_provenance=EvidenceProvenance(("event-flow",), ("evidence-flow",)),
        explanation="FlowSAGE says review this observed graph context.",
    )
    return InferenceResult(
        case_id=str(case_id), model_version="aegis-flow-sage-v1",
        feature_schema_version="aegis-flow-node-v1", graph_snapshot_ref=snapshot,
        candidate_count=1, candidates_scored=1, invalid_candidate_count=0,
        candidate_set_truncated=False, top_k=20, leads=(lead,),
    )


def _ranker_result(case_id, *, snapshot="sha256:shared"):
    lead = ExplainedRankedLead(
        lead_fingerprint="unused",
        left_node_id="entity:b", right_node_id="entity:a",
        left_entity_type="PHONE", right_entity_type="PHONE",
        relevance_score=0.6,
        provenance=CandidateProvenance(("event-rank",), ("evidence-rank",)),
        explanation={"positive_contributions": [], "negative_contributions": [], "contribution_space": "raw LightGBM margin (log-odds)", "expected_value": 0.0, "raw_model_output": 0.4, "additivity_verified": True},
    )
    return LeadRankingInferenceResult(
        case_id=str(case_id), model_version="aegis-lead-ranker-lgbm-v1",
        model_artifact_sha256="b" * 64, feature_schema_version="aegis-lead-ranking-v1",
        graph_snapshot_ref=snapshot, ranking=RankingResult(1, 1, 0, False, 20, ()), leads=(lead,),
    )


def _request(case_id):
    return police_intelligence.get_unified_intelligence_suggestions(
        case_id=case_id, top_k=20, current_user=object(), db=_ReadOnlyDb()
    )


def _configure(monkeypatch, case_id, *, flow_result=None, ranker_result=None, flow_failure=False, ranker_failure=False):
    graph = FlowGraph(case_id=str(case_id))
    monkeypatch.setattr(police_intelligence, "verify_io_case_access", lambda db, requested, user: requested == case_id)
    monkeypatch.setattr(police_intelligence, "build_flow_graph", lambda db, requested: graph)
    monkeypatch.setattr(police_intelligence.settings, "FLOW_SAGE_ARTIFACT_DIR", "flow-artifact" if flow_result or flow_failure else None)
    monkeypatch.setattr(police_intelligence.settings, "LEAD_RANKER_ARTIFACT_DIR", "ranker-artifact" if ranker_result or ranker_failure else None)

    class FlowEngine:
        @classmethod
        def from_artifact(cls, *args, **kwargs):
            if flow_failure:
                raise police_intelligence.ArtifactCompatibilityError("private flow artifact detail")
            return cls()

        def infer(self, requested_graph, *, top_k):
            assert requested_graph is graph
            return flow_result

    class RankerEngine:
        @classmethod
        def from_artifact(cls, *args, **kwargs):
            if ranker_failure:
                raise ModelCompatibilityError("private ranker artifact detail")
            return cls()

        def infer(self, requested_graph, *, top_k):
            assert requested_graph is graph
            return ranker_result

    monkeypatch.setattr(police_intelligence, "FlowInferenceEngine", FlowEngine)
    monkeypatch.setattr(police_intelligence, "LeadRankingInferenceEngine", RankerEngine)


def test_authorized_fusion_matches_candidates_preserves_scores_explanations_and_provenance(monkeypatch):
    case_id = uuid.uuid4()
    flow, ranker = _flow_result(case_id), _ranker_result(case_id)
    _configure(monkeypatch, case_id, flow_result=flow, ranker_result=ranker)

    response = _request(case_id)

    assert response.available is True
    assert response.graph_snapshots_match is True
    assert response.flow_sage.model_version == flow.model_version
    assert response.lead_ranking.model_artifact_sha256 == "b" * 64
    assert len(response.suggestions) == 1
    lead = response.suggestions[0]
    assert lead.flow_sage_score == 0.8
    assert lead.lead_ranking_score == 0.6
    assert lead.fused_score == pytest.approx(0.7)
    assert lead.agreement_status == "AGREEMENT"
    assert lead.flow_sage_explanation == flow.leads[0].explanation
    assert lead.lead_ranking_explanation.additivity_verified is True
    assert lead.evidence_provenance.source_event_ids == ["event-flow", "event-rank"]
    assert lead.evidence_provenance.source_evidence_ids == ["evidence-flow", "evidence-rank"]


def test_single_model_unavailability_returns_partial_results(monkeypatch):
    case_id = uuid.uuid4()
    _configure(monkeypatch, case_id, flow_result=_flow_result(case_id), ranker_failure=True)
    response = _request(case_id)
    assert response.available is True
    assert response.flow_sage.available is True
    assert response.lead_ranking.available is False
    assert response.suggestions[0].agreement_status == "FLOW_SAGE_ONLY"
    assert response.suggestions[0].lead_ranking_score is None


def test_both_models_missing_or_incompatible_return_available_false(monkeypatch):
    case_id = uuid.uuid4()
    _configure(monkeypatch, case_id, flow_failure=True, ranker_failure=True)
    response = _request(case_id)
    assert response.available is False
    assert response.suggestions == []
    assert response.flow_sage.available is False
    assert response.lead_ranking.available is False


def test_unauthorized_case_access_is_rejected_before_model_loading(monkeypatch):
    case_id = uuid.uuid4()
    monkeypatch.setattr(
        police_intelligence, "verify_io_case_access",
        lambda *args: (_ for _ in ()).throw(HTTPException(status_code=403, detail="not assigned")),
    )
    monkeypatch.setattr(police_intelligence, "FlowInferenceEngine", lambda: pytest.fail("model loaded"))
    with pytest.raises(HTTPException) as error:
        _request(case_id)
    assert error.value.status_code == 403


def test_existing_model_and_m25_routes_remain_registered():
    routes = {route.path: route.methods for route in police_intelligence.router.routes}
    assert routes["/police/cases/{case_id}/intelligence/flow-suggestions"] == {"GET"}
    assert routes["/police/cases/{case_id}/intelligence/lead-ranking-suggestions"] == {"GET"}
    assert routes["/police/cases/{case_id}/intelligence/lead-ranking-reviews"] == {"POST"}
    assert routes["/police/cases/{case_id}/intelligence/unified-suggestions"] == {"GET"}
