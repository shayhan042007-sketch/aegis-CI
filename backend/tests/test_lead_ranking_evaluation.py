import json
from dataclasses import replace
import inspect

import pytest

from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.lead_ranking_dataset import build_lead_ranking_dataset
from app.services.intelligence.lead_ranking_evaluation import (
    deterministic_baseline_score,
    evaluate_test_split,
    explain_candidate,
    global_shap_feature_importance,
    ranking_metrics,
    run_synthetic_lead_ranking_evaluation,
)
from app.services.intelligence.lead_ranking_model import train_lead_ranker


def _dataset(seed=1802):
    cases = generate_synthetic_flow_cases(cases_per_template=1, seed=seed)
    return cases, build_lead_ranking_dataset(cases, seed=seed)


def _trained(tmp_path, seed=1810):
    _, dataset = _dataset()
    result = train_lead_ranker(
        dataset,
        tmp_path / "model",
        seed=seed,
        max_rounds=15,
        early_stopping_rounds=3,
        learning_rate=0.05,
        num_leaves=5,
        max_depth=3,
        min_data_in_leaf=2,
        lambda_l2=2.0,
    )
    return result.model, dataset


def test_ranking_metrics_calculate_top_k_mrr_and_pairwise_auc():
    metrics = ranking_metrics([1, 0, 1, 0], [0.9, 0.8, 0.7, 0.1], k=2)
    assert metrics["precision_at_k"] == 0.5
    assert metrics["recall_at_k"] == 0.5
    assert metrics["ndcg_at_k"] == pytest.approx(1.0 / (1.0 + 1.0 / 1.584962500721156))
    assert metrics["mean_reciprocal_rank"] == 1.0
    assert metrics["roc_auc"] == 0.75
    assert metrics["pr_auc"] is not None


def test_empty_and_single_class_groups_mark_undefined_metrics():
    empty = ranking_metrics([], [], k=3)
    assert empty["precision_at_k"] is None
    assert empty["recall_at_k"] is None
    assert empty["ndcg_at_k"] is None
    assert empty["mean_reciprocal_rank"] is None
    assert empty["roc_auc"] is None and empty["pr_auc"] is None

    no_relevant = ranking_metrics([0, 0], [0.8, 0.2], k=5)
    assert no_relevant["precision_at_k"] == 0.0
    assert no_relevant["recall_at_k"] is None
    assert no_relevant["ndcg_at_k"] is None
    assert no_relevant["mean_reciprocal_rank"] == 0.0
    assert no_relevant["roc_auc"] is None and no_relevant["pr_auc"] is None

    all_relevant = ranking_metrics([1, 1], [0.4, 0.3], k=2)
    assert all_relevant["precision_at_k"] == 1.0
    assert all_relevant["recall_at_k"] == 1.0
    assert all_relevant["ndcg_at_k"] == 1.0
    assert all_relevant["roc_auc"] is None and all_relevant["pr_auc"] is None


def test_deterministic_baseline_uses_features_only_and_is_label_blind():
    cases, dataset = _dataset(seed=1803)
    row = dataset.splits["test"][0]
    before = deterministic_baseline_score(row.features)
    assert list(inspect.signature(deterministic_baseline_score).parameters) == ["features"]
    for node_id in cases[0].entity_identity_labels:
        cases[0].entity_identity_labels[node_id] = "changed-hidden-label"
    changed_candidate = replace(row, relevance_label=1 - row.relevance_label, is_hard_negative=not row.is_hard_negative)
    assert deterministic_baseline_score(changed_candidate.features) == before
    assert 0.0 <= before <= 1.0


def test_evaluation_reads_only_test_partition_after_model_is_fitted(tmp_path):
    model, dataset = _trained(tmp_path)

    class TestOnlySplits(dict):
        def __getitem__(self, key):
            if key != "test":
                raise AssertionError("evaluation read a non-test split")
            return super().__getitem__(key)

    test_only = replace(dataset, splits=TestOnlySplits(dataset.splits))
    report = evaluate_test_split(model, test_only, k_values=(1, 3), shap_max_samples=100)
    assert report["test_prediction_passes"] == 1
    assert report["test_candidate_count"] == len(dataset.splits["test"])
    assert set(report["model_metrics"]) == {"1", "3"}


def test_shap_local_and_global_explanations_align_with_model_features_and_repeat(tmp_path):
    model, dataset = _trained(tmp_path)
    candidate = dataset.splits["test"][0]
    local_first = explain_candidate(model, candidate.features, top_n=100)
    local_second = explain_candidate(model, candidate.features, top_n=100)
    assert local_first == local_second
    assert local_first["model_version"] == model.metadata["model_version"]
    assert local_first["feature_schema_version"] == model.metadata["feature_schema_version"]
    assert 0.0 <= local_first["model_score"] <= 1.0
    assert local_first["additivity_verified"] is True
    assert local_first["expected_value"] + sum(
        item["shap_contribution"]
        for item in local_first["positive_contributions"] + local_first["negative_contributions"]
    ) == pytest.approx(local_first["raw_model_output"], abs=1e-6)
    assert "left_node_id" not in local_first and "right_node_id" not in local_first
    assert "provenance" not in local_first and "relevance_label" not in local_first
    assert all(item["display_name"] for item in local_first["positive_contributions"] + local_first["negative_contributions"])

    feature_rows = [row.features for row in dataset.splits["test"]]
    global_first = global_shap_feature_importance(model, feature_rows, max_samples=100)
    global_second = global_shap_feature_importance(model, feature_rows, max_samples=100)
    assert global_first == global_second
    assert global_first["sample_count"] == len(feature_rows)
    aligned_names = [
        item["feature_name"]
        for item in sorted(global_first["importance"], key=lambda item: item["feature_index"])
    ]
    assert aligned_names == list(model.booster.feature_name())
    assert all(item["display_name"] for item in global_first["importance"])
    assert "node_id" not in json.dumps(global_first)
    assert "relevance_label" not in json.dumps(global_first)


def test_report_is_reproducible_aggregated_and_separate_from_model_artifacts(tmp_path):
    _, dataset = _dataset(seed=1804)
    report_path = tmp_path / "reports" / "m2_3_report.json"
    report = run_synthetic_lead_ranking_evaluation(
        dataset,
        tmp_path / "model_artifacts",
        report_path,
        seed=93,
        k_values=(1, 3),
        shap_max_samples=100,
        training_configuration={
            "max_rounds": 15,
            "early_stopping_rounds": 3,
            "learning_rate": 0.05,
            "num_leaves": 5,
            "max_depth": 3,
            "min_data_in_leaf": 2,
            "lambda_l2": 2.0,
        },
    )
    saved = json.loads(report_path.read_text(encoding="utf-8"))
    assert saved == report
    assert report["test_prediction_passes"] == 1
    assert report["test_split_used_for_training_or_model_selection"] is False
    assert not any(report["dataset_split_counts"]["template_overlap"].values())
    assert report["baseline_methodology"]["model_tuning"] == "none; coefficients fixed before test evaluation"
    assert report["hard_negative_analysis"]
    assert report["shap"]["global_feature_importance"]["importance"]
    assert "node_id" not in json.dumps(report)
    assert "source_evidence_ids" not in json.dumps(report)


def test_report_path_inside_artifact_directory_is_rejected(tmp_path):
    _, dataset = _dataset(seed=1805)
    artifact_dir = tmp_path / "model_artifacts"
    with pytest.raises(ValueError, match="outside the model artifact directory"):
        run_synthetic_lead_ranking_evaluation(
            dataset,
            artifact_dir,
            artifact_dir / "report.json",
            training_configuration={"max_rounds": 1, "early_stopping_rounds": 1},
        )
