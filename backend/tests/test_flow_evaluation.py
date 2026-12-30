import inspect

import torch

from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.flow_dataset import generate_pair_examples, split_cases_by_template
from app.services.intelligence.flow_evaluation import (
    binary_metrics,
    cosine_baseline_score,
    evaluate_test_split,
    run_synthetic_evaluation,
)
from app.services.intelligence.flow_model import FlowSAGEModel


def test_binary_metrics_calculate_precision_recall_f1_auc_and_confusion():
    metrics = binary_metrics([1, 1, 0, 0], [0.9, 0.6, 0.4, 0.1], threshold=0.5)
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["f1_score"] == 1.0
    assert metrics["roc_auc"] == 1.0
    assert metrics["pr_auc"] == 1.0
    assert metrics["confusion_matrix"]["matrix"] == [[2, 0], [0, 2]]
    assert metrics["threshold"] == 0.5


def test_metrics_handle_empty_and_single_class_sets_without_inventing_auc():
    empty = binary_metrics([], [])
    assert empty["sample_count"] == 0
    assert empty["precision"] is empty["recall"] is empty["f1_score"] is None
    assert empty["roc_auc"] is empty["pr_auc"] is None
    assert empty["confusion_matrix"]["matrix"] == [[0, 0], [0, 0]]

    single_class = binary_metrics([0, 0, 0], [0.2, 0.8, 0.1])
    assert single_class["class_distribution"] == {"negative": 3, "positive": 0}
    assert single_class["roc_auc"] is None
    assert single_class["pr_auc"] is None
    assert "single-class" in single_class["status"]


def test_baseline_is_label_blind_and_uses_only_same_candidate_endpoints():
    case = generate_synthetic_flow_cases(cases_per_template=1)[0]
    examples = generate_pair_examples(case)
    pair = examples[0]
    before = cosine_baseline_score(case.graph, pair.left_node_id, pair.right_node_id)
    assert list(inspect.signature(cosine_baseline_score).parameters) == [
        "graph",
        "left_node_id",
        "right_node_id",
    ]
    for node_id in case.entity_identity_labels:
        case.entity_identity_labels[node_id] = "changed-hidden-label"
    after = cosine_baseline_score(case.graph, pair.left_node_id, pair.right_node_id)
    assert before == after
    assert 0.0 <= before <= 1.0


def test_test_evaluation_compares_both_methods_on_identical_pairs_and_preserves_weights():
    cases = generate_synthetic_flow_cases(cases_per_template=1, seed=311)
    splits = split_cases_by_template(cases, seed=311)
    model = FlowSAGEModel(hidden_dim=8, embedding_dim=4, dropout=0.0)
    model.train()
    weights_before = {name: tensor.detach().clone() for name, tensor in model.state_dict().items()}
    first = evaluate_test_split(model, splits["test"], threshold=0.5)
    second = evaluate_test_split(model, splits["test"], threshold=0.5)
    expected_pairs = sum(len(generate_pair_examples(case)) for case in splits["test"])
    assert first["candidate_pair_count"] == expected_pairs
    assert first["graphsage_metrics"]["sample_count"] == first["baseline_metrics"]["sample_count"]
    assert first["graphsage_metrics"]["sample_count"] == expected_pairs
    assert first["graphsage_metrics"] == second["graphsage_metrics"]
    assert first["baseline_metrics"] == second["baseline_metrics"]
    assert model.training is True
    assert all(torch.equal(weights_before[key], model.state_dict()[key]) for key in weights_before)
    assert first["hard_negative_analysis"]["benign_lookalikes"]["graphsage"]["count"] > 0


def test_end_to_end_report_uses_disjoint_templates_and_validation_selected_model(tmp_path):
    cases = generate_synthetic_flow_cases(cases_per_template=1, seed=902)
    report_path = tmp_path / "evaluation.json"
    report = run_synthetic_evaluation(
        cases,
        tmp_path / "artifact",
        report_path,
        seed=902,
        threshold=0.5,
        training_configuration={
            "hidden_dim": 8,
            "embedding_dim": 4,
            "dropout": 0.0,
            "max_epochs": 1,
            "patience": 1,
        },
    )
    assert report_path.exists()
    assert report["evaluation_scope"].startswith("synthetic-data evaluation only")
    assert not any(report["dataset_composition"]["template_overlap"].values())
    assert report["training_and_validation_configuration"]["training_configuration"]["test_split_used"] is False
    assert report["test_threshold"]["selection"].startswith("fixed before test")
    assert set(report["per_template"]) == set(report["dataset_composition"]["test"]["templates"])
    assert "does not aggregate graph neighborhoods or edge types" in report["baseline_methodology"]["limitations"]
