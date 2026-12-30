import pytest

from app.services.intelligence.flow_inference import CandidateLead, EvidenceProvenance, NodeReference
from app.services.intelligence.intelligence_fusion import FusionWeights, fuse_model_suggestions
from app.services.intelligence.lead_ranking_dataset import CandidateProvenance
from app.services.intelligence.lead_ranking_inference import ExplainedRankedLead


def _flow(source, target, score, *, events=(), evidence=(), explanation="FlowSAGE explanation"):
    return CandidateLead(
        source=NodeReference(source, "PHONE"),
        target=NodeReference(target, "PHONE"),
        relationship_score=score,
        evidence_provenance=EvidenceProvenance(tuple(events), tuple(evidence)),
        explanation=explanation,
    )


def _ranker(source, target, score, *, events=(), evidence=(), explanation=None):
    return ExplainedRankedLead(
        lead_fingerprint="unused-by-fuser",
        left_node_id=source,
        right_node_id=target,
        left_entity_type="PHONE",
        right_entity_type="PHONE",
        relevance_score=score,
        provenance=CandidateProvenance(tuple(events), tuple(evidence)),
        explanation=explanation or {"positive_contributions": [{"feature_index": 1}]},
    )


def test_candidate_matching_uses_undirected_stable_entity_references():
    results = fuse_model_suggestions(
        case_id="case-a",
        flow_sage_leads=[_flow("entity:a", "entity:b", 0.8)],
        lead_ranking_leads=[_ranker("entity:b", "entity:a", 0.4)],
    )
    assert len(results) == 1
    assert results[0].source_node_id == "entity:a"
    assert results[0].target_node_id == "entity:b"
    assert results[0].flow_sage_score == 0.8
    assert results[0].lead_ranking_score == 0.4


def test_weighted_fusion_and_ordering_are_deterministic():
    flow = [_flow("entity:a", "entity:b", 0.8), _flow("entity:c", "entity:d", 0.2)]
    ranker = [_ranker("entity:b", "entity:a", 0.4), _ranker("entity:d", "entity:c", 0.6)]
    weights = FusionWeights(flow_sage=0.25, lead_ranking=0.75)
    first = fuse_model_suggestions(case_id="case-a", flow_sage_leads=flow, lead_ranking_leads=ranker, weights=weights)
    second = fuse_model_suggestions(case_id="case-a", flow_sage_leads=flow, lead_ranking_leads=ranker, weights=weights)
    assert first == second
    assert [item.fused_score for item in first] == pytest.approx([0.5, 0.5])
    assert [item.source_node_id for item in first] == ["entity:a", "entity:c"]


def test_agreement_score_disagreement_and_single_model_candidates_are_distinguished():
    results = fuse_model_suggestions(
        case_id="case-a",
        flow_sage_leads=[_flow("entity:a", "entity:b", 0.8), _flow("entity:c", "entity:d", 0.95)],
        lead_ranking_leads=[_ranker("entity:b", "entity:a", 0.75), _ranker("entity:e", "entity:f", 0.8)],
        weights=FusionWeights(score_disagreement_threshold=0.1),
    )
    status_by_pair = {(item.source_node_id, item.target_node_id): item.agreement_status for item in results}
    assert status_by_pair[("entity:a", "entity:b")] == "AGREEMENT"
    assert status_by_pair[("entity:c", "entity:d")] == "FLOW_SAGE_ONLY"
    assert status_by_pair[("entity:e", "entity:f")] == "LEAD_RANKER_ONLY"

    disagreement = fuse_model_suggestions(
        case_id="case-a",
        flow_sage_leads=[_flow("entity:a", "entity:b", 0.95)],
        lead_ranking_leads=[_ranker("entity:a", "entity:b", 0.1)],
        weights=FusionWeights(score_disagreement_threshold=0.2),
    )
    assert disagreement[0].agreement_status == "SCORE_DISAGREEMENT"


def test_provenance_and_individual_explanations_are_preserved_and_merged():
    shap = {"positive_contributions": [{"feature_index": 3, "shap_contribution": 0.2}]}
    results = fuse_model_suggestions(
        case_id="case-a",
        flow_sage_leads=[_flow("entity:a", "entity:b", 0.6, events=["event-a"], evidence=["evidence-a"])],
        lead_ranking_leads=[_ranker("entity:a", "entity:b", 0.7, events=["event-b"], evidence=["evidence-b"], explanation=shap)],
    )
    lead = results[0]
    assert lead.flow_sage_explanation == "FlowSAGE explanation"
    assert lead.lead_ranking_explanation == shap
    assert lead.flow_sage_source_event_ids == ("event-a",)
    assert lead.lead_ranking_source_event_ids == ("event-b",)
    assert lead.source_event_ids == ("event-a", "event-b")
    assert lead.source_evidence_ids == ("evidence-a", "evidence-b")


def test_missing_model_and_top_k_are_supported_and_weights_validated():
    only_flow = fuse_model_suggestions(
        case_id="case-a", flow_sage_leads=[_flow("entity:a", "entity:b", 0.6)], lead_ranking_leads=[]
    )
    assert len(only_flow) == 1
    assert only_flow[0].lead_ranking_score is None
    assert fuse_model_suggestions(case_id="case-a", flow_sage_leads=[], lead_ranking_leads=[]) == ()
    assert len(fuse_model_suggestions(
        case_id="case-a",
        flow_sage_leads=[_flow("entity:a", "entity:b", 0.6), _flow("entity:c", "entity:d", 0.5)],
        lead_ranking_leads=[], top_k=1,
    )) == 1
    with pytest.raises(ValueError):
        FusionWeights(flow_sage=0.0, lead_ranking=0.0).validate()
