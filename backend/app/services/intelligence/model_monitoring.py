"""Aggregate, process-local monitoring for local intelligence models."""

from __future__ import annotations

import hashlib
import json
import math
import threading
from collections import defaultdict, deque
from pathlib import Path
from time import perf_counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.intelligence import IntelLeadReviewHistory
from app.services.intelligence.flow_features import FEATURE_SCHEMA_VERSION as FLOW_SCHEMA
from app.services.intelligence.flow_inference import FlowInferenceEngine
from app.services.intelligence.flow_model import MODEL_VERSION as FLOW_VERSION
from app.services.intelligence.lead_ranking_inference import LeadRankingInferenceEngine
from app.services.intelligence.lead_ranking_model import (
    FEATURE_SCHEMA_VERSION as RANKER_SCHEMA,
    METADATA_FILENAME as RANKER_METADATA,
    MODEL_FILENAME as RANKER_MODEL,
    MODEL_VERSION as RANKER_VERSION,
)

_LOCK = threading.Lock()
_STATS: dict[str, dict] = defaultdict(lambda: {
    "successes": 0, "failures": 0, "unavailable_events": 0,
    "latencies_ms": deque(maxlen=500), "candidate_counts": deque(maxlen=500),
    "agreement": 0, "disagreement": 0, "single_model": 0,
    "drift": None,
})


def record_inference(model: str, *, success: bool, latency_ms: float, candidate_count: int = 0,
                     unavailable: bool = False, feature_distribution: dict | None = None,
                     drift_threshold: float = 0.2) -> None:
    with _LOCK:
        stats = _STATS[model]
        stats["successes" if success else "failures"] += 1
        stats["unavailable_events"] += int(unavailable)
        stats["latencies_ms"].append(max(0.0, float(latency_ms)))
        if success:
            stats["candidate_counts"].append(max(0, int(candidate_count)))
        if feature_distribution:
            stats["drift"] = calculate_drift(feature_distribution, drift_threshold)


def record_fusion(agreement: int, disagreement: int, single_model: int) -> None:
    with _LOCK:
        stats = _STATS["unified"]
        stats["agreement"] += agreement
        stats["disagreement"] += disagreement
        stats["single_model"] += single_model


def calculate_drift(current: dict, threshold: float = 0.2) -> dict:
    """Calculate PSI against artifact-embedded training feature proportions."""
    if not math.isfinite(threshold) or threshold <= 0:
        raise ValueError("drift threshold must be positive and finite")
    feature_scores = []
    for feature in current.get("features", []):
        baseline = feature.get("baseline_proportions")
        observed = feature.get("proportions")
        if not baseline or not observed or len(baseline) != len(observed):
            continue
        score = sum((float(actual) - float(expected)) * math.log(
            max(float(actual), 1e-6) / max(float(expected), 1e-6)
        ) for expected, actual in zip(baseline, observed))
        feature_scores.append({"feature": feature.get("name", "unknown"), "psi": round(score, 6)})
    if not feature_scores:
        return {"status": "baseline_unavailable", "threshold": threshold, "max_psi": None, "drifted_features": []}
    drifted = [item for item in feature_scores if item["psi"] >= threshold]
    return {
        "status": "drift_detected" if drifted else "within_threshold",
        "method": "population_stability_index",
        "threshold": threshold,
        "max_psi": max(item["psi"] for item in feature_scores),
        "drifted_features": drifted,
        "interpretation": "Feature-distribution change only; this is not verified outcome performance degradation.",
    }


def _artifact_status(name: str, directory: str | None, expected_version: str, expected_schema: str) -> dict:
    base = {"name": name, "model_version": None, "artifact_sha256": None, "integrity_status": "unavailable",
            "feature_schema_version": None, "training_metadata": None, "status": "missing"}
    if not directory:
        return {**base, "detail": "Artifact directory is not configured."}
    path = Path(directory)
    if not path.is_dir():
        return {**base, "detail": "Artifact directory is unavailable."}
    metadata = None
    try:
        if name == "flowsage":
            metadata_path = path / "flow_sage_metadata.json"
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            weights = path / metadata.get("weights_file", "flow_sage_state.pt")
            if not weights.is_file():
                raise FileNotFoundError
            engine = FlowInferenceEngine.from_artifact(path)
            digest = _sha256_file(weights)
        else:
            metadata_path = path / RANKER_METADATA
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            weights = path / RANKER_MODEL
            if not weights.is_file():
                raise FileNotFoundError
            engine = LeadRankingInferenceEngine.from_artifact(path)
            digest = engine.model.artifact_sha256
        version = metadata.get("model_version")
        schema = metadata.get("feature_schema_version")
        status = "available" if version == expected_version and schema == expected_schema else "incompatible"
        safe_metadata = {key: metadata.get(key) for key in ("seed", "training_configuration", "best_iteration") if key in metadata}
        integrity_status = "verified" if metadata.get("artifact_sha256") == digest else "load_validated_unpinned"
        return {**base, "model_version": version, "artifact_sha256": digest, "integrity_status": integrity_status,
                "feature_schema_version": schema, "training_metadata": safe_metadata,
                "status": status, "detail": None if status == "available" else "Model or feature schema version is incompatible."}
    except FileNotFoundError:
        return {**base, "status": "missing", "detail": "Required artifact files are missing."}
    except (json.JSONDecodeError, OSError):
        return {**base, "status": "corrupt", "detail": "Artifact metadata or files could not be read."}
    except Exception:
        if isinstance(metadata, dict) and (metadata.get("model_version") != expected_version or metadata.get("feature_schema_version") != expected_schema):
            return {**base, "model_version": metadata.get("model_version"),
                    "feature_schema_version": metadata.get("feature_schema_version"),
                    "status": "incompatible", "detail": "Model or feature schema version is incompatible."}
        return {**base, "status": "corrupt", "detail": "Artifact failed integrity validation."}


def registry_status() -> list[dict]:
    return [
        _artifact_status("flowsage", settings.FLOW_SAGE_ARTIFACT_DIR, FLOW_VERSION, FLOW_SCHEMA),
        _artifact_status("lead_ranker", settings.LEAD_RANKER_ARTIFACT_DIR, RANKER_VERSION, RANKER_SCHEMA),
        {"name": "unified", "model_version": "configured-fusion-v1", "artifact_sha256": None,
         "integrity_status": "not_applicable",
         "feature_schema_version": None, "training_metadata": {"weights": {
             "flow_sage": settings.INTELLIGENCE_FUSION_FLOW_SAGE_WEIGHT,
             "lead_ranking": settings.INTELLIGENCE_FUSION_LEAD_RANKER_WEIGHT}}, "status": "available",
         "detail": "Fusion logic coordinates registered model outputs; it has no separate artifact."},
    ]


def aggregate_dispositions(db: Session) -> dict:
    rows = db.execute(select(IntelLeadReviewHistory.disposition, func.count()).group_by(
        IntelLeadReviewHistory.disposition
    )).all()
    counts = {key: 0 for key in ("useful", "investigating", "not_actionable", "deferred")}
    counts.update({str(disposition): int(count) for disposition, count in rows})
    total = sum(counts.values())
    return {"count": total, "counts": counts,
            "proportions": {key: (value / total if total else 0.0) for key, value in counts.items()},
            "interpretation": "Investigator assessments of lead usefulness; not ground-truth labels or guilt indicators."}


def monitoring_snapshot(db: Session) -> dict:
    with _LOCK:
        metrics = {}
        for name in ("flowsage", "lead_ranker", "unified"):
            source = _STATS[name]
            latency = sorted(source["latencies_ms"])
            candidates = list(source["candidate_counts"])
            metrics[name] = {
                "successes": source["successes"], "failures": source["failures"],
                "unavailable_events": source["unavailable_events"],
                "latency_p50_ms": latency[len(latency) // 2] if latency else None,
                "latency_p95_ms": latency[min(len(latency) - 1, int(len(latency) * 0.95))] if latency else None,
                "mean_candidate_count": sum(candidates) / len(candidates) if candidates else None,
                "agreement": source["agreement"], "disagreement": source["disagreement"],
                "single_model": source["single_model"], "drift": source["drift"],
            }
    return {"registry": registry_status(), "inference": metrics,
            "dispositions": aggregate_dispositions(db),
            "metrics_scope": "Process-local aggregate counters; reset when this API worker restarts."}


def timed_start() -> float:
    return perf_counter()


def elapsed_ms(started: float) -> float:
    return (perf_counter() - started) * 1000.0


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as artifact:
        for block in iter(lambda: artifact.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
