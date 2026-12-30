import json
from dataclasses import fields, replace

import pytest

from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.lead_ranking_dataset import (
    CandidateProvenance,
    LeadRankingCandidate,
    build_lead_ranking_dataset,
)
from app.services.intelligence.lead_ranking_features import (
    FEATURE_DIM,
    FEATURE_SCHEMA_VERSION,
    NUMERIC_FIELDS,
    CandidateFeatureVector,
    feature_schema,
)
from app.services.intelligence.lead_ranking_model import (
    METADATA_FILENAME,
    MODEL_FILENAME,
    MODEL_VERSION,
    CandidateScoringInput,
    LeadRankerModel,
    ModelCompatibilityError,
    RankingResult,
    train_lead_ranker,
)


def _dataset(seed=777):
    cases = generate_synthetic_flow_cases(cases_per_template=1, seed=seed)
    return cases, build_lead_ranking_dataset(cases, seed=seed)


def _train(tmp_path, name="artifact", *, seed=88):
    _, dataset = _dataset()
    return train_lead_ranker(
        dataset,
        tmp_path / name,
        seed=seed,
        max_rounds=20,
        early_stopping_rounds=4,
        learning_rate=0.05,
        max_depth=3,
        num_leaves=5,
        min_data_in_leaf=2,
        lambda_l2=2.0,
    )


def _scoring_input(row: LeadRankingCandidate) -> CandidateScoringInput:
    return CandidateScoringInput(
        row.left_node_id,
        row.right_node_id,
        row.features,
        row.provenance,
    )


def test_model_trains_predicts_probabilities_and_ranks_bounded_candidates(tmp_path):
    trained = _train(tmp_path)
    _, dataset = _dataset()
    candidates = [_scoring_input(row) for row in dataset.splits["validation"]]
    result = trained.model.rank_candidates(candidates, top_k=2)

    assert trained.metadata["model_version"] == MODEL_VERSION
    assert trained.metadata["feature_schema_version"] == FEATURE_SCHEMA_VERSION
    assert trained.best_iteration >= 1
    assert trained.validation_binary_logloss >= 0.0
    assert result.candidates_scored == len(candidates)
    assert len(result.leads) == min(2, len(candidates))
    assert all(0.0 <= lead.relevance_score <= 1.0 for lead in result.leads)
    assert [lead.relevance_score for lead in result.leads] == sorted(
        (lead.relevance_score for lead in result.leads), reverse=True
    )


def test_deterministic_training_and_artifact_load_predictions_match(tmp_path):
    first = _train(tmp_path, "first", seed=901)
    second = _train(tmp_path, "second", seed=901)
    _, dataset = _dataset()
    candidates = [_scoring_input(row) for row in dataset.splits["validation"]]
    first_scores = first.model.predict_features(row.features for row in candidates)
    second_scores = second.model.predict_features(row.features for row in candidates)
    assert first_scores == second_scores

    loaded = LeadRankerModel.from_artifact(tmp_path / "first")
    import hashlib
    assert loaded.artifact_sha256 == hashlib.sha256(
        (tmp_path / "first" / MODEL_FILENAME).read_bytes()
    ).hexdigest()
    assert loaded.metadata == first.metadata
    assert loaded.predict_features(row.features for row in candidates) == first_scores
    assert (tmp_path / "first" / MODEL_FILENAME).is_file()
    assert (tmp_path / "first" / METADATA_FILENAME).is_file()


def test_artifact_schema_and_input_dimension_mismatches_are_rejected(tmp_path):
    trained = _train(tmp_path)
    metadata_path = tmp_path / "artifact" / METADATA_FILENAME
    original = json.loads(metadata_path.read_text(encoding="utf-8"))

    bad_schema = dict(original, feature_schema_version="unknown-ranking-schema")
    metadata_path.write_text(json.dumps(bad_schema), encoding="utf-8")
    with pytest.raises(ModelCompatibilityError, match="feature_schema_version"):
        LeadRankerModel.from_artifact(tmp_path / "artifact")

    bad_dimension = dict(original, input_dimension=original["input_dimension"] + 1)
    metadata_path.write_text(json.dumps(bad_dimension), encoding="utf-8")
    with pytest.raises(ModelCompatibilityError, match="input_dimension"):
        LeadRankerModel.from_artifact(tmp_path / "artifact")
    assert trained.metadata["input_dimension"] > FEATURE_DIM


def test_artifact_weight_digest_detects_corruption(tmp_path):
    _train(tmp_path)
    model_path = tmp_path / "artifact" / MODEL_FILENAME
    model_path.write_text(model_path.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")
    with pytest.raises(ModelCompatibilityError, match="SHA-256"):
        LeadRankerModel.from_artifact(tmp_path / "artifact")


def test_empty_invalid_and_oversized_candidate_inputs_are_handled(tmp_path):
    model = _train(tmp_path).model
    empty = model.rank_candidates([])
    assert empty.candidates_received == 0
    assert empty.candidates_scored == 0
    assert empty.leads == ()

    bad_features = CandidateFeatureVector(
        values=(0.0,) * FEATURE_DIM,
        missing_mask=(0.0,) * (len(NUMERIC_FIELDS) - 1),
    )
    invalid = CandidateScoringInput(
        "entity:left", "entity:right", bad_features, CandidateProvenance((), ())
    )
    invalid_result = model.rank_candidates([invalid])
    assert invalid_result.invalid_candidate_count == 1
    assert invalid_result.candidates_scored == 0

    _, dataset = _dataset()
    valid = _scoring_input(dataset.splits["validation"][0])
    bounded = model.rank_candidates([valid, valid, valid], max_candidates=2, top_k=1)
    assert bounded.candidates_received == 2
    assert bounded.candidates_scored == 2
    assert bounded.candidate_set_truncated is True
    assert len(bounded.leads) == 1
    with pytest.raises(ValueError, match="top_k"):
        model.rank_candidates([valid], top_k=0)


def test_training_reads_train_and_validation_but_never_test(tmp_path):
    _, dataset = _dataset(seed=908)

    class NoTestReadSplits(dict):
        def __getitem__(self, key):
            if key == "test":
                raise AssertionError("held-out test split was accessed during training")
            return super().__getitem__(key)

    guarded = replace(dataset, splits=NoTestReadSplits(dataset.splits))
    trained = train_lead_ranker(
        guarded,
        tmp_path / "no-test-access",
        seed=19,
        max_rounds=8,
        early_stopping_rounds=2,
        num_leaves=5,
        max_depth=3,
    )
    assert trained.metadata["training_configuration"]["test_split_used"] is False


def test_scoring_input_excludes_labels_and_preserves_provenance_without_graph_mutation(tmp_path):
    cases, dataset = _dataset(seed=991)
    source_graph = cases[0].graph
    before = (
        dict(source_graph.nodes),
        list(source_graph.edges),
    )
    row = next(
        candidate
        for split_rows in dataset.splits.values()
        for candidate in split_rows
        if candidate.provenance.source_event_ids and candidate.provenance.source_evidence_ids
    )
    scoring_input = _scoring_input(row)
    assert {field.name for field in fields(CandidateScoringInput)} == {
        "left_node_id",
        "right_node_id",
        "features",
        "provenance",
    }
    result = _train(tmp_path).model.rank_candidates([scoring_input])
    assert result.leads[0].provenance == row.provenance
    assert (source_graph.nodes, source_graph.edges) == before


def test_dataset_schema_mismatch_is_rejected_before_training(tmp_path):
    _, dataset = _dataset(seed=1201)
    bad_schema = dict(feature_schema(), version="other-version")
    bad_dataset = replace(
        dataset,
        feature_schema_version="other-version",
        feature_schema=bad_schema,
    )
    with pytest.raises(ModelCompatibilityError, match="dataset feature schema version"):
        train_lead_ranker(bad_dataset, tmp_path / "bad-dataset")
