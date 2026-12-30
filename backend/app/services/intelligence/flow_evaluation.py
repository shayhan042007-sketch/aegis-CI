"""Held-out synthetic evaluation for GraphSAGE and a label-blind cosine baseline."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any

import torch

from app.seed.operation_nila import SyntheticFlowCase, generate_synthetic_flow_cases
from app.services.intelligence.flow_dataset import PairExample, generate_pair_examples, split_cases_by_template
from app.services.intelligence.flow_features import FEATURE_SCHEMA_VERSION, encode_graph
from app.services.intelligence.flow_model import MODEL_VERSION, FlowSAGEModel, graph_to_tensor
from app.services.intelligence.flow_training import train_flow_model

EVALUATION_VERSION = "aegis-flow-eval-v1"


@dataclass(frozen=True)
class ScoredPair:
    template_name: str
    label: int
    is_hard_negative: bool
    is_benign_lookalike: bool
    graphsage_score: float
    baseline_score: float


def _auc_metrics(labels: list[int], scores: list[float]) -> tuple[float | None, float | None]:
    positives = sum(label == 1 for label in labels)
    negatives = len(labels) - positives
    if positives == 0 or negatives == 0:
        return None, None

    positive_scores = [score for label, score in zip(labels, scores, strict=True) if label == 1]
    negative_scores = [score for label, score in zip(labels, scores, strict=True) if label == 0]
    wins = sum(
        1.0 if positive > negative else 0.5 if positive == negative else 0.0
        for positive in positive_scores
        for negative in negative_scores
    )
    roc_auc = wins / (positives * negatives)

    ranked = sorted(zip(labels, scores, strict=True), key=lambda row: row[1], reverse=True)
    seen_positive = 0
    seen_total = 0
    average_precision = 0.0
    index = 0
    while index < len(ranked):
        tied_score = ranked[index][1]
        group: list[int] = []
        while index < len(ranked) and ranked[index][1] == tied_score:
            group.append(ranked[index][0])
            index += 1
        group_positive = sum(group)
        previous_recall = seen_positive / positives
        seen_positive += group_positive
        seen_total += len(group)
        recall = seen_positive / positives
        precision = seen_positive / seen_total
        average_precision += (recall - previous_recall) * precision
    return roc_auc, average_precision


def binary_metrics(labels: list[int], scores: list[float], *, threshold: float = 0.5) -> dict[str, Any]:
    """Calculate threshold metrics and ranking metrics with explicit undefined cases."""
    if len(labels) != len(scores):
        raise ValueError("labels and scores must have equal lengths")
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must be in [0, 1]")
    if any(label not in (0, 1) for label in labels):
        raise ValueError("labels must be binary values 0 or 1")
    if any(not math.isfinite(score) or not 0.0 <= score <= 1.0 for score in scores):
        raise ValueError("scores must be finite probabilities in [0, 1]")

    predicted = [int(score >= threshold) for score in scores]
    tp = sum(actual == 1 and guess == 1 for actual, guess in zip(labels, predicted, strict=True))
    fp = sum(actual == 0 and guess == 1 for actual, guess in zip(labels, predicted, strict=True))
    tn = sum(actual == 0 and guess == 0 for actual, guess in zip(labels, predicted, strict=True))
    fn = sum(actual == 1 and guess == 0 for actual, guess in zip(labels, predicted, strict=True))
    actual_positive = tp + fn
    predicted_positive = tp + fp
    precision = tp / predicted_positive if predicted_positive else None
    recall = tp / actual_positive if actual_positive else None
    f1 = (
        (2.0 * precision * recall / (precision + recall))
        if precision is not None and recall is not None and precision + recall > 0.0
        else 0.0
        if precision is not None and recall is not None
        else None
    )
    roc_auc, pr_auc = _auc_metrics(labels, scores)
    class_counts = {"negative": len(labels) - actual_positive, "positive": actual_positive}
    if not labels:
        status = "undefined: empty test set"
    elif actual_positive == 0 or actual_positive == len(labels):
        status = "single-class test set; ranking AUC values are undefined"
    elif len(labels) < 20:
        status = "descriptive only: fewer than 20 candidate pairs"
    else:
        status = "descriptive synthetic-data metrics"
    return {
        "sample_count": len(labels),
        "class_distribution": class_counts,
        "threshold": threshold,
        "precision": precision,
        "recall": recall,
        "f1_score": f1,
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "confusion_matrix": {
            "labels": [0, 1],
            "matrix": [[tn, fp], [fn, tp]],
            "true_negative": tn,
            "false_positive": fp,
            "false_negative": fn,
            "true_positive": tp,
        },
        "status": status,
    }


def cosine_baseline_score(graph, left_node_id: str, right_node_id: str) -> float:
    """Fixed cosine similarity over M1.1 features; receives no labels or pair metadata."""
    features = encode_graph(graph)
    left = (*features[left_node_id].values, *features[left_node_id].missing_mask)
    right = (*features[right_node_id].values, *features[right_node_id].missing_mask)
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    cosine = sum(a * b for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)
    return min(1.0, max(0.0, cosine))


def _score_case_pairs(model: FlowSAGEModel, case: SyntheticFlowCase) -> list[ScoredPair]:
    examples = generate_pair_examples(case)
    if not examples:
        return []
    graph_tensor = graph_to_tensor(case.graph, device="cpu")
    node_index = {node_id: index for index, node_id in enumerate(graph_tensor.node_ids)}
    candidate_pairs = [row for row in examples if row.left_node_id in node_index and row.right_node_id in node_index]
    if not candidate_pairs:
        return []
    pairs = torch.tensor(
        [(node_index[row.left_node_id], node_index[row.right_node_id]) for row in candidate_pairs],
        dtype=torch.long,
        device="cpu",
    )
    with torch.no_grad():
        model_scores = model.score_pairs(graph_tensor, pairs).detach().cpu().tolist()
    benign_ids = set(case.benign_lookalike_node_ids)
    output = []
    for example, model_score in zip(candidate_pairs, model_scores, strict=True):
        # The baseline receives only the graph and pair endpoints, never labels.
        baseline_score = cosine_baseline_score(
            case.graph, example.left_node_id, example.right_node_id
        )
        output.append(
            ScoredPair(
                template_name=case.template_name,
                label=example.label,
                is_hard_negative=example.is_hard_negative,
                is_benign_lookalike=(
                    example.left_node_id in benign_ids or example.right_node_id in benign_ids
                ),
                graphsage_score=float(model_score),
                baseline_score=baseline_score,
            )
        )
    return output


def _metric_for(rows: list[ScoredPair], *, model_key: str, threshold: float) -> dict[str, Any]:
    return binary_metrics(
        [row.label for row in rows],
        [getattr(row, model_key) for row in rows],
        threshold=threshold,
    )


def _negative_analysis(rows: list[ScoredPair], *, score_key: str, threshold: float) -> dict[str, Any]:
    if not rows:
        return {
            "count": 0,
            "false_positives": 0,
            "false_positive_rate": None,
            "mean_score": None,
            "maximum_score": None,
        }
    scores = [getattr(row, score_key) for row in rows]
    false_positives = sum(score >= threshold for score in scores)
    return {
        "count": len(rows),
        "false_positives": false_positives,
        "false_positive_rate": false_positives / len(rows),
        "mean_score": mean(scores),
        "maximum_score": max(scores),
    }


def evaluate_test_split(
    model: FlowSAGEModel,
    test_cases: list[SyntheticFlowCase],
    *,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Make one prediction pass over each held-out test case and summarize it."""
    was_training = model.training
    model.eval()
    try:
        rows = [row for case in test_cases for row in _score_case_pairs(model, case)]
    finally:
        model.train(was_training)

    labels = [row.label for row in rows]
    graphsage = _metric_for(rows, model_key="graphsage_score", threshold=threshold)
    baseline = _metric_for(rows, model_key="baseline_score", threshold=threshold)
    comparison = {
        metric: (
            graphsage[metric] - baseline[metric]
            if graphsage[metric] is not None and baseline[metric] is not None
            else None
        )
        for metric in ("precision", "recall", "f1_score", "roc_auc", "pr_auc")
    }
    hard = [row for row in rows if row.label == 0 and row.is_hard_negative]
    benign = [row for row in rows if row.label == 0 and row.is_benign_lookalike]
    per_template: dict[str, Any] = {}
    for template in sorted({row.template_name for row in rows}):
        group = [row for row in rows if row.template_name == template]
        per_template[template] = {
            "sample_count": len(group),
            "graphsage": _metric_for(group, model_key="graphsage_score", threshold=threshold),
            "baseline": _metric_for(group, model_key="baseline_score", threshold=threshold),
        }
    return {
        "synthetic_data_only": True,
        "threshold": threshold,
        "candidate_pair_count": len(rows),
        "class_distribution": {"negative": labels.count(0), "positive": labels.count(1)},
        "graphsage_metrics": graphsage,
        "baseline_metrics": baseline,
        "performance_comparison_graphsage_minus_baseline": comparison,
        "hard_negative_analysis": {
            "all_hard_negatives": {
                "graphsage": _negative_analysis(hard, score_key="graphsage_score", threshold=threshold),
                "baseline": _negative_analysis(hard, score_key="baseline_score", threshold=threshold),
            },
            "benign_lookalikes": {
                "graphsage": _negative_analysis(benign, score_key="graphsage_score", threshold=threshold),
                "baseline": _negative_analysis(benign, score_key="baseline_score", threshold=threshold),
            },
        },
        "per_template": per_template,
    }


def _split_composition(splits: dict[str, list[SyntheticFlowCase]], test_result: dict) -> dict[str, Any]:
    composition: dict[str, Any] = {}
    for name in ("train", "validation"):
        cases = splits[name]
        examples = [pair for case in cases for pair in generate_pair_examples(case)]
        composition[name] = {
            "case_count": len(cases),
            "templates": sorted({case.template_name for case in cases}),
            "candidate_pair_count": len(examples),
            "class_distribution": {
                "negative": sum(pair.label == 0 for pair in examples),
                "positive": sum(pair.label == 1 for pair in examples),
            },
        }
    test_cases = splits["test"]
    composition["test"] = {
        "case_count": len(test_cases),
        "templates": sorted({case.template_name for case in test_cases}),
        "candidate_pair_count": test_result["candidate_pair_count"],
        "class_distribution": test_result["class_distribution"],
    }
    composition["template_overlap"] = {
        "train_validation": bool(set(composition["train"]["templates"]) & set(composition["validation"]["templates"])),
        "train_test": bool(set(composition["train"]["templates"]) & set(composition["test"]["templates"])),
        "validation_test": bool(set(composition["validation"]["templates"]) & set(composition["test"]["templates"])),
    }
    return composition


def run_synthetic_evaluation(
    cases: list[SyntheticFlowCase],
    artifact_directory: str | Path,
    report_path: str | Path,
    *,
    seed: int = 2026,
    threshold: float = 0.5,
    training_configuration: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Train/select on train+validation and evaluate test once with a fixed threshold."""
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must be in [0, 1]")
    config = training_configuration or {}
    trained = train_flow_model(cases, artifact_directory, seed=seed, **config)
    splits = split_cases_by_template(cases, seed=seed)
    train_templates = {case.template_name for case in splits["train"]}
    validation_templates = {case.template_name for case in splits["validation"]}
    test_templates = {case.template_name for case in splits["test"]}
    if (train_templates & validation_templates) or (train_templates & test_templates) or (validation_templates & test_templates):
        raise RuntimeError("template leakage detected between dataset splits")

    # This is the sole test prediction pass in one run_synthetic_evaluation call.
    test_evaluation = evaluate_test_split(trained.model, splits["test"], threshold=threshold)
    report = {
        "evaluation_version": EVALUATION_VERSION,
        "evaluation_scope": "synthetic-data evaluation only; not real-world investigative accuracy",
        "model_version": MODEL_VERSION,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "dataset_composition": _split_composition(splits, test_evaluation),
        "training_and_validation_configuration": trained.metadata,
        "baseline_methodology": {
            "name": "fixed cosine similarity over M1.1 node feature vectors",
            "inputs": "same graph-derived node features and candidate endpoints as GraphSAGE; no labels or training",
            "score": "cosine similarity clipped to [0, 1]",
            "threshold": threshold,
            "limitations": [
                "does not aggregate graph neighborhoods or edge types",
                "uses the same hand-designed M1.1 feature schema and may inherit its biases",
                "candidate pairs are supplied by the synthetic dataset protocol",
            ],
        },
        "test_threshold": {
            "value": threshold,
            "selection": "fixed before test evaluation; not tuned on test labels",
        },
        **test_evaluation,
        "limitations": [
            "all labels and cases are synthetic and reflect the generator's assumptions",
            "small template-held-out test sets produce descriptive, high-variance metrics",
            "candidate generation is limited to M1.1's synthetic identity and flow pairs",
            "no result establishes identity, criminal involvement, or guilt",
        ],
    }
    destination = Path(report_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def generate_and_evaluate_default_synthetic_dataset(
    artifact_directory: str | Path,
    report_path: str | Path,
    *,
    cases_per_template: int = 2,
    seed: int = 2026,
    training_configuration: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Convenience entry point using the existing configurable synthetic generator."""
    cases = generate_synthetic_flow_cases(cases_per_template=cases_per_template, seed=seed)
    return run_synthetic_evaluation(
        cases,
        artifact_directory,
        report_path,
        seed=seed,
        training_configuration=training_configuration,
    )
