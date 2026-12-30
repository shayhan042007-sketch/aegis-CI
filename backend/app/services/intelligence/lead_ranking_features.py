"""Explainable, identifier-free candidate features for M2 lead ranking.

Candidate features are derived only from the observable FlowGraph. Labels,
candidate sampling flags, provenance identifiers, names, and model scores are
kept outside the returned feature vector.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from itertools import product

from app.services.intelligence.flow_features import ENTITY_TYPES
from app.services.intelligence.flow_graph import FlowEdge, FlowGraph

FEATURE_SCHEMA_VERSION = "aegis-lead-ranking-v1"
CANDIDATE_CONTEXT_TYPES = (
    "DIRECT_OBSERVED_RELATIONSHIP",
    "SHARED_EVENT_CONTEXT",
    "SHARED_NON_EVENT_CONTEXT",
    "SAME_TYPE_UNLINKED",
    "OTHER",
)

# Ordered public feature contract. Missing numeric values are zero-filled and
# represented by the same-position bit in CandidateFeatureVector.missing_mask.
NUMERIC_FIELDS = (
    "endpoint_degree_min_log1p",
    "endpoint_degree_max_log1p",
    "endpoint_degree_gap_log1p",
    "direct_relationship_count_log1p",
    "shared_neighbor_count_log1p",
    "shared_event_count_log1p",
    "shared_non_event_context_count_log1p",
    "source_event_count_log1p",
    "source_evidence_count_log1p",
    "event_frequency_min_log1p",
    "event_frequency_max_log1p",
    "event_frequency_balance",
    "temporal_min_gap_hours_log1p",
    "transaction_amount_event_count_log1p",
    "transaction_amount_mean_log1p",
    "transaction_amount_max_log1p",
    "transaction_amount_similarity",
    "deterministic_direct_edge_indicator",
    "deterministic_shared_event_indicator",
    "deterministic_shared_context_indicator",
)

FEATURE_DIM = len(ENTITY_TYPES) + len(CANDIDATE_CONTEXT_TYPES) + len(NUMERIC_FIELDS)
MODEL_INPUT_DIM = FEATURE_DIM + len(NUMERIC_FIELDS)


@dataclass(frozen=True)
class CandidateFeatureVector:
    """A numeric model row; contains no labels, identifiers, or provenance IDs."""

    values: tuple[float, ...]
    missing_mask: tuple[float, ...]
    schema_version: str = FEATURE_SCHEMA_VERSION

    @property
    def model_input(self) -> tuple[float, ...]:
        return self.values + self.missing_mask


@dataclass(frozen=True)
class CandidateGraphIndex:
    """Reusable per-graph indexes for M2 candidate features and provenance."""

    neighbors: dict[str, frozenset[str]]
    event_neighbors: dict[str, frozenset[str]]
    event_timestamps: dict[str, tuple[datetime, ...] | None]
    incident_edges: dict[str, tuple[FlowEdge, ...]]
    direct_edges: dict[tuple[str, str], tuple[FlowEdge, ...]]
    existing_entity_relationships: frozenset[tuple[str, str]]


def build_candidate_graph_index(graph: FlowGraph) -> CandidateGraphIndex:
    """Index graph adjacency, events, and provenance edges in one pass."""
    neighbors: dict[str, set[str]] = {node_id: set() for node_id in graph.nodes}
    incident_edges: dict[str, list[FlowEdge]] = {node_id: [] for node_id in graph.nodes}
    direct_edges: dict[tuple[str, str], list[FlowEdge]] = {}
    existing_entity_relationships: set[tuple[str, str]] = set()

    for edge in graph.edges:
        source_exists = edge.source in graph.nodes
        target_exists = edge.target in graph.nodes
        if source_exists:
            incident_edges[edge.source].append(edge)
        if target_exists and edge.target != edge.source:
            incident_edges[edge.target].append(edge)
        if not source_exists or not target_exists:
            continue

        neighbors[edge.source].add(edge.target)
        neighbors[edge.target].add(edge.source)
        pair = _pair_key(edge.source, edge.target)
        direct_edges.setdefault(pair, []).append(edge)
        if (
            graph.nodes[edge.source].node_kind == "ENTITY"
            and graph.nodes[edge.target].node_kind == "ENTITY"
        ):
            existing_entity_relationships.add(pair)

    frozen_neighbors = {node_id: frozenset(values) for node_id, values in neighbors.items()}
    event_neighbors = {
        node_id: frozenset(
            neighbor for neighbor in node_neighbors
            if graph.nodes[neighbor].node_kind == "EVENT"
        )
        for node_id, node_neighbors in frozen_neighbors.items()
    }
    event_timestamps: dict[str, tuple[datetime, ...] | None] = {}
    for node_id, event_ids in event_neighbors.items():
        values = [graph.nodes[event_id].timestamp for event_id in event_ids
                  if isinstance(graph.nodes[event_id].timestamp, datetime)]
        try:
            event_timestamps[node_id] = tuple(sorted(values))
        except (TypeError, ValueError):
            # Keep a signal to use the reference pairwise calculation for mixed
            # aware/naive or otherwise incomparable datetimes.
            event_timestamps[node_id] = None
    return CandidateGraphIndex(
        neighbors=frozen_neighbors,
        event_neighbors=event_neighbors,
        event_timestamps=event_timestamps,
        incident_edges={node_id: tuple(edges) for node_id, edges in incident_edges.items()},
        direct_edges={pair: tuple(edges) for pair, edges in direct_edges.items()},
        existing_entity_relationships=frozenset(existing_entity_relationships),
    )


def feature_schema() -> dict:
    """Return the versioned and ordered M2 feature contract."""
    return {
        "version": FEATURE_SCHEMA_VERSION,
        "candidate_entity_type_categories": ENTITY_TYPES,
        "candidate_context_categories": CANDIDATE_CONTEXT_TYPES,
        "numeric_fields": NUMERIC_FIELDS,
        "feature_dimension": FEATURE_DIM,
        "missing_mask_dimension": len(NUMERIC_FIELDS),
        "model_input_dimension": MODEL_INPUT_DIM,
        "normalization": {
            "counts": "log1p(count) / 10",
            "amounts": "log1p(abs(amount)) / 20",
            "temporal_gap": "log1p(hours) / 10",
            "ratios_and_indicators": "bounded to [0, 1]",
        },
        "raw_identifiers_included": False,
        "names_or_personal_attributes_included": False,
        "hidden_labels_included": False,
        "candidate_sampling_flags_included": False,
        "model_scores_included": False,
        "provenance_references_included": False,
        "deterministic_indicators": (
            "observable direct edges and shared graph context only; no synthetic correlation rows are fabricated",
        ),
    }


def _log_count(value: int | float) -> float:
    return math.log1p(max(0, value)) / 10.0


def _log_amount(value: float) -> float:
    return math.log1p(abs(value)) / 20.0


def _one_hot(value: str | None, categories: tuple[str, ...]) -> list[float]:
    selected = value if value in categories else "OTHER"
    return [float(selected == category) for category in categories]


def _pair_key(left: str, right: str) -> tuple[str, str]:
    return tuple(sorted((left, right)))


def _temporal_gap_hours(left: list[datetime], right: list[datetime]) -> float | None:
    gaps: list[float] = []
    for left_time, right_time in product(left, right):
        try:
            gaps.append(abs((left_time - right_time).total_seconds()) / 3600.0)
        except (TypeError, ValueError):
            # Mixed or invalid timestamp representations are treated as unavailable.
            continue
    return min(gaps) if gaps else None


def _temporal_gap_hours_sorted(
    left: tuple[datetime, ...], right: tuple[datetime, ...]
) -> float | None:
    """Find the minimum timestamp gap by merging sorted comparable inputs.

    The caller falls back to the original Cartesian implementation if ordering
    or subtraction semantics are not comparable for the supplied datetimes.
    """
    if not left or not right:
        return None
    left_index = right_index = 0
    minimum: float | None = None
    try:
        while left_index < len(left) and right_index < len(right):
            left_time, right_time = left[left_index], right[right_index]
            gap = abs((left_time - right_time).total_seconds()) / 3600.0
            minimum = gap if minimum is None else min(minimum, gap)
            if left_time < right_time:
                left_index += 1
            elif right_time < left_time:
                right_index += 1
            else:
                return 0.0
    except (TypeError, ValueError):
        return None
    return minimum


def encode_candidate_features(
    graph: FlowGraph,
    left_node_id: str,
    right_node_id: str,
    *,
    graph_index: CandidateGraphIndex | None = None,
) -> CandidateFeatureVector:
    """Encode one entity pair using graph-only evidence/context features.

    Node IDs are used only to look up endpoints and graph adjacency; they are
    never copied into the returned numeric vector. The caller must keep labels
    and provenance references in separate dataset fields.
    """
    if left_node_id == right_node_id:
        raise ValueError("candidate endpoints must be distinct")
    left = graph.nodes.get(left_node_id)
    right = graph.nodes.get(right_node_id)
    if left is None or right is None:
        raise ValueError("candidate endpoints must exist in the graph")
    if left.node_kind != "ENTITY" or right.node_kind != "ENTITY":
        raise ValueError("candidate endpoints must both be entities")

    graph_index = graph_index or build_candidate_graph_index(graph)
    pair = _pair_key(left_node_id, right_node_id)
    direct_edges = graph_index.direct_edges.get(pair, ())
    left_neighbors = graph_index.neighbors[left_node_id]
    right_neighbors = graph_index.neighbors[right_node_id]

    common_neighbors = left_neighbors & right_neighbors
    shared_events = common_neighbors & graph_index.event_neighbors[left_node_id]
    shared_non_events = common_neighbors - shared_events

    left_events = graph_index.event_neighbors[left_node_id]
    right_events = graph_index.event_neighbors[right_node_id]
    all_event_ids = left_events | right_events
    event_nodes = [graph.nodes[node_id] for node_id in sorted(all_event_ids)]
    left_event_nodes = [graph.nodes[node_id] for node_id in sorted(left_events)]
    right_event_nodes = [graph.nodes[node_id] for node_id in sorted(right_events)]
    left_timestamps = graph_index.event_timestamps[left_node_id]
    right_timestamps = graph_index.event_timestamps[right_node_id]
    if left_timestamps is not None and right_timestamps is not None:
        temporal_gap = _temporal_gap_hours_sorted(left_timestamps, right_timestamps)
        if temporal_gap is None and left_timestamps and right_timestamps:
            temporal_gap = _temporal_gap_hours(list(left_timestamps), list(right_timestamps))
    else:
        temporal_gap = _temporal_gap_hours(
            [node.timestamp for node in left_event_nodes if isinstance(node.timestamp, datetime)],
            [node.timestamp for node in right_event_nodes if isinstance(node.timestamp, datetime)],
        )

    amounts = [float(node.amount) for node in event_nodes if node.amount is not None]
    left_amounts = [float(node.amount) for node in left_event_nodes if node.amount is not None]
    right_amounts = [float(node.amount) for node in right_event_nodes if node.amount is not None]
    amount_similarity: float | None = None
    if left_amounts and right_amounts:
        left_mean = sum(left_amounts) / len(left_amounts)
        right_mean = sum(right_amounts) / len(right_amounts)
        amount_similarity = max(
            0.0,
            min(1.0, 1.0 - abs(left_mean - right_mean) / max(abs(left_mean), abs(right_mean), 1.0)),
        )

    source_event_ids: set[str] = set(left.source_event_ids) | set(right.source_event_ids)
    source_evidence_ids: set[str] = set(left.source_evidence_ids) | set(right.source_evidence_ids)
    relevant_nodes = {left_node_id, right_node_id} | common_neighbors
    for edge in (
        *graph_index.incident_edges[left_node_id],
        *graph_index.incident_edges[right_node_id],
    ):
        source_event_ids.update(edge.source_event_ids)
        source_evidence_ids.update(edge.source_evidence_ids)
    for node_id in relevant_nodes:
        node = graph.nodes[node_id]
        source_event_ids.update(node.source_event_ids)
        source_evidence_ids.update(node.source_evidence_ids)

    if direct_edges:
        context_type = "DIRECT_OBSERVED_RELATIONSHIP"
    elif shared_events:
        context_type = "SHARED_EVENT_CONTEXT"
    elif shared_non_events:
        context_type = "SHARED_NON_EVENT_CONTEXT"
    elif left.entity_type == right.entity_type:
        context_type = "SAME_TYPE_UNLINKED"
    else:
        context_type = "OTHER"

    left_degree = len(left_neighbors)
    right_degree = len(right_neighbors)
    left_frequency = len(left_events)
    right_frequency = len(right_events)
    frequency_min = min(left_frequency, right_frequency)
    frequency_max = max(left_frequency, right_frequency)
    temporal_missing = temporal_gap is None
    amount_stats_missing = not amounts
    amount_similarity_missing = amount_similarity is None
    numeric_values = [
        _log_count(min(left_degree, right_degree)),
        _log_count(max(left_degree, right_degree)),
        _log_count(abs(left_degree - right_degree)),
        _log_count(len(direct_edges)),
        _log_count(len(common_neighbors)),
        _log_count(len(shared_events)),
        _log_count(len(shared_non_events)),
        _log_count(len(source_event_ids)),
        _log_count(len(source_evidence_ids)),
        _log_count(frequency_min),
        _log_count(frequency_max),
        (frequency_min / frequency_max) if frequency_max else 0.0,
        _log_count(temporal_gap) if temporal_gap is not None else 0.0,
        _log_count(len(amounts)),
        _log_amount(sum(amounts) / len(amounts)) if amounts else 0.0,
        _log_amount(max(amounts)) if amounts else 0.0,
        amount_similarity if amount_similarity is not None else 0.0,
        float(bool(direct_edges)),
        float(bool(shared_events)),
        float(bool(shared_non_events)),
    ]
    missing_mask = [
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        float(temporal_missing),
        0.0,
        float(amount_stats_missing),
        float(amount_stats_missing),
        float(amount_similarity_missing),
        0.0,
        0.0,
        0.0,
    ]
    entity_type = left.entity_type if left.entity_type == right.entity_type else "OTHER"
    values = tuple(
        _one_hot(entity_type, ENTITY_TYPES)
        + _one_hot(context_type, CANDIDATE_CONTEXT_TYPES)
        + numeric_values
    )
    vector = CandidateFeatureVector(values, tuple(missing_mask))
    if len(vector.values) != FEATURE_DIM or len(vector.missing_mask) != len(NUMERIC_FIELDS):
        raise RuntimeError("M2 ranking feature encoder violated its schema dimensions")
    return vector
