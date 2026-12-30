import inspect
import math

from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.flow_dataset import generate_pair_examples
from app.services.intelligence.flow_graph import FlowEdge, FlowGraph, FlowNode
from app.services.intelligence.lead_ranking_dataset import build_lead_ranking_dataset
from app.services.intelligence.lead_ranking_features import (
    FEATURE_DIM,
    FEATURE_SCHEMA_VERSION,
    MODEL_INPUT_DIM,
    NUMERIC_FIELDS,
    encode_candidate_features,
    feature_schema,
)


def test_schema_dimensions_and_order_are_stable_and_document_non_input_fields():
    schema = feature_schema()
    repeated = feature_schema()
    assert schema == repeated
    assert schema["version"] == FEATURE_SCHEMA_VERSION == "aegis-lead-ranking-v1"
    assert schema["feature_dimension"] == FEATURE_DIM
    assert schema["missing_mask_dimension"] == len(NUMERIC_FIELDS)
    assert schema["model_input_dimension"] == MODEL_INPUT_DIM
    assert schema["raw_identifiers_included"] is False
    assert schema["names_or_personal_attributes_included"] is False
    assert schema["hidden_labels_included"] is False
    assert schema["provenance_references_included"] is False
    assert len(NUMERIC_FIELDS) == len(set(NUMERIC_FIELDS))


def test_candidate_features_are_finite_and_missing_event_values_have_masks():
    graph = FlowGraph(case_id="synthetic-case")
    graph.nodes = {
        "entity:left": FlowNode("entity:left", "ENTITY", entity_type="BANK_ACCOUNT"),
        "entity:right": FlowNode("entity:right", "ENTITY", entity_type="BANK_ACCOUNT"),
        "event:incomplete": FlowNode(
            "event:incomplete",
            "EVENT",
            record_type="UPI",
            amount=None,
            timestamp=None,
            primary_present=True,
            secondary_present=False,
        ),
    }
    graph.edges = [FlowEdge("entity:left", "event:incomplete", "OBSERVED_PARTICIPANT")]

    vector = encode_candidate_features(graph, "entity:left", "entity:right")
    assert len(vector.values) == FEATURE_DIM
    assert len(vector.missing_mask) == len(NUMERIC_FIELDS)
    assert len(vector.model_input) == MODEL_INPUT_DIM
    assert all(math.isfinite(value) for value in vector.model_input)
    masks = dict(zip(NUMERIC_FIELDS, vector.missing_mask, strict=True))
    assert masks["temporal_min_gap_hours_log1p"] == 1.0
    assert masks["transaction_amount_mean_log1p"] == 1.0
    assert masks["transaction_amount_max_log1p"] == 1.0
    assert masks["transaction_amount_similarity"] == 1.0


def test_hidden_labels_and_identifiers_do_not_change_candidate_features():
    case = generate_synthetic_flow_cases(cases_per_template=1, seed=317)[0]
    pair = generate_pair_examples(case)[0]
    first = encode_candidate_features(case.graph, pair.left_node_id, pair.right_node_id)
    case.graph.hidden_ground_truth_labels = {pair.left_node_id: "sensitive-sidecar-value"}
    for index, node_id in enumerate(case.entity_identity_labels):
        case.entity_identity_labels[node_id] = f"changed-{index}"
    second = encode_candidate_features(case.graph, pair.left_node_id, pair.right_node_id)

    assert first == second
    assert "label" not in inspect.signature(encode_candidate_features).parameters
    assert "identity" not in inspect.signature(encode_candidate_features).parameters


def test_dataset_split_keeps_complete_templates_separate():
    cases = generate_synthetic_flow_cases(cases_per_template=2, seed=318)
    dataset = build_lead_ranking_dataset(cases, seed=2718)
    templates = {
        split_name: {template for template, assigned_split in dataset.template_assignments if assigned_split == split_name}
        for split_name in ("train", "validation", "test")
    }
    assert not templates["train"] & templates["validation"]
    assert not templates["train"] & templates["test"]
    assert not templates["validation"] & templates["test"]
    for split_name, rows in dataset.splits.items():
        assert {row.template_name for row in rows} <= templates[split_name]
        assert all(row.features.schema_version == FEATURE_SCHEMA_VERSION for row in rows)


def test_hard_negatives_and_benign_lookalikes_are_retained_as_separate_metadata():
    cases = generate_synthetic_flow_cases(cases_per_template=1, seed=319)
    dataset = build_lead_ranking_dataset(cases, seed=319)
    rows = [row for split_rows in dataset.splits.values() for row in split_rows]
    assert any(row.relevance_label == 0 and row.is_hard_negative for row in rows)

    lookalike_ids = {
        node_id
        for case in cases
        for node_id in case.benign_lookalike_node_ids
    }
    assert any(
        row.relevance_label == 0
        and row.is_hard_negative
        and ({row.left_node_id, row.right_node_id} & lookalike_ids)
        for row in rows
    )
    assert all("is_hard_negative" not in row.features.__dict__ for row in rows)


def test_dataset_generation_is_deterministic_and_preserves_provenance():
    cases_a = generate_synthetic_flow_cases(cases_per_template=1, seed=320)
    cases_b = generate_synthetic_flow_cases(cases_per_template=1, seed=320)
    first = build_lead_ranking_dataset(cases_a, seed=7)
    second = build_lead_ranking_dataset(cases_b, seed=7)
    assert first == second
    rows = [row for split_rows in first.splits.values() for row in split_rows]
    assert rows
    assert all(row.provenance.source_event_ids for row in rows)
    assert all(row.provenance.source_evidence_ids for row in rows)
    assert all(row.relevance_label in (0, 1) for row in rows)
