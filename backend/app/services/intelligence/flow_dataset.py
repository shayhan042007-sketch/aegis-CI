"""Case/template-level splitting and label-sidecar pair generation."""

from __future__ import annotations

import random
from dataclasses import dataclass
from itertools import combinations

from app.seed.operation_nila import SyntheticFlowCase


@dataclass(frozen=True)
class PairExample:
    case_id: str
    left_node_id: str
    right_node_id: str
    label: int
    pair_kind: str
    is_hard_negative: bool = False


def split_cases_by_template(
    cases: list[SyntheticFlowCase],
    *,
    seed: int = 2026,
    train_fraction: float = 0.7,
    validation_fraction: float = 0.15,
) -> dict[str, list[SyntheticFlowCase]]:
    """Split whole templates so examples from one motif cannot cross partitions."""
    if not 0.0 < train_fraction < 1.0 or not 0.0 < validation_fraction < 1.0:
        raise ValueError("split fractions must be between zero and one")
    if train_fraction + validation_fraction >= 1.0:
        raise ValueError("train and validation fractions must leave a test fraction")
    grouped: dict[str, list[SyntheticFlowCase]] = {}
    seen_case_ids: set[str] = set()
    for case in cases:
        if case.case_id in seen_case_ids:
            raise ValueError(f"duplicate case id: {case.case_id}")
        seen_case_ids.add(case.case_id)
        grouped.setdefault(case.template_name, []).append(case)
    templates = sorted(grouped)
    if len(templates) < 3:
        raise ValueError("at least three distinct templates are required for train/validation/test splitting")
    random.Random(seed).shuffle(templates)
    train_count = max(1, min(len(templates) - 2, round(len(templates) * train_fraction)))
    validation_count = max(1, min(len(templates) - train_count - 1, round(len(templates) * validation_fraction)))
    assignments = {
        "train": set(templates[:train_count]),
        "validation": set(templates[train_count : train_count + validation_count]),
        "test": set(templates[train_count + validation_count :]),
    }
    return {
        name: [case for case in cases if case.template_name in template_names]
        for name, template_names in assignments.items()
    }


def generate_pair_examples(case: SyntheticFlowCase) -> list[PairExample]:
    """Generate entity-identity positives and same-type/context hard negatives.

    Labels are read only from ``SyntheticFlowCase`` sidecars. They are never
    copied into the graph or feature encoder.
    """
    entity_nodes = {
        node_id: node
        for node_id, node in case.graph.nodes.items()
        if node.node_kind == "ENTITY"
    }
    positives: set[tuple[str, str, str]] = set()
    by_identity: dict[str, list[str]] = {}
    for node_id, identity in case.entity_identity_labels.items():
        if node_id in entity_nodes:
            by_identity.setdefault(identity, []).append(node_id)
    for members in by_identity.values():
        for left, right in combinations(sorted(members), 2):
            if entity_nodes[left].entity_type == entity_nodes[right].entity_type:
                positives.add((left, right, "ENTITY_IDENTITY"))

    for source, target in case.positive_flow_pairs:
        if source in entity_nodes and target in entity_nodes:
            left, right = sorted((source, target))
            positives.add((left, right, "TRANSACTION_FLOW"))

    examples = [
        PairExample(case.case_id, left, right, 1, kind)
        for left, right, kind in sorted(positives)
    ]
    positive_keys = {(left, right) for left, right, _ in positives}
    neighbors: dict[str, set[str]] = {node_id: set() for node_id in entity_nodes}
    for edge in case.graph.edges:
        if edge.source in neighbors and edge.target in neighbors:
            neighbors[edge.source].add(edge.target)
            neighbors[edge.target].add(edge.source)
    benign_ids = set(case.benign_lookalike_node_ids)
    for left, right in combinations(sorted(entity_nodes), 2):
        if (left, right) in positive_keys:
            continue
        if entity_nodes[left].entity_type != entity_nodes[right].entity_type:
            continue
        shared_context = bool(neighbors[left] & neighbors[right])
        lookalike = left in benign_ids or right in benign_ids
        examples.append(
            PairExample(
                case.case_id,
                left,
                right,
                0,
                "HARD_NEGATIVE" if shared_context or lookalike else "NEGATIVE",
                is_hard_negative=shared_context or lookalike,
            )
        )
    return examples
