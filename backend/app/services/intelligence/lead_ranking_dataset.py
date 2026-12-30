"""Reproducible synthetic candidate dataset for M2 lead ranking."""

from __future__ import annotations

from dataclasses import dataclass

from app.seed.operation_nila import SyntheticFlowCase
from app.services.intelligence.flow_dataset import generate_pair_examples, split_cases_by_template
from app.services.intelligence.lead_ranking_features import (
    FEATURE_SCHEMA_VERSION,
    CandidateFeatureVector,
    encode_candidate_features,
    feature_schema,
)


@dataclass(frozen=True)
class CandidateProvenance:
    """References for later explanation; these are never part of model features."""

    source_event_ids: tuple[str, ...]
    source_evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class LeadRankingCandidate:
    """One supervised candidate with labels and sampling metadata kept separate."""

    case_id: str
    template_name: str
    left_node_id: str
    right_node_id: str
    features: CandidateFeatureVector
    relevance_label: int
    is_hard_negative: bool
    provenance: CandidateProvenance


@dataclass(frozen=True)
class LeadRankingDataset:
    feature_schema_version: str
    feature_schema: dict
    seed: int
    splits: dict[str, tuple[LeadRankingCandidate, ...]]
    template_assignments: tuple[tuple[str, str], ...]


def _candidate_provenance(case: SyntheticFlowCase, left_node_id: str, right_node_id: str) -> CandidateProvenance:
    graph = case.graph
    endpoints = {left_node_id, right_node_id}
    event_ids: set[str] = set()
    evidence_ids: set[str] = set()
    related_nodes = set(endpoints)
    for node_id in endpoints:
        node = graph.nodes[node_id]
        event_ids.update(node.source_event_ids)
        evidence_ids.update(node.source_evidence_ids)

    for edge in graph.edges:
        endpoint_edge = edge.source in endpoints or edge.target in endpoints
        if not endpoint_edge:
            continue
        other_id = edge.target if edge.source in endpoints else edge.source
        related_nodes.add(other_id)
        event_ids.update(edge.source_event_ids)
        evidence_ids.update(edge.source_evidence_ids)
    for node_id in related_nodes:
        node = graph.nodes.get(node_id)
        if node is not None:
            event_ids.update(node.source_event_ids)
            evidence_ids.update(node.source_evidence_ids)
    return CandidateProvenance(tuple(sorted(event_ids)), tuple(sorted(evidence_ids)))


def _records_for_cases(cases: list[SyntheticFlowCase]) -> tuple[LeadRankingCandidate, ...]:
    rows: list[LeadRankingCandidate] = []
    for case in cases:
        for pair in generate_pair_examples(case):
            # The encoder sees only the observable graph and endpoint references.
            # pair.label and pair.is_hard_negative are deliberately copied only
            # into separate supervision/sampling fields below.
            features = encode_candidate_features(
                case.graph,
                pair.left_node_id,
                pair.right_node_id,
            )
            rows.append(
                LeadRankingCandidate(
                    case_id=case.case_id,
                    template_name=case.template_name,
                    left_node_id=pair.left_node_id,
                    right_node_id=pair.right_node_id,
                    features=features,
                    relevance_label=pair.label,
                    is_hard_negative=pair.is_hard_negative,
                    provenance=_candidate_provenance(
                        case, pair.left_node_id, pair.right_node_id
                    ),
                )
            )
    return tuple(
        sorted(
            rows,
            key=lambda row: (
                row.template_name,
                row.case_id,
                row.left_node_id,
                row.right_node_id,
                row.relevance_label,
            ),
        )
    )


def build_lead_ranking_dataset(
    cases: list[SyntheticFlowCase],
    *,
    seed: int = 2026,
) -> LeadRankingDataset:
    """Build train/validation/test candidates split by complete scenario template.

    Synthetic hidden identity/flow labels are converted to relevance labels by
    M1.1's pair generator, then stored separately from graph-derived features.
    No model training or test-split fitting occurs here.
    """
    case_splits = split_cases_by_template(cases, seed=seed)
    assignments = tuple(
        sorted(
            (template, split_name)
            for split_name, split_cases in case_splits.items()
            for template in {case.template_name for case in split_cases}
        )
    )
    splits = {
        split_name: _records_for_cases(split_cases)
        for split_name, split_cases in case_splits.items()
    }
    return LeadRankingDataset(
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        feature_schema=feature_schema(),
        seed=seed,
        splits=splits,
        template_assignments=assignments,
    )
