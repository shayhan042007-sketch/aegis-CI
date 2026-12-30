"""Stable numeric feature encoding for flow graphs (no labels or identifiers)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.services.intelligence.flow_graph import FlowGraph, FlowNode

FEATURE_SCHEMA_VERSION = "aegis-flow-node-v1"
NODE_KINDS = ("ENTITY", "EVENT")
ENTITY_TYPES = ("PHONE", "DEVICE", "PERSON_CANDIDATE", "IP_ADDRESS", "BANK_ACCOUNT", "UPI", "OTHER")
RECORD_TYPES = ("CDR", "IPDR", "CAF", "BANK", "UPI", "TOWER", "OTHER")
CONFIDENCE_TYPES = ("CONFIRMED", "PROBABLE", "WEAK_CANDIDATE", "UNVERIFIED", "OTHER")
CURRENCY_TYPES = ("INR", "USD", "EUR", "GBP", "OTHER", "MISSING")

# This ordered tuple is the public feature contract. Each field has a matching
# missingness bit in FeatureVector.missing_mask.
NUMERIC_FIELDS = (
    "amount_log1p",
    "hour_sin",
    "hour_cos",
    "weekday_sin",
    "weekday_cos",
    "source_port_present",
    "primary_identifier_present",
    "secondary_identifier_present",
    "timestamp_uncertain",
    "in_degree_log1p",
    "out_degree_log1p",
    "provenance_event_count_log1p",
    "provenance_evidence_count_log1p",
)
FEATURE_DIM = (
    len(NODE_KINDS)
    + len(ENTITY_TYPES)
    + len(RECORD_TYPES)
    + len(CONFIDENCE_TYPES)
    + len(CURRENCY_TYPES)
    + len(NUMERIC_FIELDS)
)


@dataclass(frozen=True)
class FeatureVector:
    values: tuple[float, ...]
    missing_mask: tuple[float, ...]
    schema_version: str = FEATURE_SCHEMA_VERSION


def feature_schema() -> dict:
    """Return a deterministic schema descriptor suitable for dataset metadata."""
    return {
        "version": FEATURE_SCHEMA_VERSION,
        "categorical_fields": {
            "node_kind": NODE_KINDS,
            "entity_type": ENTITY_TYPES,
            "record_type": RECORD_TYPES,
            "confidence_category": CONFIDENCE_TYPES,
            "currency": CURRENCY_TYPES,
        },
        "numeric_fields": NUMERIC_FIELDS,
        "feature_dim": FEATURE_DIM,
        "missing_mask_dim": len(NUMERIC_FIELDS),
        "edge_types": EDGE_TYPES,
        "edge_feature_dim": EDGE_FEATURE_DIM,
        "identifier_values_included": False,
        "ground_truth_included": False,
    }


def _one_hot(value: str | None, categories: tuple[str, ...]) -> list[float]:
    fallback = "OTHER" if "OTHER" in categories else categories[-1]
    normalized = value if value in categories else fallback
    return [float(normalized == category) for category in categories]


def _log_count(value: int) -> float:
    # Fixed monotonic scaling; no case-wide statistics that could leak across splits.
    return math.log1p(max(0, value)) / 10.0


EDGE_TYPES = (
    "CALLED",
    "ASSOCIATED_WITH",
    "REGISTERED_TO",
    "USED_IP",
    "TRANSFERRED_TO",
    "POSSIBLE_MATCH",
    "OBSERVED_PHONE",
    "OBSERVED_DEVICE",
    "OBSERVED_PERSON",
    "OBSERVED_IP_ADDRESS",
    "OBSERVED_BANK_ACCOUNT",
    "OBSERVED_UPI",
    "OBSERVED_SUBSCRIBER_NAME",
    "OBSERVED_SUBSCRIBER_ID",
    "SHARED_CONTEXT",
    "OTHER",
)
EDGE_CONFIDENCE_TYPES = ("CONFIRMED", "PROBABLE", "WEAK_CANDIDATE", "UNVERIFIED", "OTHER")
EDGE_REVIEW_TYPES = ("PENDING_REVIEW", "CONFIRMED_BY_IO", "REJECTED_BY_IO", "OTHER")
EDGE_FEATURE_DIM = len(EDGE_TYPES) + len(EDGE_CONFIDENCE_TYPES) + len(EDGE_REVIEW_TYPES) + 3


def encode_node(node: FlowNode, *, in_degree: int = 0, out_degree: int = 0) -> FeatureVector:
    timestamp = node.timestamp
    if timestamp is None:
        hour_sin = hour_cos = weekday_sin = weekday_cos = 0.0
        time_missing = True
    else:
        hour = timestamp.hour + timestamp.minute / 60.0
        hour_sin = math.sin(2.0 * math.pi * hour / 24.0)
        hour_cos = math.cos(2.0 * math.pi * hour / 24.0)
        weekday_sin = math.sin(2.0 * math.pi * timestamp.weekday() / 7.0)
        weekday_cos = math.cos(2.0 * math.pi * timestamp.weekday() / 7.0)
        time_missing = False

    amount_missing = node.amount is None
    amount_log = math.log1p(abs(node.amount)) / 20.0 if node.amount is not None else 0.0
    numerics = [
        amount_log,
        hour_sin,
        hour_cos,
        weekday_sin,
        weekday_cos,
        _log_count(in_degree),
        _log_count(out_degree),
        _log_count(len(node.source_event_ids)),
        _log_count(len(node.source_evidence_ids)),
    ]
    missing = [
        amount_missing,
        time_missing,
        time_missing,
        time_missing,
        time_missing,
        not node.source_port_present,
        not node.primary_present,
        not node.secondary_present,
        False,
        False,
        False,
        False,
        False,
    ]
    # Presence and uncertainty flags are listed before the numeric statistics;
    # keep the schema contract aligned with the emitted vector.
    values = (
        *_one_hot(node.node_kind, NODE_KINDS),
        *_one_hot(node.entity_type, ENTITY_TYPES),
        *_one_hot(node.record_type, RECORD_TYPES),
        *_one_hot(node.confidence_category, CONFIDENCE_TYPES),
        *_one_hot(node.currency or "MISSING", CURRENCY_TYPES),
        *numerics[:5],
        float(node.source_port_present),
        float(node.primary_present),
        float(node.secondary_present),
        float(node.timestamp_uncertain),
        *numerics[5:],
    )
    return FeatureVector(tuple(values), tuple(float(value) for value in missing))


def encode_graph(graph: FlowGraph) -> dict[str, FeatureVector]:
    degrees: dict[str, list[int]] = {node_id: [0, 0] for node_id in graph.nodes}
    for edge in graph.edges:
        if edge.source in degrees:
            degrees[edge.source][1] += 1
        if edge.target in degrees:
            degrees[edge.target][0] += 1
    return {
        node_id: encode_node(node, in_degree=degrees[node_id][0], out_degree=degrees[node_id][1])
        for node_id, node in graph.nodes.items()
    }


def encode_edge(edge) -> tuple[float, ...]:
    """Encode an edge without raw identifiers, explanations, or hidden labels."""
    edge_type = edge.edge_type if edge.edge_type in EDGE_TYPES[:-1] else "OTHER"
    confidence = edge.confidence_category if edge.confidence_category in EDGE_CONFIDENCE_TYPES[:-1] else "OTHER"
    review = edge.review_status if edge.review_status in EDGE_REVIEW_TYPES[:-1] else "OTHER"
    return tuple(
        [float(edge_type == category) for category in EDGE_TYPES]
        + [float(confidence == category) for category in EDGE_CONFIDENCE_TYPES]
        + [float(review == category) for category in EDGE_REVIEW_TYPES]
        + [float(edge.is_inferred), _log_count(len(edge.source_event_ids)), _log_count(len(edge.source_evidence_ids))]
    )


def encode_edges(graph: FlowGraph) -> list[tuple[float, ...]]:
    """Return edge feature rows in the same deterministic order as ``graph.edges``."""
    return [encode_edge(edge) for edge in graph.edges]
