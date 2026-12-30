"""Held-out evaluation and model-faithful SHAP explanations for M2 ranking."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Iterable

import lightgbm as lgb
import numpy as np
import shap

from app.services.intelligence.lead_ranking_dataset import LeadRankingCandidate, LeadRankingDataset
from app.services.intelligence.lead_ranking_features import (
    FEATURE_SCHEMA_VERSION,
    NUMERIC_FIELDS,
    CandidateFeatureVector,
    feature_schema,
)
from app.services.intelligence.lead_ranking_model import LeadRankerModel, train_lead_ranker

EVALUATION_VERSION = "aegis-lead-ranking-eval-v1"
DEFAULT_K_VALUES = (1, 3, 5)
DEFAULT_SHAP_MAX_SAMPLES = 10_000


@dataclass(frozen=True)
class _ScoredCandidate:
    candidate: LeadRankingCandidate
    model_score: float
    baseline_score: float


def _feature_names() -> tuple[str, ...]:
    schema = feature_schema()
    names = (
        [f"entity_type_{name.lower()}" for name in schema["candidate_entity_type_categories"]]
        + [f"context_type_{name.lower()}" for name in schema["candidate_context_categories"]]
        + list(NUMERIC_FIELDS)
        + [f"missing_{name}" for name in NUMERIC_FIELDS]
    )
    return tuple(names)


def _assert_feature_name_alignment(model: LeadRankerModel) -> tuple[str, ...]:
    names = _feature_names()
    actual_names = tuple(model.booster.feature_name())
    if actual_names != names:
        raise ValueError("LightGBM feature names do not align with the active M2 schema")
    return names


def _human_feature_name(name: str) -> str:
    if name.startswith("entity_type_"):
        value = name.removeprefix("entity_type_").replace("_", " ").title()
        return f"Candidate entity type: {value}"
    if name.startswith("context_type_"):
        value = name.removeprefix("context_type_").replace("_", " ").title()
        return f"Observed graph context: {value}"
    if name.startswith("missing_"):
        value = name.removeprefix("missing_").replace("_", " ").title()
        return f"Missingness: {value}"
    return name.replace("_", " ").title()


def _model_for_explanations(model: LeadRankerModel) -> lgb.Booster:
    """Return a read-only booster trimmed to the model's selected iteration."""
    selected_iteration = int(model.metadata["best_iteration"])
    model_text = model.booster.model_to_string(num_iteration=selected_iteration)
    return lgb.Booster(model_str=model_text)


def _explainer(model: LeadRankerModel, feature_names: tuple[str, ...]) -> shap.TreeExplainer:
    if len(feature_names) != model.booster.num_feature():
        raise ValueError("SHAP feature names do not match LightGBM input dimension")
    selected_model = _model_for_explanations(model)
    return shap.TreeExplainer(
        selected_model,
        feature_perturbation="tree_path_dependent",
        model_output="raw",
        feature_names=list(feature_names),
    )


def explain_candidate(
    model: LeadRankerModel,
    features: CandidateFeatureVector,
    *,
    top_n: int = 10,
) -> dict:
    """Explain one probability using actual Tree SHAP contributions.

    SHAP values are reported in raw LightGBM margin (log-odds) units. No
    candidate IDs, provenance IDs, labels, or natural-language causal claims
    are accepted or emitted by this function.
    """
    if top_n < 1:
        raise ValueError("top_n must be positive")
    feature_names = _assert_feature_name_alignment(model)
    row = np.asarray(features.model_input, dtype=np.float64).reshape(1, -1)
    if row.shape[1] != len(feature_names):
        raise ValueError("candidate feature dimension does not match SHAP feature names")
    explainer = _explainer(model, feature_names)
    explanation = explainer(row, check_additivity=True)
    shap_values = np.asarray(explanation.values, dtype=np.float64).reshape(-1)
    if shap_values.size != len(feature_names):
        raise ValueError("SHAP contribution count does not match feature names")
    raw_score = float(
        _model_for_explanations(model).predict(row, raw_score=True, num_threads=1)[0]
    )
    base_values = np.asarray(explanation.base_values, dtype=np.float64).reshape(-1)
    base_value = float(base_values[0])
    if not math.isclose(base_value + float(shap_values.sum()), raw_score, rel_tol=1e-6, abs_tol=1e-6):
        raise RuntimeError("SHAP contributions do not add up to the LightGBM raw model output")

    contributions = [
        {
            "feature_index": feature_index,
            "feature_name": name,
            "display_name": _human_feature_name(name),
            "feature_value": float(value),
            "shap_contribution": float(contribution),
        }
        for feature_index, (name, value, contribution) in enumerate(
            zip(feature_names, row[0], shap_values, strict=True)
        )
        if abs(float(contribution)) > 1e-12
    ]
    contributions.sort(key=lambda item: (-abs(item["shap_contribution"]), item["feature_name"]))
    positive = [item for item in contributions if item["shap_contribution"] > 0.0]
    negative = [item for item in contributions if item["shap_contribution"] < 0.0]
    return {
        "model_version": model.metadata["model_version"],
        "feature_schema_version": model.metadata["feature_schema_version"],
        "model_score": model.predict_features((features,))[0],
        "contribution_space": "raw LightGBM margin (log-odds)",
        "expected_value": base_value,
        "raw_model_output": raw_score,
        "additivity_verified": True,
        "contributions_truncated": len(positive) > top_n or len(negative) > top_n,
        "positive_contributions": positive[:top_n],
        "negative_contributions": negative[:top_n],
    }


def global_shap_feature_importance(
    model: LeadRankerModel,
    features: Iterable[CandidateFeatureVector],
    *,
    max_samples: int = DEFAULT_SHAP_MAX_SAMPLES,
) -> dict:
    """Summarize mean absolute Tree SHAP contribution without row identifiers."""
    if max_samples < 1:
        raise ValueError("max_samples must be positive")
    feature_names = _assert_feature_name_alignment(model)
    rows = list(features)
    truncated = len(rows) > max_samples
    rows = rows[:max_samples]
    if not rows:
        return {
            "model_version": model.metadata["model_version"],
            "feature_schema_version": model.metadata["feature_schema_version"],
            "sample_count": 0,
            "truncated": False,
            "importance": [],
        }
    matrix = np.asarray([row.model_input for row in rows], dtype=np.float64)
    if matrix.shape[1] != len(feature_names):
        raise ValueError("SHAP feature matrix does not match LightGBM feature names")
    values = np.asarray(_explainer(model, feature_names)(matrix, check_additivity=True).values, dtype=np.float64)
    if values.shape != matrix.shape:
        raise ValueError("SHAP result dimensions do not match the input matrix")
    importance = [
        {
            "feature_index": index,
            "feature_name": name,
            "display_name": _human_feature_name(name),
            "mean_absolute_shap_contribution": float(np.mean(np.abs(values[:, index]))),
        }
        for index, name in enumerate(feature_names)
    ]
    importance.sort(
        key=lambda item: (-item["mean_absolute_shap_contribution"], item["feature_name"])
    )
    return {
        "model_version": model.metadata["model_version"],
        "feature_schema_version": model.metadata["feature_schema_version"],
        "sample_count": len(rows),
        "truncated": truncated,
        "importance": importance,
    }


def ranking_metrics(labels: list[int], scores: list[float], *, k: int) -> dict:
    """Compute one query's top-K and pairwise ranking metrics honestly."""
    if len(labels) != len(scores):
        raise ValueError("labels and scores must have equal lengths")
    if k < 1:
        raise ValueError("k must be positive")
    if any(label not in (0, 1) for label in labels):
        raise ValueError("relevance labels must be binary")
    if any(not math.isfinite(score) or not 0.0 <= score <= 1.0 for score in scores):
        raise ValueError("scores must be finite probabilities in [0, 1]")
    count = len(labels)
    positives = sum(labels)
    if count == 0:
        return {
            "candidate_count": 0,
            "relevant_count": 0,
            "k": k,
            "effective_k": 0,
            "precision_at_k": None,
            "recall_at_k": None,
            "ndcg_at_k": None,
            "mean_reciprocal_rank": None,
            "roc_auc": None,
            "pr_auc": None,
            "status": "undefined: empty candidate group",
        }

    effective_k = min(k, count)
    ranked_indices = sorted(range(count), key=lambda index: (-scores[index], index))
    top_indices = ranked_indices[:effective_k]
    relevant_at_k = sum(labels[index] for index in top_indices)
    precision = relevant_at_k / effective_k
    recall = relevant_at_k / positives if positives else None
    dcg = sum(
        (2**labels[index] - 1) / math.log2(rank + 2)
        for rank, index in enumerate(top_indices)
    )
    ideal_count = min(positives, effective_k)
    ideal_dcg = sum(1.0 / math.log2(rank + 2) for rank in range(ideal_count))
    ndcg = dcg / ideal_dcg if ideal_dcg else None
    first_relevant_rank = next(
        (rank for rank, index in enumerate(ranked_indices, start=1) if labels[index] == 1),
        None,
    )
    reciprocal_rank = 1.0 / first_relevant_rank if first_relevant_rank else 0.0
    roc_auc, pr_auc = _auc_metrics(labels, scores)
    if positives == 0:
        status = "no relevant candidates: recall and NDCG undefined; reciprocal rank is zero"
    elif positives == count:
        status = "single-class all-relevant group: ROC-AUC and PR-AUC undefined"
    else:
        status = "defined for this candidate group"
    return {
        "candidate_count": count,
        "relevant_count": positives,
        "k": k,
        "effective_k": effective_k,
        "precision_at_k": precision,
        "recall_at_k": recall,
        "ndcg_at_k": ndcg,
        "mean_reciprocal_rank": reciprocal_rank,
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "status": status,
    }


def _auc_metrics(labels: list[int], scores: list[float]) -> tuple[float | None, float | None]:
    positives = sum(labels)
    negatives = len(labels) - positives
    if not positives or not negatives:
        return None, None
    positive_scores = [score for label, score in zip(labels, scores, strict=True) if label == 1]
    negative_scores = [score for label, score in zip(labels, scores, strict=True) if label == 0]
    roc_auc = sum(
        1.0 if positive > negative else 0.5 if positive == negative else 0.0
        for positive in positive_scores
        for negative in negative_scores
    ) / (positives * negatives)

    ranked = sorted(zip(labels, scores, strict=True), key=lambda pair: pair[1], reverse=True)
    seen_positive = 0
    seen_total = 0
    previous_recall = 0.0
    average_precision = 0.0
    index = 0
    while index < len(ranked):
        tied_score = ranked[index][1]
        tied_labels = []
        while index < len(ranked) and ranked[index][1] == tied_score:
            tied_labels.append(ranked[index][0])
            index += 1
        seen_positive += sum(tied_labels)
        seen_total += len(tied_labels)
        recall = seen_positive / positives
        precision = seen_positive / seen_total
        average_precision += (recall - previous_recall) * precision
        previous_recall = recall
    return roc_auc, average_precision


def _macro_mean(values: list[float | None]) -> float | None:
    defined = [value for value in values if value is not None]
    return mean(defined) if defined else None


def _evaluate_group(rows: list[_ScoredCandidate], *, score_key: str, k: int) -> dict:
    labels = [row.candidate.relevance_label for row in rows]
    scores = [getattr(row, score_key) for row in rows]
    pair_auc, pair_pr_auc = _auc_metrics(labels, scores)
    by_case: dict[str, list[_ScoredCandidate]] = defaultdict(list)
    for row in rows:
        by_case[row.candidate.case_id].append(row)
    query_metrics = []
    for case_rows in by_case.values():
        query_metrics.append(
            ranking_metrics(
                [row.candidate.relevance_label for row in case_rows],
                [getattr(row, score_key) for row in case_rows],
                k=k,
            )
        )
    return {
        "candidate_count": len(rows),
        "query_count": len(by_case),
        "class_distribution": {
            "non_relevant": labels.count(0),
            "relevant": labels.count(1),
        },
        "precision_at_k": _macro_mean([item["precision_at_k"] for item in query_metrics]),
        "recall_at_k": _macro_mean([item["recall_at_k"] for item in query_metrics]),
        "ndcg_at_k": _macro_mean([item["ndcg_at_k"] for item in query_metrics]),
        "mean_reciprocal_rank": _macro_mean(
            [item["mean_reciprocal_rank"] for item in query_metrics]
        ),
        "roc_auc": pair_auc,
        "pr_auc": pair_pr_auc,
        "undefined_query_count": sum(item["status"].startswith("no relevant") for item in query_metrics),
        "status": "defined" if rows else "undefined: empty candidate group",
    }


def deterministic_baseline_score(features: CandidateFeatureVector) -> float:
    """Label-blind weighted graph-context rule over the same M2 feature row."""
    numeric_offset = len(feature_schema()["candidate_entity_type_categories"]) + len(
        feature_schema()["candidate_context_categories"]
    )
    numeric = dict(zip(NUMERIC_FIELDS, features.values[numeric_offset:], strict=True))
    return min(
        1.0,
        max(
            0.0,
            0.50 * numeric["deterministic_shared_event_indicator"]
            + 0.30 * numeric["deterministic_direct_edge_indicator"]
            + 0.20 * numeric["deterministic_shared_context_indicator"],
        ),
    )


def _hard_negative_analysis(
    rows: list[_ScoredCandidate], *, score_key: str, k: int
) -> dict:
    negatives = [
        row
        for row in rows
        if row.candidate.relevance_label == 0 and row.candidate.is_hard_negative
    ]
    top_keys: set[tuple[str, str, str]] = set()
    by_case: dict[str, list[_ScoredCandidate]] = defaultdict(list)
    for row in rows:
        by_case[row.candidate.case_id].append(row)
    for case_id, case_rows in by_case.items():
        ranked = sorted(
            case_rows,
            key=lambda row: (-getattr(row, score_key), row.candidate.left_node_id, row.candidate.right_node_id),
        )
        top_keys.update(
            (case_id, row.candidate.left_node_id, row.candidate.right_node_id)
            for row in ranked[:k]
        )
    top_k_hits = sum(
        (
            row.candidate.case_id,
            row.candidate.left_node_id,
            row.candidate.right_node_id,
        )
        in top_keys
        for row in negatives
    )
    scores = [getattr(row, score_key) for row in negatives]
    return {
        "count": len(negatives),
        "ranked_in_top_k": top_k_hits,
        "top_k_rate": top_k_hits / len(negatives) if negatives else None,
        "mean_score": mean(scores) if scores else None,
        "maximum_score": max(scores) if scores else None,
        "k": k,
        "status": "defined" if negatives else "undefined: no hard negatives in test split",
    }


def _split_counts(dataset: LeadRankingDataset) -> dict:
    output = {}
    for split_name in ("train", "validation", "test"):
        rows = dataset.splits[split_name]
        output[split_name] = {
            "case_count": len({row.case_id for row in rows}),
            "template_count": len({row.template_name for row in rows}),
            "templates": sorted({row.template_name for row in rows}),
            "candidate_count": len(rows),
            "class_distribution": {
                "non_relevant": sum(row.relevance_label == 0 for row in rows),
                "relevant": sum(row.relevance_label == 1 for row in rows),
            },
        }
    template_splits: dict[str, set[str]] = defaultdict(set)
    for template, split_name in dataset.template_assignments:
        template_splits[split_name].add(template)
    output["template_overlap"] = {
        "train_validation": bool(template_splits["train"] & template_splits["validation"]),
        "train_test": bool(template_splits["train"] & template_splits["test"]),
        "validation_test": bool(template_splits["validation"] & template_splits["test"]),
    }
    return output


def evaluate_test_split(
    model: LeadRankerModel,
    dataset: LeadRankingDataset,
    *,
    k_values: tuple[int, ...] = DEFAULT_K_VALUES,
    shap_max_samples: int = DEFAULT_SHAP_MAX_SAMPLES,
) -> dict:
    """Score the held-out test candidates once, then report metrics and SHAP."""
    if not k_values or any(k < 1 for k in k_values):
        raise ValueError("k_values must contain positive integers")
    if len(set(k_values)) != len(k_values):
        raise ValueError("k_values must be unique")
    if dataset.feature_schema_version != FEATURE_SCHEMA_VERSION:
        raise ValueError("evaluation dataset feature schema version mismatch")
    if model.metadata["feature_schema_version"] != FEATURE_SCHEMA_VERSION:
        raise ValueError("model feature schema version mismatch")

    # This is the sole model probability prediction pass over held-out test rows.
    test_rows = dataset.splits["test"]
    scores = model.predict_features(row.features for row in test_rows)
    scored = [
        _ScoredCandidate(row, score, deterministic_baseline_score(row.features))
        for row, score in zip(test_rows, scores, strict=True)
    ]
    model_metrics = {
        str(k): _evaluate_group(scored, score_key="model_score", k=k) for k in k_values
    }
    baseline_metrics = {
        str(k): _evaluate_group(scored, score_key="baseline_score", k=k) for k in k_values
    }
    per_template = {}
    for template in sorted({row.candidate.template_name for row in scored}):
        template_rows = [row for row in scored if row.candidate.template_name == template]
        per_template[template] = {
            "candidate_count": len(template_rows),
            "model": {
                str(k): _evaluate_group(template_rows, score_key="model_score", k=k)
                for k in k_values
            },
            "baseline": {
                str(k): _evaluate_group(template_rows, score_key="baseline_score", k=k)
                for k in k_values
            },
        }

    global_shap = global_shap_feature_importance(
        model,
        (row.candidate.features for row in scored),
        max_samples=shap_max_samples,
    )
    return {
        "evaluation_version": EVALUATION_VERSION,
        "evaluation_scope": "synthetic Operation Nila cases only; not real-world accuracy",
        "model_version": model.metadata["model_version"],
        "feature_schema_version": model.metadata["feature_schema_version"],
        "test_prediction_passes": 1,
        "test_candidate_count": len(scored),
        "k_values": list(k_values),
        "model_metrics": model_metrics,
        "baseline_metrics": baseline_metrics,
        "baseline_methodology": {
            "name": "fixed graph-context heuristic",
            "score": "0.50 shared event + 0.30 direct observed edge + 0.20 shared non-event context",
            "inputs": "same candidate endpoints and M2 graph-derived features; no relevance labels or hard-negative flags",
            "model_tuning": "none; coefficients fixed before test evaluation",
        },
        "per_template": per_template,
        "hard_negative_analysis": {
            str(k): {
                "model": _hard_negative_analysis(scored, score_key="model_score", k=k),
                "baseline": _hard_negative_analysis(scored, score_key="baseline_score", k=k),
            }
            for k in k_values
        },
        "shap": {
            "method": "TreeExplainer; tree_path_dependent; raw LightGBM margin contributions",
            "global_feature_importance": global_shap,
            "feature_names": list(_assert_feature_name_alignment(model)),
            "provenance_references_included": False,
            "candidate_identifiers_included": False,
            "hidden_labels_included": False,
        },
        "limitations": [
            "all labels, cases, and relevance definitions are synthetic",
            "test templates are few and disjoint-template metrics have high variance",
            "SHAP contributions explain model output, not evidence or causal relationships",
            "relevance scores prioritize review and do not establish identity, guilt, or criminal involvement",
        ],
    }


def run_synthetic_lead_ranking_evaluation(
    dataset: LeadRankingDataset,
    artifact_directory: str | Path,
    report_path: str | Path,
    *,
    seed: int | None = None,
    k_values: tuple[int, ...] = DEFAULT_K_VALUES,
    shap_max_samples: int = DEFAULT_SHAP_MAX_SAMPLES,
    training_configuration: dict | None = None,
) -> dict:
    """Train on train/validation, evaluate test once, and write separate JSON report."""
    artifact_path = Path(artifact_directory).resolve()
    report_destination = Path(report_path).resolve()
    if report_destination == artifact_path or artifact_path in report_destination.parents:
        raise ValueError("evaluation report must be stored outside the model artifact directory")

    trained = train_lead_ranker(
        dataset,
        artifact_path,
        seed=dataset.seed if seed is None else seed,
        **(training_configuration or {}),
    )
    # Reload the selected, saved iteration so prediction and SHAP use identical trees.
    selected_model = LeadRankerModel.from_artifact(artifact_path)
    report = evaluate_test_split(
        selected_model,
        dataset,
        k_values=k_values,
        shap_max_samples=shap_max_samples,
    )
    report["dataset_split_counts"] = _split_counts(dataset)
    report["model_configuration"] = trained.metadata
    report["shap"]["library_version"] = shap.__version__
    report["test_split_used_for_training_or_model_selection"] = False
    report["relevance_score_semantics"] = "synthetic-trained review-priority estimate; not proof or guilt"
    report_destination.parent.mkdir(parents=True, exist_ok=True)
    report_destination.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report
