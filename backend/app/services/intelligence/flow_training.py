"""Offline CPU training and state-dictionary artifact handling for FlowSAGE."""

from __future__ import annotations

import json
import hashlib
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
from torch import Tensor, nn

from app.seed.operation_nila import SyntheticFlowCase
from app.services.intelligence.flow_dataset import PairExample, generate_pair_examples, split_cases_by_template
from app.services.intelligence.flow_features import FEATURE_SCHEMA_VERSION
from app.services.intelligence.flow_model import (
    MODEL_VERSION,
    FlowGraphTensor,
    FlowSAGEModel,
    graph_to_tensor,
)


@dataclass(frozen=True)
class TrainingResult:
    model: FlowSAGEModel
    metadata: dict[str, Any]
    best_validation_loss: float
    best_epoch: int


def seed_training(seed: int) -> None:
    """Seed Python and CPU Torch RNGs for repeatable initialization and dropout."""
    random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)


def _sample_training_pairs(
    examples: list[PairExample], *, rng: random.Random, negative_ratio: float
) -> list[PairExample]:
    positive = [item for item in examples if item.label == 1]
    negative = [item for item in examples if item.label == 0]
    if not positive or not negative:
        return positive + negative
    hard = [item for item in negative if item.is_hard_negative]
    ordinary = [item for item in negative if not item.is_hard_negative]
    rng.shuffle(hard)
    rng.shuffle(ordinary)
    target = min(len(negative), max(1, round(len(positive) * negative_ratio)))
    selected = (hard + ordinary)[:target]
    return positive + selected


def _pair_tensors(
    examples: list[PairExample], graph_tensor: FlowGraphTensor
) -> tuple[Tensor, Tensor]:
    indices = {node_id: index for index, node_id in enumerate(graph_tensor.node_ids)}
    valid = [
        example
        for example in examples
        if example.left_node_id in indices and example.right_node_id in indices
    ]
    if not valid:
        return (
            torch.empty((0, 2), dtype=torch.long),
            torch.empty((0,), dtype=torch.float32),
        )
    pairs = torch.tensor(
        [(indices[row.left_node_id], indices[row.right_node_id]) for row in valid],
        dtype=torch.long,
        device=graph_tensor.node_features.device,
    )
    labels = torch.tensor(
        [row.label for row in valid],
        dtype=torch.float32,
        device=graph_tensor.node_features.device,
    )
    return pairs, labels


def _evaluate(
    model: FlowSAGEModel,
    cases: list[SyntheticFlowCase],
    graph_tensors: dict[str, FlowGraphTensor],
) -> float:
    model.eval()
    losses: list[tuple[Tensor, int]] = []
    criterion = nn.BCELoss(reduction="sum")
    with torch.no_grad():
        for case in cases:
            graph_tensor = graph_tensors[case.case_id]
            pairs, labels = _pair_tensors(generate_pair_examples(case), graph_tensor)
            if labels.numel() == 0:
                continue
            probabilities = model.score_pairs(graph_tensor, pairs)
            losses.append((criterion(probabilities, labels), int(labels.numel())))
    total = sum(float(loss.item()) for loss, _ in losses)
    count = sum(size for _, size in losses)
    if count == 0:
        raise ValueError("validation split contains no labeled pairs")
    return total / count


def save_model_artifact(
    model: FlowSAGEModel,
    artifact_directory: str | Path,
    *,
    seed: int,
    training_configuration: dict[str, Any],
) -> dict[str, Any]:
    """Save only weights and non-sensitive, versioned configuration metadata."""
    directory = Path(artifact_directory)
    directory.mkdir(parents=True, exist_ok=True)
    weights_path = directory / "flow_sage_state.pt"
    metadata_path = directory / "flow_sage_metadata.json"
    torch.save(model.state_dict(), weights_path)
    digest = hashlib.sha256()
    with weights_path.open("rb") as weights_file:
        for block in iter(lambda: weights_file.read(1024 * 1024), b""):
            digest.update(block)
    metadata = {
        "model_version": MODEL_VERSION,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "input_dimension": model.encoder.input_dim,
        "hidden_dimension": model.encoder.hidden_dim,
        "embedding_dimension": model.encoder.embedding_dim,
        "edge_feature_dimension": model.encoder.edge_dim,
        "typed_directional_relation_count": model.encoder.relation_count,
        "seed": seed,
        "training_configuration": training_configuration,
        "weights_file": weights_path.name,
        "artifact_sha256": digest.hexdigest(),
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metadata


def load_model_artifact(artifact_directory: str | Path) -> tuple[FlowSAGEModel, dict[str, Any]]:
    directory = Path(artifact_directory)
    metadata = json.loads((directory / "flow_sage_metadata.json").read_text(encoding="utf-8"))
    if metadata.get("model_version") != MODEL_VERSION:
        raise ValueError("unsupported FlowSAGE model version")
    if metadata.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
        raise ValueError("model feature schema does not match this code version")
    if metadata.get("artifact_sha256") is not None:
        digest = hashlib.sha256()
        with (directory / metadata["weights_file"]).open("rb") as weights_file:
            for block in iter(lambda: weights_file.read(1024 * 1024), b""):
                digest.update(block)
        if metadata["artifact_sha256"] != digest.hexdigest():
            raise ValueError("FlowSAGE artifact SHA-256 integrity check failed")
    config = metadata["training_configuration"]
    model = FlowSAGEModel(
        input_dim=metadata["input_dimension"],
        hidden_dim=metadata["hidden_dimension"],
        embedding_dim=metadata["embedding_dimension"],
        edge_dim=metadata["edge_feature_dimension"],
        relation_count=metadata["typed_directional_relation_count"],
        dropout=float(config["dropout"]),
    )
    state = torch.load(directory / metadata["weights_file"], map_location="cpu", weights_only=True)
    model.load_state_dict(state)
    model.eval()
    return model, metadata


def train_flow_model(
    cases: list[SyntheticFlowCase],
    artifact_directory: str | Path,
    *,
    seed: int = 2026,
    hidden_dim: int = 64,
    embedding_dim: int = 32,
    dropout: float = 0.1,
    learning_rate: float = 0.003,
    weight_decay: float = 1e-4,
    negative_ratio: float = 1.0,
    max_epochs: int = 50,
    patience: int = 8,
) -> TrainingResult:
    """Train on train cases, select by validation loss, and leave test untouched."""
    if max_epochs < 1 or patience < 1:
        raise ValueError("max_epochs and patience must be positive")
    if negative_ratio <= 0:
        raise ValueError("negative_ratio must be positive")
    seed_training(seed)
    splits = split_cases_by_template(cases, seed=seed)
    train_cases = splits["train"]
    validation_cases = splits["validation"]
    # Deliberately do not inspect, tensorize, or generate pairs for splits["test"].
    graph_tensors = {
        case.case_id: graph_to_tensor(case.graph, device="cpu")
        for case in train_cases + validation_cases
    }
    model = FlowSAGEModel(
        hidden_dim=hidden_dim,
        embedding_dim=embedding_dim,
        dropout=dropout,
    ).cpu()
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate, weight_decay=weight_decay)
    criterion = nn.BCELoss()
    rng = random.Random(seed)
    best_loss = float("inf")
    best_epoch = 0
    best_state: dict[str, Tensor] | None = None
    epochs_without_improvement = 0

    for epoch in range(1, max_epochs + 1):
        model.train()
        epoch_cases = list(train_cases)
        rng.shuffle(epoch_cases)
        for case in epoch_cases:
            graph_tensor = graph_tensors[case.case_id]
            examples = _sample_training_pairs(
                generate_pair_examples(case), rng=rng, negative_ratio=negative_ratio
            )
            pairs, labels = _pair_tensors(examples, graph_tensor)
            if labels.numel() == 0:
                continue
            optimizer.zero_grad(set_to_none=True)
            probabilities = model.score_pairs(graph_tensor, pairs)
            loss = criterion(probabilities, labels)
            loss.backward()
            optimizer.step()

        validation_loss = _evaluate(model, validation_cases, graph_tensors)
        if validation_loss < best_loss:
            best_loss = validation_loss
            best_epoch = epoch
            best_state = {name: value.detach().cpu().clone() for name, value in model.state_dict().items()}
            epochs_without_improvement = 0
        else:
            epochs_without_improvement += 1
            if epochs_without_improvement >= patience:
                break

    if best_state is None:
        raise RuntimeError("training did not produce a validation-selected model")
    model.load_state_dict(best_state)
    training_configuration = {
        "hidden_dim": hidden_dim,
        "embedding_dim": embedding_dim,
        "dropout": dropout,
        "learning_rate": learning_rate,
        "weight_decay": weight_decay,
        "negative_ratio": negative_ratio,
        "max_epochs": max_epochs,
        "patience": patience,
        "epochs_run": epoch,
        "best_epoch": best_epoch,
        "validation_loss": best_loss,
        "validation_selection_metric": "binary_cross_entropy",
        "split_group": "template_name",
        "test_split_used": False,
    }
    metadata = save_model_artifact(
        model,
        artifact_directory,
        seed=seed,
        training_configuration=training_configuration,
    )
    return TrainingResult(model, metadata, best_loss, best_epoch)
