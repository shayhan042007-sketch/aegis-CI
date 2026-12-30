from datetime import datetime, timezone
from types import SimpleNamespace
import uuid

import pytest

from app.seed.operation_nila import SyntheticFlowTemplate, generate_synthetic_flow_cases
from app.services.intelligence.flow_dataset import generate_pair_examples, split_cases_by_template
from app.services.intelligence.flow_features import (
    FEATURE_DIM,
    FEATURE_SCHEMA_VERSION,
    EDGE_FEATURE_DIM,
    encode_graph,
    encode_edges,
    feature_schema,
)
from app.services.intelligence.flow_graph import build_flow_graph
from app.models.intelligence import IntelEntity, IntelEntityIdentifier, IntelEntityRelationship
from app.models.parsing import NormalizedEvent


class _Result:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class _GraphSession:
    def __init__(self, rows_by_model):
        self.rows_by_model = rows_by_model

    def execute(self, statement):
        model = statement.column_descriptions[0]["entity"]
        return _Result(self.rows_by_model[model])


def _database_graph_rows():
    case_id = uuid.uuid4()
    evidence_id = uuid.uuid4()
    entity_a, entity_b = uuid.uuid4(), uuid.uuid4()
    event_id = uuid.uuid4()
    event = SimpleNamespace(
        id=event_id,
        evidence_id=evidence_id,
        record_type="UPI",
        amount_decimal=None,
        currency=None,
        normalized_timestamp_utc=None,
        timestamp_uncertain=True,
        primary_identifier_norm="payer-present",
        secondary_identifier_norm=None,
        source_port=None,
        latitude=None,
        longitude=None,
    )
    entities = [
        SimpleNamespace(id=entity_a, entity_type="UPI", confidence_category="CONFIRMED", source_event_ids=[str(event_id)]),
        SimpleNamespace(id=entity_b, entity_type="UPI", confidence_category="PROBABLE", source_event_ids=[]),
    ]
    identifiers = [
        SimpleNamespace(
            id=uuid.uuid4(),
            entity_id=entity_a,
            source_event_id=event_id,
            source_evidence_id=evidence_id,
            identifier_type="UPI",
        )
    ]
    relationship = SimpleNamespace(
        id=uuid.uuid4(),
        source_entity_id=entity_a,
        target_entity_id=entity_b,
        relationship_type="TRANSFERRED_TO",
        confidence_category="CONFIRMED",
        is_inferred=False,
        review_status="PENDING_REVIEW",
        source_event_ids=[str(event_id)],
        source_evidence_ids=[str(evidence_id)],
    )
    session = _GraphSession(
        {
            IntelEntity: entities,
            NormalizedEvent: [event],
            IntelEntityRelationship: [relationship],
            IntelEntityIdentifier: identifiers,
        }
    )
    return case_id, event_id, evidence_id, entity_a, entity_b, session


def test_flow_graph_builds_entity_event_and_relationship_edges_with_provenance():
    case_id, event_id, evidence_id, entity_a, entity_b, session = _database_graph_rows()
    graph = build_flow_graph(session, case_id)
    assert graph.case_id == str(case_id)
    assert set(graph.nodes) == {f"entity:{entity_a}", f"entity:{entity_b}", f"event:{event_id}"}
    assert any(edge.edge_type == "OBSERVED_UPI" for edge in graph.edges)
    relationship = next(edge for edge in graph.edges if edge.edge_type == "TRANSFERRED_TO")
    assert relationship.source_event_ids == (str(event_id),)
    assert relationship.source_evidence_ids == (str(evidence_id),)
    event_node = graph.nodes[f"event:{event_id}"]
    assert event_node.source_event_ids == (str(event_id),)
    assert event_node.source_evidence_ids == (str(evidence_id),)
    assert graph.nodes[f"entity:{entity_a}"].source_evidence_ids == (str(evidence_id),)


def test_flow_graph_relationship_order_is_deterministic():
    case_id, _, _, _, _, session = _database_graph_rows()
    first = session.rows_by_model[IntelEntityRelationship][0]
    first.id = uuid.UUID(int=2)
    second = SimpleNamespace(
        id=uuid.UUID(int=1),
        source_entity_id=first.source_entity_id,
        target_entity_id=first.target_entity_id,
        relationship_type="ASSOCIATED_WITH",
        confidence_category="PROBABLE",
        is_inferred=True,
        review_status="PENDING_REVIEW",
        source_event_ids=[],
        source_evidence_ids=[],
    )
    session.rows_by_model[IntelEntityRelationship] = [first, second]
    forward = build_flow_graph(session, case_id)
    session.rows_by_model[IntelEntityRelationship] = [second, first]
    reverse = build_flow_graph(session, case_id)
    assert forward.edges == reverse.edges


def test_feature_schema_has_stable_dimensions_and_excludes_labels_and_identifiers():
    cases = generate_synthetic_flow_cases(cases_per_template=1)
    graph = cases[0].graph
    encoded = encode_graph(graph)
    schema = feature_schema()
    assert schema["version"] == FEATURE_SCHEMA_VERSION == "aegis-flow-node-v1"
    assert schema["feature_dim"] == FEATURE_DIM
    assert schema["edge_feature_dim"] == EDGE_FEATURE_DIM
    assert all(len(vector.values) == FEATURE_DIM for vector in encoded.values())
    assert all(len(vector.missing_mask) == len(schema["numeric_fields"]) for vector in encoded.values())
    assert all(len(vector) == EDGE_FEATURE_DIM for vector in encode_edges(graph))
    assert schema["identifier_values_included"] is False
    assert schema["ground_truth_included"] is False
    assert all("ground_truth" not in vars(node) for node in graph.nodes.values())
    assert all("mule-identity" not in repr(vector.values) for vector in encoded.values())


def test_missing_and_incomplete_event_fields_have_masks_and_finite_features():
    _, _, _, _, _, session = _database_graph_rows()
    graph = build_flow_graph(session, uuid.uuid4())
    # The fake query returns the same event rows regardless of requested case.
    vector = encode_graph(graph)[next(key for key in graph.nodes if key.startswith("event:"))]
    assert all(value == value and abs(value) != float("inf") for value in vector.values)
    assert vector.missing_mask[0] == 1.0  # amount absent
    assert vector.missing_mask[1:5] == (1.0, 1.0, 1.0, 1.0)  # timestamp absent
    event = next(node for node in graph.nodes.values() if node.node_kind == "EVENT")
    assert event.primary_present is True
    assert event.secondary_present is False
    assert event.timestamp_uncertain is True


def test_synthetic_case_templates_include_hidden_identity_flow_and_benign_lookalikes():
    templates = (
        SyntheticFlowTemplate("custom_a", (100.0,), (0,), True),
        SyntheticFlowTemplate("custom_b", (200.0,), (3,), False),
    )
    cases = generate_synthetic_flow_cases(cases_per_template=2, templates=templates, seed=42)
    assert len(cases) == 4
    assert {case.template_name for case in cases} == {"custom_a", "custom_b"}
    for case in cases:
        identity_groups = {}
        for node_id, identity in case.entity_identity_labels.items():
            identity_groups.setdefault(identity, []).append(node_id)
        assert max(map(len, identity_groups.values())) >= 2
        assert case.positive_flow_pairs
        assert bool(case.benign_lookalike_node_ids) == (case.template_name == "custom_a")
        assert not any("identity" in edge.edge_type.lower() for edge in case.graph.edges)


def test_pair_generation_emits_identity_positives_and_benign_hard_negatives():
    case = generate_synthetic_flow_cases(cases_per_template=1)[0]
    examples = generate_pair_examples(case)
    assert any(example.label == 1 and example.pair_kind == "ENTITY_IDENTITY" for example in examples)
    assert any(example.label == 1 and example.pair_kind == "TRANSACTION_FLOW" for example in examples)
    hard_negatives = [example for example in examples if example.label == 0 and example.is_hard_negative]
    assert hard_negatives
    assert any(
        example.pair_kind == "HARD_NEGATIVE"
        and (example.left_node_id in case.benign_lookalike_node_ids or example.right_node_id in case.benign_lookalike_node_ids)
        for example in hard_negatives
    )


def test_case_split_keeps_templates_whole_and_is_deterministic():
    cases = generate_synthetic_flow_cases(cases_per_template=2, seed=55)
    splits = split_cases_by_template(cases, seed=11)
    repeated = split_cases_by_template(cases, seed=11)
    template_sets = {name: {case.template_name for case in rows} for name, rows in splits.items()}
    assert not template_sets["train"] & template_sets["validation"]
    assert not template_sets["train"] & template_sets["test"]
    assert not template_sets["validation"] & template_sets["test"]
    assert {name: [case.case_id for case in rows] for name, rows in splits.items()} == {
        name: [case.case_id for case in rows] for name, rows in repeated.items()
    }
    assert sum(len(rows) for rows in splits.values()) == len(cases)
    with pytest.raises(ValueError, match="at least three distinct templates"):
        split_cases_by_template(cases[:2])
