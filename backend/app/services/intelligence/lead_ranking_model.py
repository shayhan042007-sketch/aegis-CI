"""Local CPU LightGBM model for ranking synthetic investigative leads.

Scores represent relevance-priority estimates for human review. They do not
verify relationships, identify people, or establish criminal involvement.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import lightgbm as lgb
import numpy as np

from app.services.intelligence.lead_ranking_dataset import CandidateProvenance, LeadRankingDataset
from app.services.intelligence.lead_ranking_features import (
    FEATURE_DIM,
    FEATURE_SCHEMA_VERSION,
    MODEL_INPUT_DIM,
    NUMERIC_FIELDS,
    CandidateFeatureVector,
    feature_schema,
)

MODEL_VERSION = "aegis-lead-ranker-lgbm-v1"
ARTIFACT_FORMAT_VERSION = "aegis-lgbm-text-v1"
MODEL_FILENAME = "lead_ranker_model.txt"
METADATA_FILENAME = "lead_ranker_metadata.json"
MAX_TOP_K = 100
DEFAULT_MAX_CANDIDATES = 20_000


class ModelCompatibilityError(ValueError):
    """Raised when a local LightGBM artifact does not match the active schema."""


@dataclass(frozen=True)
class CandidateScoringInput:
    """Label-free inference input; provenance is carried outside feature values."""

    left_node_id: str
    right_node_id: str
    features: CandidateFeatureVector
    provenance: CandidateProvenance


@dataclass(frozen=True)
class RankedLead:
    left_node_id: str
    right_node_id: str
    relevance_score: float
    provenance: CandidateProvenance


@dataclass(frozen=True)
class RankingResult:
    candidates_received: int
    candidates_scored: int
    invalid_candidate_count: int
    candidate_set_truncated: bool
    top_k: int
    leads: tuple[RankedLead, ...]


@dataclass(frozen=True)
class TrainingResult:
    model: "LeadRankerModel"
    metadata: dict
    best_iteration: int
    validation_binary_logloss: float


def _canonical_schema_hash(schema: dict | None = None) -> str:
    active_schema = feature_schema() if schema is None else schema
    encoded = json.dumps(active_schema, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _artifact_file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as artifact_file:
        for block in iter(lambda: artifact_file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _feature_names() -> list[str]:
    schema = feature_schema()
    return (
        [f"entity_type_{name.lower()}" for name in schema["candidate_entity_type_categories"]]
        + [f"context_type_{name.lower()}" for name in schema["candidate_context_categories"]]
        + list(NUMERIC_FIELDS)
        + [f"missing_{name}" for name in NUMERIC_FIELDS]
    )


def _validate_feature_vector(features: CandidateFeatureVector) -> tuple[float, ...]:
    if not isinstance(features, CandidateFeatureVector):
        raise ValueError("candidate features must use the active M2 feature vector type")
    if features.schema_version != FEATURE_SCHEMA_VERSION:
        raise ValueError("candidate feature schema version mismatch")
    if len(features.values) != FEATURE_DIM or len(features.missing_mask) != len(NUMERIC_FIELDS):
        raise ValueError("candidate feature dimensions do not match the active schema")
    values = features.model_input
    if any(not math.isfinite(value) for value in values):
        raise ValueError("candidate features contain non-finite values")
    if any(value not in (0.0, 1.0) for value in features.missing_mask):
        raise ValueError("candidate missingness mask must contain only zero or one")
    return values


def _matrix(rows) -> np.ndarray:
    matrix = [_validate_feature_vector(row.features) for row in rows]
    if not matrix:
        raise ValueError("training and validation splits must contain candidates")
    return np.asarray(matrix, dtype=np.float64)


def _feature_distribution_baseline(matrix: np.ndarray) -> dict:
    """Store aggregate training feature quantiles for explainable drift checks."""
    features = []
    for index, name in enumerate(_feature_names()):
        values = matrix[:, index]
        edges = np.quantile(values, np.linspace(0.1, 0.9, 9)).tolist()
        buckets = np.searchsorted(edges, values, side="right")
        counts = np.bincount(buckets, minlength=10).astype(float)
        proportions = (counts / max(float(counts.sum()), 1.0)).tolist()
        features.append({"name": name, "edges": edges, "proportions": proportions})
    return {"method": "quantile_population_stability_index", "features": features}


def save_model_artifact(
    booster: lgb.Booster,
    artifact_directory: str | Path,
    *,
    seed: int,
    training_configuration: dict,
    best_iteration: int,
    feature_distribution_baseline: dict | None = None,
) -> dict:
    """Save the native LightGBM text model and non-sensitive JSON metadata."""
    if booster.num_feature() != MODEL_INPUT_DIM:
        raise ValueError("LightGBM model input dimension does not match the active feature schema")
    directory = Path(artifact_directory)
    directory.mkdir(parents=True, exist_ok=True)
    model_path = directory / MODEL_FILENAME
    metadata_path = directory / METADATA_FILENAME
    booster.save_model(str(model_path), num_iteration=best_iteration or -1)
    metadata = {
        "artifact_format_version": ARTIFACT_FORMAT_VERSION,
        "model_version": MODEL_VERSION,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "feature_schema_sha256": _canonical_schema_hash(),
        "feature_dimension": FEATURE_DIM,
        "missing_mask_dimension": len(NUMERIC_FIELDS),
        "input_dimension": MODEL_INPUT_DIM,
        "seed": seed,
        "best_iteration": best_iteration,
        "training_configuration": training_configuration,
        "feature_distribution_baseline": feature_distribution_baseline,
        "artifact_sha256": _artifact_file_sha256(model_path),
        "model_file": MODEL_FILENAME,
        "score_semantics": "synthetic-trained relevance priority for human review; not a verified relationship",
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metadata


def load_model_artifact(artifact_directory: str | Path) -> tuple[lgb.Booster, dict]:
    directory = Path(artifact_directory)
    try:
        metadata = json.loads((directory / METADATA_FILENAME).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelCompatibilityError(f"could not read lead-ranker metadata: {exc}") from exc
    if not isinstance(metadata, dict):
        raise ModelCompatibilityError("lead-ranker metadata must be a JSON object")
    expected = {
        "artifact_format_version": ARTIFACT_FORMAT_VERSION,
        "model_version": MODEL_VERSION,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "feature_schema_sha256": _canonical_schema_hash(),
        "feature_dimension": FEATURE_DIM,
        "missing_mask_dimension": len(NUMERIC_FIELDS),
        "input_dimension": MODEL_INPUT_DIM,
        "model_file": MODEL_FILENAME,
    }
    for key, value in expected.items():
        if metadata.get(key) != value:
            raise ModelCompatibilityError(f"lead-ranker artifact {key} does not match the active schema")
    model_path = directory / MODEL_FILENAME
    recorded_digest = metadata.get("artifact_sha256")
    if recorded_digest is not None and recorded_digest != _artifact_file_sha256(model_path):
        raise ModelCompatibilityError("lead-ranker artifact SHA-256 integrity check failed")
    try:
        booster = lgb.Booster(model_file=str(model_path))
    except (OSError, lgb.basic.LightGBMError) as exc:
        raise ModelCompatibilityError(f"could not load lead-ranker model weights: {exc}") from exc
    if booster.num_feature() != MODEL_INPUT_DIM:
        raise ModelCompatibilityError("lead-ranker model input dimension does not match metadata")
    if not isinstance(metadata.get("best_iteration"), int) or metadata["best_iteration"] < 1:
        raise ModelCompatibilityError("lead-ranker best iteration metadata is invalid")
    return booster, metadata


class LeadRankerModel:
    """CPU-only LightGBM model with schema checks and bounded stable ranking."""

    def __init__(self, booster: lgb.Booster, metadata: dict, *, artifact_sha256: str | None = None):
        if metadata.get("model_version") != MODEL_VERSION:
            raise ModelCompatibilityError("lead-ranker model version mismatch")
        if metadata.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
            raise ModelCompatibilityError("lead-ranker feature schema version mismatch")
        if metadata.get("input_dimension") != MODEL_INPUT_DIM or booster.num_feature() != MODEL_INPUT_DIM:
            raise ModelCompatibilityError("lead-ranker input dimension mismatch")
        if metadata.get("feature_schema_sha256") != _canonical_schema_hash():
            raise ModelCompatibilityError("lead-ranker feature schema fingerprint mismatch")
        self.booster = booster
        self.metadata = metadata
        self.artifact_sha256 = artifact_sha256 or hashlib.sha256(
            booster.model_to_string(num_iteration=metadata.get("best_iteration") or -1).encode("utf-8")
        ).hexdigest()

    @classmethod
    def from_artifact(cls, artifact_directory: str | Path) -> "LeadRankerModel":
        booster, metadata = load_model_artifact(artifact_directory)
        artifact_path = Path(artifact_directory) / MODEL_FILENAME
        return cls(booster, metadata, artifact_sha256=_artifact_file_sha256(artifact_path))

    def predict_features(self, features: Iterable[CandidateFeatureVector]) -> tuple[float, ...]:
        matrix = [_validate_feature_vector(row) for row in features]
        if not matrix:
            return ()
        predictions = self.booster.predict(
            np.asarray(matrix, dtype=np.float64),
            num_iteration=self.metadata["best_iteration"],
            num_threads=1,
        )
        scores = tuple(float(score) for score in predictions)
        if any(not math.isfinite(score) or not 0.0 <= score <= 1.0 for score in scores):
            raise RuntimeError("LightGBM returned a score outside the probability range")
        return scores

    def rank_candidates(
        self,
        candidates: Iterable[CandidateScoringInput],
        *,
        top_k: int = 20,
        max_candidates: int = DEFAULT_MAX_CANDIDATES,
    ) -> RankingResult:
        if not 1 <= top_k <= MAX_TOP_K:
            raise ValueError(f"top_k must be between 1 and {MAX_TOP_K}")
        if max_candidates < 1:
            raise ValueError("max_candidates must be positive")

        iterator = iter(candidates)
        valid: list[CandidateScoringInput] = []
        candidate_count = 0
        invalid_count = 0
        truncated = False
        for _ in range(max_candidates):
            try:
                candidate = next(iterator)
            except StopIteration:
                break
            candidate_count += 1
            try:
                if not isinstance(candidate.left_node_id, str) or not candidate.left_node_id:
                    raise ValueError("candidate left node reference is invalid")
                if not isinstance(candidate.right_node_id, str) or not candidate.right_node_id:
                    raise ValueError("candidate right node reference is invalid")
                if candidate.left_node_id == candidate.right_node_id:
                    raise ValueError("candidate endpoints must be distinct")
                _validate_feature_vector(candidate.features)
                if not isinstance(candidate.provenance, CandidateProvenance):
                    raise ValueError("candidate provenance is invalid")
            except (AttributeError, TypeError, ValueError):
                invalid_count += 1
                continue
            valid.append(candidate)
        else:
            try:
                next(iterator)
                truncated = True
            except StopIteration:
                pass

        scores = self.predict_features(candidate.features for candidate in valid)
        leads = [
            RankedLead(
                left_node_id=candidate.left_node_id,
                right_node_id=candidate.right_node_id,
                relevance_score=score,
                provenance=candidate.provenance,
            )
            for candidate, score in zip(valid, scores, strict=True)
        ]
        leads.sort(key=lambda lead: (-lead.relevance_score, lead.left_node_id, lead.right_node_id))
        return RankingResult(
            candidates_received=candidate_count,
            candidates_scored=len(valid),
            invalid_candidate_count=invalid_count,
            candidate_set_truncated=truncated,
            top_k=top_k,
            leads=tuple(leads[:top_k]),
        )


def train_lead_ranker(
    dataset: LeadRankingDataset,
    artifact_directory: str | Path,
    *,
    seed: int = 2026,
    max_rounds: int = 60,
    early_stopping_rounds: int = 10,
    learning_rate: float = 0.05,
    max_depth: int = 3,
    num_leaves: int = 7,
    min_data_in_leaf: int = 2,
    lambda_l2: float = 2.0,
) -> TrainingResult:
    """Fit train rows and select iteration only from validation rows.

    This function deliberately never reads ``dataset.splits["test"]``.
    """
    if dataset.feature_schema_version != FEATURE_SCHEMA_VERSION:
        raise ModelCompatibilityError("dataset feature schema version mismatch")
    if _canonical_schema_hash(dataset.feature_schema) != _canonical_schema_hash():
        raise ModelCompatibilityError("dataset feature schema does not match active schema")
    if max_rounds < 1 or early_stopping_rounds < 1:
        raise ValueError("max_rounds and early_stopping_rounds must be positive")
    if learning_rate <= 0 or max_depth < 1 or num_leaves < 2 or min_data_in_leaf < 1 or lambda_l2 < 0:
        raise ValueError("LightGBM training configuration is invalid")

    # Only these two split keys are accessed. The held-out test partition is
    # not inspected, featurized, or used for model selection.
    train_rows = dataset.splits["train"]
    validation_rows = dataset.splits["validation"]
    train_labels = [row.relevance_label for row in train_rows]
    validation_labels = [row.relevance_label for row in validation_rows]
    if not train_rows or not validation_rows:
        raise ValueError("training and validation splits must both be non-empty")
    if any(label not in (0, 1) for label in train_labels + validation_labels):
        raise ValueError("lead relevance labels must be binary")
    if len(set(train_labels)) < 2:
        raise ValueError("training split must contain both relevant and non-relevant candidates")

    train_matrix = _matrix(train_rows)
    validation_matrix = _matrix(validation_rows)
    train_data = lgb.Dataset(
        train_matrix,
        label=train_labels,
        feature_name=_feature_names(),
        free_raw_data=False,
    )
    validation_data = lgb.Dataset(
        validation_matrix,
        label=validation_labels,
        feature_name=_feature_names(),
        reference=train_data,
        free_raw_data=False,
    )
    params = {
        "objective": "binary",
        "metric": "binary_logloss",
        "device_type": "cpu",
        "num_threads": 1,
        "verbosity": -1,
        "seed": seed,
        "feature_fraction_seed": seed,
        "bagging_seed": seed,
        "data_random_seed": seed,
        "deterministic": True,
        "force_col_wise": True,
        "feature_pre_filter": False,
        "learning_rate": learning_rate,
        "max_depth": max_depth,
        "num_leaves": num_leaves,
        "min_data_in_leaf": min_data_in_leaf,
        "lambda_l2": lambda_l2,
        "feature_fraction": 1.0,
        "bagging_fraction": 1.0,
        "bagging_freq": 0,
    }
    booster = lgb.train(
        params,
        train_data,
        num_boost_round=max_rounds,
        valid_sets=[validation_data],
        valid_names=["validation"],
        callbacks=[
            lgb.early_stopping(early_stopping_rounds, first_metric_only=True, verbose=False),
            lgb.log_evaluation(period=0),
        ],
    )
    best_iteration = int(booster.best_iteration or booster.current_iteration())
    validation_score = float(booster.best_score["validation"]["binary_logloss"])
    configuration = {
        "max_rounds": max_rounds,
        "early_stopping_rounds": early_stopping_rounds,
        "learning_rate": learning_rate,
        "max_depth": max_depth,
        "num_leaves": num_leaves,
        "min_data_in_leaf": min_data_in_leaf,
        "lambda_l2": lambda_l2,
        "objective": "binary",
        "selection_metric": "validation_binary_logloss",
        "num_threads": 1,
        "device_type": "cpu",
        "split_group": "template_name",
        "test_split_used": False,
    }
    metadata = save_model_artifact(
        booster,
        artifact_directory,
        seed=seed,
        training_configuration=configuration,
        best_iteration=best_iteration,
        feature_distribution_baseline=_feature_distribution_baseline(train_matrix),
    )
    return TrainingResult(
        model=LeadRankerModel(
            booster,
            metadata,
            artifact_sha256=_artifact_file_sha256(Path(artifact_directory) / MODEL_FILENAME),
        ),
        metadata=metadata,
        best_iteration=best_iteration,
        validation_binary_logloss=validation_score,
    )
