import copy
import json

import pytest
import torch

from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.flow_features import FEATURE_SCHEMA_VERSION
from app.services.intelligence.flow_inference import (
    ArtifactCompatibilityError,
    FlowInferenceEngine,
    InferenceInputError,
)
from app.services.intelligence.flow_model import MODEL_VERSION, FlowSAGEModel
from app.services.intelligence.flow_training import save_model_artifact
from app.services.intelligence.flow_graph import FlowGraph


def _artifact(directory, *, model_version=MODEL_VERSION, schema_version=FEATURE_SCHEMA_VERSION):
    model = FlowSAGEModel(hidden_dim=8, embedding_dim=5, dropout=0.0)
    save_model_artifact(
        model,
        directory,
        seed=44,
        training_configuration={"dropout": 0.0},
    )
    metadata_path = directory / "flow_sage_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["model_version"] = model_version
    metadata["feature_schema_version"] = schema_version
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    return directory


def test_artifact_loads_and_validates_model_schema_and_embedding_dimensions(tmp_path):
    directory = _artifact(tmp_path / "valid")
    engine = FlowInferenceEngine.from_artifact(directory, top_k=3)
    assert engine.metadata["model_version"] == MODEL_VERSION
    assert engine.metadata["feature_schema_version"] == FEATURE_SCHEMA_VERSION
    assert engine.model.encoder.embedding_dim == 5
    assert engine.model.training is False
    assert all(parameter.device.type == "cpu" for parameter in engine.model.parameters())

    bad_schema = _artifact(tmp_path / "bad-schema", schema_version="unknown-schema")
    with pytest.raises(ArtifactCompatibilityError, match="feature schema"):
        FlowInferenceEngine.from_artifact(bad_schema)
    bad_version = _artifact(tmp_path / "bad-version", model_version="unknown-model")
    with pytest.raises(ArtifactCompatibilityError, match="model version"):
        FlowInferenceEngine.from_artifact(bad_version)

    bad_embedding = _artifact(tmp_path / "bad-embedding")
    metadata_path = bad_embedding / "flow_sage_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["embedding_dimension"] = 9
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(ArtifactCompatibilityError):
        FlowInferenceEngine.from_artifact(bad_embedding)


def test_inference_on_new_graph_ranks_bounded_candidates_and_preserves_provenance(tmp_path):
    directory = _artifact(tmp_path / "artifact")
    engine = FlowInferenceEngine.from_artifact(directory, top_k=2, max_candidate_pairs=3)
    graph = generate_synthetic_flow_cases(cases_per_template=1, seed=314)[0].graph
    original = copy.deepcopy(graph)
    result = engine.infer(graph)
    assert result.case_id == graph.case_id
    assert result.model_version == MODEL_VERSION
    assert result.feature_schema_version == FEATURE_SCHEMA_VERSION
    assert result.graph_snapshot_ref.startswith("sha256:")
    assert result.candidate_count > result.candidates_scored == 3
    assert result.candidate_set_truncated is True
    assert len(result.leads) == 2
    assert result.leads[0].relationship_score >= result.leads[1].relationship_score
    assert all(0.0 <= lead.relationship_score <= 1.0 for lead in result.leads)
    assert all(lead.source.node_id in graph.nodes and lead.target.node_id in graph.nodes for lead in result.leads)
    assert all(lead.evidence_provenance.source_evidence_ids for lead in result.leads)
    assert "not a verified relationship" in result.leads[0].explanation
    assert graph == original


def test_empty_graph_and_missing_features_are_handled(tmp_path):
    engine = FlowInferenceEngine.from_artifact(_artifact(tmp_path / "artifact"))
    empty = engine.infer(FlowGraph(case_id="empty-case"))
    assert empty.leads == ()
    assert empty.candidates_scored == 0
    assert empty.candidate_count == 0

    graph = generate_synthetic_flow_cases(cases_per_template=1, seed=315)[0].graph
    # Existing M1.1 generator deliberately includes an event with missing amount/time fields.
    assert any(node.node_kind == "EVENT" and node.amount is None for node in graph.nodes.values())
    result = engine.infer(graph)
    assert result.candidates_scored > 0
    assert result.leads


def test_invalid_candidates_are_skipped_and_top_k_arguments_are_bounded(tmp_path):
    engine = FlowInferenceEngine.from_artifact(_artifact(tmp_path / "artifact"), top_k=4)
    graph = generate_synthetic_flow_cases(cases_per_template=1, seed=316)[0].graph
    entities = sorted(node_id for node_id, node in graph.nodes.items() if node.node_kind == "ENTITY")
    event_id = next(node_id for node_id, node in graph.nodes.items() if node.node_kind == "EVENT")
    result = engine.infer(
        graph,
        candidate_pairs=[
            (entities[0], entities[1]),
            (entities[0], "entity:not-in-this-case"),
            (entities[0], entities[0]),
            (event_id, entities[0]),
        ],
        top_k=1,
    )
    assert result.candidate_count == result.candidates_scored == 1
    assert result.invalid_candidate_count == 3
    assert len(result.leads) == 1
    with pytest.raises(ValueError, match="top_k"):
        engine.infer(graph, top_k=0)


def test_inference_scores_are_deterministic_and_do_not_mutate_model_or_graph(tmp_path):
    engine = FlowInferenceEngine.from_artifact(_artifact(tmp_path / "artifact"))
    graph = generate_synthetic_flow_cases(cases_per_template=1, seed=317)[0].graph
    graph.ground_truth_labels = {"hidden": "do-not-read"}
    before_graph = copy.deepcopy(graph)
    before_weights = {key: value.detach().clone() for key, value in engine.model.state_dict().items()}
    first = engine.infer(graph)
    second = engine.infer(graph)
    assert first == second
    assert graph == before_graph
    assert all(torch.equal(before_weights[key], engine.model.state_dict()[key]) for key in before_weights)
    # The inference entry point only accepts FlowGraph and does not inspect sidecar labels.
    assert not hasattr(first, "ground_truth_labels")


def test_incompatible_graph_reference_is_rejected_safely(tmp_path):
    engine = FlowInferenceEngine.from_artifact(_artifact(tmp_path / "artifact"))
    with pytest.raises(InferenceInputError, match="case id"):
        engine.infer(FlowGraph(case_id=""))
