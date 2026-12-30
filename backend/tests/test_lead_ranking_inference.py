import copy

import pytest

from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.lead_ranking_dataset import build_lead_ranking_dataset
from app.services.intelligence.lead_ranking_evaluation import explain_candidate
from app.services.intelligence.lead_ranking_features import encode_candidate_features
from app.services.intelligence.lead_ranking_inference import (
    API_MAX_TOP_K,
    LeadRankingInferenceEngine,
    generate_case_candidates,
)
from app.services.intelligence.lead_ranking_model import train_lead_ranker


def _trained_model(tmp_path):
    cases = generate_synthetic_flow_cases(cases_per_template=1, seed=9201)
    dataset = build_lead_ranking_dataset(cases, seed=9201)
    return train_lead_ranker(
        dataset,
        tmp_path / "lead-ranker",
        seed=9202,
        max_rounds=12,
        early_stopping_rounds=3,
        num_leaves=5,
        min_data_in_leaf=2,
    ).model


def test_inference_ranks_bounded_candidates_preserves_provenance_and_shap_alignment(tmp_path):
    graph = copy.deepcopy(generate_synthetic_flow_cases(cases_per_template=1, seed=9201)[0].graph)
    model = _trained_model(tmp_path)
    before = copy.deepcopy(graph)

    result = LeadRankingInferenceEngine(model, max_candidates=5).infer(graph, top_k=2)

    assert result.model_version == model.metadata["model_version"]
    assert result.feature_schema_version == model.metadata["feature_schema_version"]
    assert result.graph_snapshot_ref.startswith("sha256:")
    assert result.ranking.candidates_scored <= 5
    assert result.ranking.candidate_set_truncated is True
    assert len(result.leads) <= 2
    assert graph == before
    assert result.leads
    lead = result.leads[0]
    assert lead.provenance.source_event_ids
    assert lead.provenance.source_evidence_ids
    expected_features = encode_candidate_features(graph, lead.left_node_id, lead.right_node_id)
    expected_explanation = explain_candidate(model, expected_features, top_n=5)
    assert lead.explanation == expected_explanation
    assert lead.explanation["additivity_verified"] is True
    assert all(item["feature_index"] < model.booster.num_feature() for item in (
        lead.explanation["positive_contributions"] + lead.explanation["negative_contributions"]
    ))


def test_candidate_generation_is_deterministic_and_excludes_observed_relationships():
    graph = copy.deepcopy(generate_synthetic_flow_cases(cases_per_template=1, seed=9201)[0].graph)
    candidates = list(generate_case_candidates(graph, max_candidates=8))
    assert candidates == list(generate_case_candidates(graph, max_candidates=8))
    assert len(candidates) <= 8
    observed = {
        tuple(sorted((edge.source, edge.target)))
        for edge in graph.edges
        if graph.nodes[edge.source].node_kind == graph.nodes[edge.target].node_kind == "ENTITY"
    }
    assert all(tuple(sorted((row.left_node_id, row.right_node_id))) not in observed for row in candidates)


def test_top_k_is_bounded(tmp_path):
    graph = copy.deepcopy(generate_synthetic_flow_cases(cases_per_template=1, seed=9201)[0].graph)
    model = _trained_model(tmp_path)
    with pytest.raises(ValueError):
        LeadRankingInferenceEngine(model).infer(graph, top_k=API_MAX_TOP_K + 1)
