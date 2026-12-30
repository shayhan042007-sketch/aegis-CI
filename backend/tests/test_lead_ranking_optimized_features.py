"""Reference equivalence tests for the indexed M2 candidate path."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from itertools import combinations, product

from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.flow_graph import FlowEdge, FlowGraph, FlowNode
from app.services.intelligence.lead_ranking_dataset import CandidateProvenance
from app.services.intelligence.lead_ranking_features import (
    CANDIDATE_CONTEXT_TYPES,
    ENTITY_TYPES,
    FEATURE_DIM,
    MODEL_INPUT_DIM,
    NUMERIC_FIELDS,
    CandidateFeatureVector,
    _log_amount,
    _log_count,
    _one_hot,
    _pair_key,
    build_candidate_graph_index,
    encode_candidate_features,
)
from app.services.intelligence.lead_ranking_inference import (
    LeadRankingInferenceEngine,
    _candidate_provenance,
    generate_case_candidates,
)
from app.services.intelligence.lead_ranking_model import CandidateScoringInput


def _reference_temporal_gap(left: list[datetime], right: list[datetime]) -> float | None:
    gaps = []
    for left_time, right_time in product(left, right):
        try:
            gaps.append(abs((left_time - right_time).total_seconds()) / 3600.0)
        except (TypeError, ValueError):
            continue
    return min(gaps) if gaps else None


def _reference_encode(graph: FlowGraph, left_id: str, right_id: str) -> CandidateFeatureVector:
    """Pre-index M2 encoder, retained in tests as a behavior oracle."""
    left, right = graph.nodes[left_id], graph.nodes[right_id]
    adjacency = {node_id: set() for node_id in graph.nodes}
    direct_edges = []
    pair = _pair_key(left_id, right_id)
    for edge in graph.edges:
        if edge.source not in graph.nodes or edge.target not in graph.nodes:
            continue
        adjacency[edge.source].add(edge.target)
        adjacency[edge.target].add(edge.source)
        if _pair_key(edge.source, edge.target) == pair:
            direct_edges.append(edge)

    common = adjacency[left_id] & adjacency[right_id]
    shared_events = {node_id for node_id in common if graph.nodes[node_id].node_kind == "EVENT"}
    shared_non_events = common - shared_events
    left_events = {node_id for node_id in adjacency[left_id] if graph.nodes[node_id].node_kind == "EVENT"}
    right_events = {node_id for node_id in adjacency[right_id] if graph.nodes[node_id].node_kind == "EVENT"}
    all_event_ids = left_events | right_events
    event_nodes = [graph.nodes[node_id] for node_id in sorted(all_event_ids)]
    left_event_nodes = [graph.nodes[node_id] for node_id in sorted(left_events)]
    right_event_nodes = [graph.nodes[node_id] for node_id in sorted(right_events)]
    left_timestamps = [node.timestamp for node in left_event_nodes if isinstance(node.timestamp, datetime)]
    right_timestamps = [node.timestamp for node in right_event_nodes if isinstance(node.timestamp, datetime)]
    temporal_gap = _reference_temporal_gap(left_timestamps, right_timestamps)
    amounts = [float(node.amount) for node in event_nodes if node.amount is not None]
    left_amounts = [float(node.amount) for node in left_event_nodes if node.amount is not None]
    right_amounts = [float(node.amount) for node in right_event_nodes if node.amount is not None]
    amount_similarity = None
    if left_amounts and right_amounts:
        left_mean = sum(left_amounts) / len(left_amounts)
        right_mean = sum(right_amounts) / len(right_amounts)
        amount_similarity = max(
            0.0,
            min(1.0, 1.0 - abs(left_mean - right_mean) / max(abs(left_mean), abs(right_mean), 1.0)),
        )

    source_event_ids = set(left.source_event_ids) | set(right.source_event_ids)
    source_evidence_ids = set(left.source_evidence_ids) | set(right.source_evidence_ids)
    relevant_nodes = {left_id, right_id} | common
    for edge in graph.edges:
        touches_candidate = edge.source in (left_id, right_id) or edge.target in (left_id, right_id)
        if touches_candidate and (edge.source in relevant_nodes or edge.target in relevant_nodes):
            source_event_ids.update(edge.source_event_ids)
            source_evidence_ids.update(edge.source_evidence_ids)
    for node_id in relevant_nodes:
        node = graph.nodes[node_id]
        source_event_ids.update(node.source_event_ids)
        source_evidence_ids.update(node.source_evidence_ids)

    if direct_edges:
        context = "DIRECT_OBSERVED_RELATIONSHIP"
    elif shared_events:
        context = "SHARED_EVENT_CONTEXT"
    elif shared_non_events:
        context = "SHARED_NON_EVENT_CONTEXT"
    elif left.entity_type == right.entity_type:
        context = "SAME_TYPE_UNLINKED"
    else:
        context = "OTHER"

    left_degree, right_degree = len(adjacency[left_id]), len(adjacency[right_id])
    left_frequency, right_frequency = len(left_events), len(right_events)
    frequency_min, frequency_max = min(left_frequency, right_frequency), max(left_frequency, right_frequency)
    temporal_missing = temporal_gap is None
    amount_stats_missing = not amounts
    amount_similarity_missing = amount_similarity is None
    numeric_values = [
        _log_count(min(left_degree, right_degree)), _log_count(max(left_degree, right_degree)),
        _log_count(abs(left_degree - right_degree)), _log_count(len(direct_edges)),
        _log_count(len(common)), _log_count(len(shared_events)), _log_count(len(shared_non_events)),
        _log_count(len(source_event_ids)), _log_count(len(source_evidence_ids)),
        _log_count(frequency_min), _log_count(frequency_max),
        frequency_min / frequency_max if frequency_max else 0.0,
        _log_count(temporal_gap) if temporal_gap is not None else 0.0,
        _log_count(len(amounts)), _log_amount(sum(amounts) / len(amounts)) if amounts else 0.0,
        _log_amount(max(amounts)) if amounts else 0.0,
        amount_similarity if amount_similarity is not None else 0.0,
        float(bool(direct_edges)), float(bool(shared_events)), float(bool(shared_non_events)),
    ]
    missing_mask = [
        0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
        0.0, 0.0, float(temporal_missing), 0.0, float(amount_stats_missing),
        float(amount_stats_missing), float(amount_similarity_missing), 0.0, 0.0, 0.0,
    ]
    entity_type = left.entity_type if left.entity_type == right.entity_type else "OTHER"
    values = tuple(_one_hot(entity_type, ENTITY_TYPES)
                   + _one_hot(context, CANDIDATE_CONTEXT_TYPES) + numeric_values)
    assert len(numeric_values) == len(NUMERIC_FIELDS)
    assert len(values) == FEATURE_DIM
    return CandidateFeatureVector(values, tuple(missing_mask))


def _reference_provenance(graph: FlowGraph, left: str, right: str) -> CandidateProvenance:
    endpoints = {left, right}
    related = set(endpoints)
    event_ids: set[str] = set()
    evidence_ids: set[str] = set()
    for edge in graph.edges:
        if edge.source not in endpoints and edge.target not in endpoints:
            continue
        other = edge.target if edge.source in endpoints else edge.source
        if other in graph.nodes:
            related.add(other)
        event_ids.update(edge.source_event_ids)
        evidence_ids.update(edge.source_evidence_ids)
    for node_id in related:
        node = graph.nodes.get(node_id)
        if node is not None:
            event_ids.update(node.source_event_ids)
            evidence_ids.update(node.source_evidence_ids)
    return CandidateProvenance(tuple(sorted(event_ids)), tuple(sorted(evidence_ids)))


def _edge_case_graph() -> FlowGraph:
    graph = FlowGraph("edge-cases")
    graph.nodes.update({
        "a": FlowNode("a", "ENTITY", entity_type="PHONE", source_event_ids=("na",), source_evidence_ids=("ea",)),
        "b": FlowNode("b", "ENTITY", entity_type="BANK_ACCOUNT", source_event_ids=("nb",), source_evidence_ids=("eb",)),
        "c": FlowNode("c", "ENTITY", entity_type="PHONE", source_event_ids=("nc",), source_evidence_ids=("ec",)),
        "v1": FlowNode("v1", "EVENT", record_type="UPI", amount=10.0,
                       timestamp=datetime(2026, 1, 2, 10), source_event_ids=("ev1",), source_evidence_ids=("evidence1",)),
        "v2": FlowNode("v2", "EVENT", record_type="BANK", amount=20.0,
                       timestamp=datetime(2026, 1, 2, 11), source_event_ids=("ev2",), source_evidence_ids=("evidence2",)),
        "v3": FlowNode("v3", "EVENT", record_type="CDR", source_event_ids=("ev3",), source_evidence_ids=("evidence3",)),
        "v4": FlowNode("v4", "EVENT", record_type="UPI", amount=40.0,
                       timestamp=datetime(2026, 1, 2, 12, tzinfo=timezone(timedelta(hours=5, minutes=30))),
                       source_event_ids=("ev4",), source_evidence_ids=("evidence4",)),
        "v5": FlowNode("v5", "EVENT", record_type="BANK", amount=80.0,
                       timestamp=datetime(2026, 1, 2, 7, tzinfo=timezone.utc),
                       source_event_ids=("ev5",), source_evidence_ids=("evidence5",)),
    })
    graph.edges.extend([
        FlowEdge("a", "v1", "OBSERVED_PHONE", source_event_ids=("ev1",), source_evidence_ids=("evidence1",)),
        FlowEdge("b", "v1", "OBSERVED_UPI", source_event_ids=("ev1",), source_evidence_ids=("evidence1",)),
        FlowEdge("a", "v2", "OBSERVED_PHONE", source_event_ids=("ev2",), source_evidence_ids=("evidence2",)),
        FlowEdge("b", "v3", "OBSERVED_BANK_ACCOUNT", source_event_ids=("ev3",), source_evidence_ids=("evidence3",)),
        FlowEdge("a", "v4", "OBSERVED_PHONE", source_event_ids=("ev4",), source_evidence_ids=("evidence4",)),
        FlowEdge("b", "v5", "OBSERVED_BANK_ACCOUNT", source_event_ids=("ev5",), source_evidence_ids=("evidence5",)),
        FlowEdge("a", "c", "SHARED_CONTEXT", source_event_ids=("ctx",), source_evidence_ids=("ctx-doc",)),
        FlowEdge("b", "c", "SHARED_CONTEXT", source_event_ids=("ctx",), source_evidence_ids=("ctx-doc",)),
        FlowEdge("a", "b", "CALLED", source_event_ids=("direct-1",), source_evidence_ids=("direct-doc",)),
        FlowEdge("a", "b", "ASSOCIATED_WITH", source_event_ids=("direct-2",), source_evidence_ids=("direct-doc-2",)),
        # A dangling edge is ignored by adjacency but remains part of source provenance.
        FlowEdge("a", "missing", "OTHER", source_event_ids=("dangling",), source_evidence_ids=("dangling-doc",)),
        FlowEdge("a", "a", "SELF", source_event_ids=("self",), source_evidence_ids=("self-doc",)),
    ])
    return graph


def test_indexed_features_and_provenance_match_reference_on_synthetic_graphs():
    graphs = [_edge_case_graph()]
    graphs.extend(copy.deepcopy(case.graph) for case in generate_synthetic_flow_cases(cases_per_template=1, seed=9201))

    for graph in graphs:
        graph_index = build_candidate_graph_index(graph)
        assert MODEL_INPUT_DIM == 52
        entities = sorted(node_id for node_id, node in graph.nodes.items() if node.node_kind == "ENTITY")
        for left, right in combinations(entities, 2):
            actual = encode_candidate_features(graph, left, right, graph_index=graph_index)
            assert actual == _reference_encode(graph, left, right)
            assert _candidate_provenance(graph, left, right, graph_index=graph_index) == _reference_provenance(
                graph, left, right
            )

        actual_candidates = list(generate_case_candidates(graph, max_candidates=40, graph_index=graph_index))
        old_relationships = {
            tuple(sorted((edge.source, edge.target)))
            for edge in graph.edges
            if edge.source in graph.nodes and edge.target in graph.nodes
            and graph.nodes[edge.source].node_kind == graph.nodes[edge.target].node_kind == "ENTITY"
        }
        expected_pairs = []
        for left, right in combinations(entities, 2):
            if tuple(sorted((left, right))) in old_relationships:
                continue
            expected_pairs.append((left, right))
            if len(expected_pairs) == 40:
                break
        assert [(row.left_node_id, row.right_node_id) for row in actual_candidates] == expected_pairs


def test_temporal_merge_matches_reference_across_aware_timezone_offsets():
    graph = FlowGraph("timezone-gap")
    graph.nodes["a"] = FlowNode("a", "ENTITY", entity_type="PHONE")
    graph.nodes["b"] = FlowNode("b", "ENTITY", entity_type="BANK_ACCOUNT")
    timestamps = [
        ("a", datetime(2026, 2, 1, 12, tzinfo=timezone(timedelta(hours=5, minutes=30)))),
        ("a", datetime(2026, 2, 3, 8, tzinfo=timezone.utc)),
        ("b", datetime(2026, 2, 1, 5, tzinfo=timezone.utc)),
        ("b", datetime(2026, 2, 2, 20, tzinfo=timezone(timedelta(hours=-4)))),
    ]
    for index, (entity_id, timestamp) in enumerate(timestamps):
        event_id = f"event-{index}"
        graph.nodes[event_id] = FlowNode(
            event_id,
            "EVENT",
            timestamp=timestamp,
            source_event_ids=(event_id,),
            source_evidence_ids=(f"evidence-{index}",),
        )
        graph.edges.append(FlowEdge(entity_id, event_id, "OBSERVED", source_event_ids=(event_id,)))

    graph_index = build_candidate_graph_index(graph)
    assert graph_index.event_timestamps["a"] is not None
    assert graph_index.event_timestamps["b"] is not None
    optimized = encode_candidate_features(graph, "a", "b", graph_index=graph_index)
    assert optimized == _reference_encode(graph, "a", "b")


def test_indexed_inference_preserves_reference_ranking_and_lead_provenance(tmp_path):
    from tests.test_lead_ranking_inference import _trained_model

    graph = copy.deepcopy(generate_synthetic_flow_cases(cases_per_template=1, seed=9201)[0].graph)
    model = _trained_model(tmp_path)
    max_candidates, top_k = 15, 3
    result = LeadRankingInferenceEngine(model, max_candidates=max_candidates).infer(graph, top_k=top_k)

    entities = sorted(
        (node_id, node) for node_id, node in graph.nodes.items()
        if node.node_kind == "ENTITY" and node.node_id == node_id
    )
    existing = {
        tuple(sorted((edge.source, edge.target))) for edge in graph.edges
        if edge.source in graph.nodes and edge.target in graph.nodes
        and graph.nodes[edge.source].node_kind == graph.nodes[edge.target].node_kind == "ENTITY"
    }
    reference_inputs = []
    for (left, _), (right, _) in combinations(entities, 2):
        if tuple(sorted((left, right))) in existing:
            continue
        reference_inputs.append(CandidateScoringInput(
            left_node_id=left,
            right_node_id=right,
            features=_reference_encode(graph, left, right),
            provenance=_reference_provenance(graph, left, right),
        ))
        if len(reference_inputs) == max_candidates + 1:
            break

    expected_ranking = model.rank_candidates(reference_inputs, top_k=top_k, max_candidates=max_candidates)
    assert result.ranking == expected_ranking
    expected_provenance = {
        (row.left_node_id, row.right_node_id): row.provenance for row in reference_inputs
    }
    assert [
        (lead.left_node_id, lead.right_node_id, lead.relevance_score, lead.provenance)
        for lead in result.leads
    ] == [
        (lead.left_node_id, lead.right_node_id, lead.relevance_score,
         expected_provenance[(lead.left_node_id, lead.right_node_id)])
        for lead in expected_ranking.leads
    ]
