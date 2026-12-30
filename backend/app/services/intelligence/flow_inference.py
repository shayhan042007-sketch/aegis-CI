"""Local-only GraphSAGE inference over a single M1.1 case graph."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import torch

from app.services.intelligence.flow_features import (
    EDGE_FEATURE_DIM,
    EDGE_TYPES,
    FEATURE_DIM,
    FEATURE_SCHEMA_VERSION,
    NUMERIC_FIELDS,
    feature_schema,
)
from app.services.intelligence.flow_graph import FlowEdge, FlowGraph, FlowNode
from app.services.intelligence.flow_model import MODEL_VERSION, FlowSAGEModel, graph_to_tensor
from app.services.intelligence.flow_training import load_model_artifact

LEAD_EXPLANATION = (
    "Model-generated investigative lead for investigator review; this is not a verified relationship. "
    "Review the linked source evidence before drawing conclusions."
)


class ArtifactCompatibilityError(ValueError):
    """Raised when a local artifact cannot safely score the current feature schema."""


class InferenceInputError(ValueError):
    """Raised when a graph cannot be represented safely by the current model."""


@dataclass(frozen=True)
class NodeReference:
    node_id: str
    entity_type: str | None


@dataclass(frozen=True)
class EvidenceProvenance:
    source_event_ids: tuple[str, ...]
    source_evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class CandidateLead:
    source: NodeReference
    target: NodeReference
    relationship_score: float
    evidence_provenance: EvidenceProvenance
    explanation: str = LEAD_EXPLANATION


@dataclass(frozen=True)
class InferenceResult:
    case_id: str
    model_version: str
    feature_schema_version: str
    graph_snapshot_ref: str
    candidate_count: int
    candidates_scored: int
    invalid_candidate_count: int
    candidate_set_truncated: bool
    top_k: int
    leads: tuple[CandidateLead, ...]
    explanation: str = LEAD_EXPLANATION


def _validate_artifact(model: FlowSAGEModel, metadata: dict) -> None:
    if not isinstance(metadata, dict):
        raise ArtifactCompatibilityError("FlowSAGE metadata must be a JSON object")
    expected_input_dim = FEATURE_DIM + len(NUMERIC_FIELDS)
    expected_relation_count = len(EDGE_TYPES) * 2
    if metadata.get("model_version") != MODEL_VERSION:
        raise ArtifactCompatibilityError("unsupported FlowSAGE model version")
    if metadata.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
        raise ArtifactCompatibilityError("FlowSAGE feature schema version mismatch")
    expected = {
        "input_dimension": expected_input_dim,
        "edge_feature_dimension": EDGE_FEATURE_DIM,
        "typed_directional_relation_count": expected_relation_count,
    }
    for key, value in expected.items():
        if metadata.get(key) != value:
            raise ArtifactCompatibilityError(f"artifact {key} does not match the active feature schema")
    embedding_dim = metadata.get("embedding_dimension")
    if not isinstance(embedding_dim, int) or embedding_dim < 1:
        raise ArtifactCompatibilityError("artifact embedding dimension is invalid")
    if model.encoder.embedding_dim != embedding_dim or model.pair_scorer.embedding_dim != embedding_dim:
        raise ArtifactCompatibilityError("artifact embedding dimension does not match model weights")
    if model.encoder.input_dim != expected_input_dim or model.encoder.edge_dim != EDGE_FEATURE_DIM:
        raise ArtifactCompatibilityError("model input dimensions do not match the active feature schema")
    if model.encoder.relation_count != expected_relation_count:
        raise ArtifactCompatibilityError("model relation dimensions do not match the active edge schema")
    if feature_schema().get("version") != metadata.get("feature_schema_version"):
        raise ArtifactCompatibilityError("feature schema validation failed")


def _snapshot_reference(graph: FlowGraph) -> str:
    def json_safe(value):
        if hasattr(value, "isoformat"):
            return value.isoformat()
        return value

    snapshot = {
        "case_id": graph.case_id,
        "nodes": [
            {key: json_safe(value) for key, value in asdict(graph.nodes[node_id]).items()}
            for node_id in sorted(graph.nodes)
        ],
        "edges": [asdict(edge) for edge in sorted(
            graph.edges,
            key=lambda item: (item.source, item.target, item.edge_type, item.source_event_ids),
        )],
    }
    encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"sha256:{hashlib.sha256(encoded).hexdigest()}"


def _canonical_pair(left: str, right: str) -> tuple[str, str]:
    return tuple(sorted((left, right)))


def _generated_candidate_pairs(graph: FlowGraph) -> list[tuple[str, str]]:
    entities = {
        node_id: node
        for node_id, node in graph.nodes.items()
        if node.node_kind == "ENTITY" and node.node_id == node_id
    }
    existing_relationships = {
        _canonical_pair(edge.source, edge.target)
        for edge in graph.edges
        if edge.source in entities and edge.target in entities
    }
    priorities: dict[tuple[str, str], int] = {}

    # Co-observed entity pairs get priority because the graph contains a traceable
    # event path. Same-type candidates remain eligible even without that path.
    event_members: dict[str, set[str]] = {}
    for edge in graph.edges:
        source_node = graph.nodes.get(edge.source)
        target_node = graph.nodes.get(edge.target)
        if source_node is None or target_node is None:
            continue
        if source_node.node_kind == "ENTITY" and target_node.node_kind == "EVENT":
            event_members.setdefault(edge.target, set()).add(edge.source)
        elif target_node.node_kind == "ENTITY" and source_node.node_kind == "EVENT":
            event_members.setdefault(edge.source, set()).add(edge.target)
    for members in event_members.values():
        for left, right in itertools.combinations(sorted(members), 2):
            pair = _canonical_pair(left, right)
            if pair not in existing_relationships:
                priorities[pair] = 0

    by_type: dict[str | None, list[str]] = {}
    for node_id, node in entities.items():
        by_type.setdefault(node.entity_type, []).append(node_id)
    for members in by_type.values():
        for left, right in itertools.combinations(sorted(members), 2):
            pair = _canonical_pair(left, right)
            if pair not in existing_relationships:
                priorities.setdefault(pair, 1)
    return [pair for pair, _ in sorted(priorities.items(), key=lambda item: (item[1], item[0]))]


def _validate_candidate_pairs(
    graph: FlowGraph, candidate_pairs: Iterable[tuple[str, str]]
) -> tuple[list[tuple[str, str]], int]:
    valid_nodes = {
        node_id
        for node_id, node in graph.nodes.items()
        if node.node_kind == "ENTITY" and node.node_id == node_id
    }
    valid: set[tuple[str, str]] = set()
    invalid = 0
    for pair in candidate_pairs:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            invalid += 1
            continue
        left, right = pair
        if not isinstance(left, str) or not isinstance(right, str):
            invalid += 1
            continue
        if left == right or left not in valid_nodes or right not in valid_nodes:
            invalid += 1
            continue
        valid.add(_canonical_pair(left, right))
    return sorted(valid), invalid


def _evidence_for_pair(graph: FlowGraph, left: str, right: str) -> EvidenceProvenance:
    event_ids: set[str] = set()
    evidence_ids: set[str] = set()
    endpoint_ids = {left, right}
    for node_id in endpoint_ids:
        node = graph.nodes[node_id]
        event_ids.update(node.source_event_ids)
        evidence_ids.update(node.source_evidence_ids)
    for edge in graph.edges:
        connects_pair = edge.source in endpoint_ids and edge.target in endpoint_ids
        attaches_to_event = (
            (edge.source in endpoint_ids and graph.nodes.get(edge.target, FlowNode("", "")).node_kind == "EVENT")
            or (edge.target in endpoint_ids and graph.nodes.get(edge.source, FlowNode("", "")).node_kind == "EVENT")
        )
        if not connects_pair and not attaches_to_event:
            continue
        event_ids.update(edge.source_event_ids)
        evidence_ids.update(edge.source_evidence_ids)
        if attaches_to_event:
            other_id = edge.target if edge.source in endpoint_ids else edge.source
            event_node = graph.nodes.get(other_id)
            if event_node is not None:
                event_ids.update(event_node.source_event_ids)
                evidence_ids.update(event_node.source_evidence_ids)
    return EvidenceProvenance(tuple(sorted(event_ids)), tuple(sorted(evidence_ids)))


class FlowInferenceEngine:
    """CPU-only artifact-backed inference with bounded, provenance-rich leads."""

    def __init__(
        self,
        model: FlowSAGEModel,
        metadata: dict,
        *,
        top_k: int = 20,
        max_candidate_pairs: int = 20_000,
    ):
        if top_k < 1 or max_candidate_pairs < 1:
            raise ValueError("top_k and max_candidate_pairs must be positive")
        _validate_artifact(model, metadata)
        self.model = model.cpu().eval()
        self.metadata = metadata
        self.top_k = top_k
        self.max_candidate_pairs = max_candidate_pairs

    @classmethod
    def from_artifact(
        cls,
        artifact_directory: str | Path,
        *,
        top_k: int = 20,
        max_candidate_pairs: int = 20_000,
    ) -> "FlowInferenceEngine":
        try:
            model, metadata = load_model_artifact(artifact_directory)
            return cls(model, metadata, top_k=top_k, max_candidate_pairs=max_candidate_pairs)
        except ArtifactCompatibilityError:
            raise
        except Exception as exc:
            raise ArtifactCompatibilityError(f"could not load compatible FlowSAGE artifact: {exc}") from exc

    def infer(
        self,
        graph: FlowGraph,
        *,
        candidate_pairs: Iterable[tuple[str, str]] | None = None,
        top_k: int | None = None,
    ) -> InferenceResult:
        requested_top_k = self.top_k if top_k is None else top_k
        if requested_top_k < 1:
            raise ValueError("top_k must be positive")
        if not isinstance(graph.case_id, str) or not graph.case_id:
            raise InferenceInputError("graph must have a non-empty case id")
        if candidate_pairs is None:
            all_candidates = _generated_candidate_pairs(graph)
            invalid_count = 0
        else:
            all_candidates, invalid_count = _validate_candidate_pairs(graph, candidate_pairs)
        candidates = all_candidates[: self.max_candidate_pairs]
        truncated = len(all_candidates) > len(candidates)
        snapshot_ref = _snapshot_reference(graph)
        if not graph.nodes or not candidates:
            return InferenceResult(
                case_id=graph.case_id,
                model_version=MODEL_VERSION,
                feature_schema_version=FEATURE_SCHEMA_VERSION,
                graph_snapshot_ref=snapshot_ref,
                candidate_count=len(all_candidates),
                candidates_scored=0,
                invalid_candidate_count=invalid_count,
                candidate_set_truncated=truncated,
                top_k=requested_top_k,
                leads=(),
            )

        try:
            graph_tensor = graph_to_tensor(graph, device="cpu")
            if not torch.isfinite(graph_tensor.node_features).all() or not torch.isfinite(graph_tensor.edge_features).all():
                raise InferenceInputError("graph contains non-finite model features")
        except InferenceInputError:
            raise
        except (ValueError, TypeError, OverflowError, RuntimeError) as exc:
            raise InferenceInputError(f"graph features are incompatible with this model: {exc}") from exc
        node_index = {node_id: index for index, node_id in enumerate(graph_tensor.node_ids)}
        pair_tensor = torch.tensor(
            [(node_index[left], node_index[right]) for left, right in candidates],
            dtype=torch.long,
            device="cpu",
        )
        try:
            with torch.inference_mode():
                probabilities = self.model.score_pairs(graph_tensor, pair_tensor).cpu().tolist()
        except (ValueError, RuntimeError, IndexError) as exc:
            raise InferenceInputError(f"model could not score graph candidates: {exc}") from exc

        leads = []
        for (left, right), probability in zip(candidates, probabilities, strict=True):
            if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
                continue
            leads.append(
                CandidateLead(
                    source=NodeReference(left, graph.nodes[left].entity_type),
                    target=NodeReference(right, graph.nodes[right].entity_type),
                    relationship_score=float(probability),
                    evidence_provenance=_evidence_for_pair(graph, left, right),
                )
            )
        leads.sort(key=lambda item: (-item.relationship_score, item.source.node_id, item.target.node_id))
        return InferenceResult(
            case_id=graph.case_id,
            model_version=MODEL_VERSION,
            feature_schema_version=FEATURE_SCHEMA_VERSION,
            graph_snapshot_ref=snapshot_ref,
            candidate_count=len(all_candidates),
            candidates_scored=len(candidates),
            invalid_candidate_count=invalid_count,
            candidate_set_truncated=truncated,
            top_k=requested_top_k,
            leads=tuple(leads[:requested_top_k]),
        )
