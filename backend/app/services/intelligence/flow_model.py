"""Native PyTorch typed GraphSAGE and candidate pair scorer.

This module intentionally does not depend on PyTorch Geometric. Each typed,
directed neighborhood gets its own mean aggregator and learned transform.
"""

from __future__ import annotations

from dataclasses import dataclass

import torch
from torch import Tensor, nn
from torch.nn import functional as F

from app.services.intelligence.flow_features import (
    EDGE_FEATURE_DIM,
    EDGE_TYPES,
    FEATURE_DIM,
    NUMERIC_FIELDS,
    encode_edges,
    encode_graph,
    feature_schema,
)
from app.services.intelligence.flow_graph import FlowGraph

MODEL_VERSION = "aegis-flow-sage-v1"


@dataclass(frozen=True)
class FlowGraphTensor:
    node_ids: tuple[str, ...]
    node_features: Tensor
    edge_index: Tensor
    edge_types: Tensor
    edge_features: Tensor


def graph_to_tensor(graph: FlowGraph, *, device: str | torch.device = "cpu") -> FlowGraphTensor:
    """Convert one M1.1 graph into a deterministic, identifier-free tensor view."""
    node_ids = tuple(sorted(graph.nodes))
    node_index = {node_id: index for index, node_id in enumerate(node_ids)}
    encoded_nodes = encode_graph(graph)
    node_features = [
        (*encoded_nodes[node_id].values, *encoded_nodes[node_id].missing_mask) for node_id in node_ids
    ]

    edge_pairs: list[tuple[int, int]] = []
    relation_ids: list[int] = []
    edge_rows: list[tuple[float, ...]] = []
    typed_edge_features = encode_edges(graph)
    relation_lookup = {name: index for index, name in enumerate(EDGE_TYPES)}
    relation_count = len(EDGE_TYPES)
    for edge, feature_row in zip(graph.edges, typed_edge_features, strict=True):
        if edge.source not in node_index or edge.target not in node_index:
            continue
        relation = relation_lookup.get(edge.edge_type, relation_lookup["OTHER"])
        source, target = node_index[edge.source], node_index[edge.target]
        edge_pairs.extend(((source, target), (target, source)))
        relation_ids.extend((relation, relation + relation_count))
        edge_rows.extend((feature_row, feature_row))

    x = torch.tensor(node_features, dtype=torch.float32, device=device)
    if edge_pairs:
        edge_index = torch.tensor(edge_pairs, dtype=torch.long, device=device).t().contiguous()
        edge_types = torch.tensor(relation_ids, dtype=torch.long, device=device)
        edge_features = torch.tensor(edge_rows, dtype=torch.float32, device=device)
    else:
        edge_index = torch.empty((2, 0), dtype=torch.long, device=device)
        edge_types = torch.empty((0,), dtype=torch.long, device=device)
        edge_features = torch.empty((0, EDGE_FEATURE_DIM), dtype=torch.float32, device=device)
    return FlowGraphTensor(node_ids, x, edge_index, edge_types, edge_features)


class TypedMeanSAGEConv(nn.Module):
    """GraphSAGE layer with a self path and per-relation mean neighborhood paths."""

    def __init__(self, in_channels: int, out_channels: int, *, edge_channels: int, relation_count: int):
        super().__init__()
        self.self_linear = nn.Linear(in_channels, out_channels)
        self.relation_linears = nn.ModuleList(
            nn.Linear(in_channels + edge_channels, out_channels) for _ in range(relation_count)
        )
        self.relation_count = relation_count

    def forward(self, x: Tensor, edge_index: Tensor, edge_types: Tensor, edge_features: Tensor) -> Tensor:
        result = self.self_linear(x)
        if edge_index.numel() == 0:
            return result

        source_nodes, target_nodes = edge_index[0], edge_index[1]
        for relation_id, relation_linear in enumerate(self.relation_linears):
            selected = edge_types == relation_id
            if not torch.any(selected):
                continue
            sources = source_nodes[selected]
            targets = target_nodes[selected]
            relation_inputs = torch.cat((x[sources], edge_features[selected]), dim=-1)
            messages = relation_linear(relation_inputs)
            aggregate = torch.zeros_like(result)
            aggregate.index_add_(0, targets, messages)
            degree = torch.zeros((x.shape[0], 1), dtype=x.dtype, device=x.device)
            degree.index_add_(0, targets, torch.ones((targets.shape[0], 1), dtype=x.dtype, device=x.device))
            result = result + aggregate / degree.clamp_min(1.0)
        return result


class FlowSAGEEncoder(nn.Module):
    """Two GraphSAGE layers using mean aggregation and typed directed edges."""

    def __init__(
        self,
        input_dim: int = FEATURE_DIM + len(NUMERIC_FIELDS),
        hidden_dim: int = 64,
        embedding_dim: int = 32,
        edge_dim: int = EDGE_FEATURE_DIM,
        relation_count: int = len(EDGE_TYPES) * 2,
        dropout: float = 0.1,
    ):
        super().__init__()
        if not 0.0 <= dropout < 1.0:
            raise ValueError("dropout must be in [0, 1)")
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.embedding_dim = embedding_dim
        self.edge_dim = edge_dim
        self.relation_count = relation_count
        self.dropout_probability = dropout
        self.conv1 = TypedMeanSAGEConv(
            input_dim, hidden_dim, edge_channels=edge_dim, relation_count=relation_count
        )
        self.conv2 = TypedMeanSAGEConv(
            hidden_dim, embedding_dim, edge_channels=edge_dim, relation_count=relation_count
        )
        self.dropout = nn.Dropout(dropout)

    def forward(self, graph: FlowGraphTensor) -> Tensor:
        hidden = F.relu(
            self.conv1(graph.node_features, graph.edge_index, graph.edge_types, graph.edge_features)
        )
        hidden = self.dropout(hidden)
        return F.relu(
            self.conv2(hidden, graph.edge_index, graph.edge_types, graph.edge_features)
        )


class PairScorer(nn.Module):
    """MLP relationship scorer over two embeddings and their comparison terms."""

    def __init__(self, embedding_dim: int = 32, hidden_dim: int | None = None, dropout: float = 0.1):
        super().__init__()
        hidden_dim = hidden_dim or embedding_dim * 2
        self.embedding_dim = embedding_dim
        self.network = nn.Sequential(
            nn.Linear(embedding_dim * 4, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, 1),
        )

    def forward(self, embeddings: Tensor, pairs: Tensor) -> Tensor:
        if pairs.ndim != 2 or pairs.shape[1] != 2:
            raise ValueError("pairs must have shape [pair_count, 2]")
        left, right = embeddings[pairs[:, 0]], embeddings[pairs[:, 1]]
        pair_features = torch.cat((left, right, torch.abs(left - right), left * right), dim=-1)
        return torch.sigmoid(self.network(pair_features)).squeeze(-1)


class FlowSAGEModel(nn.Module):
    def __init__(
        self,
        *,
        input_dim: int = FEATURE_DIM + len(NUMERIC_FIELDS),
        hidden_dim: int = 64,
        embedding_dim: int = 32,
        edge_dim: int = EDGE_FEATURE_DIM,
        relation_count: int = len(EDGE_TYPES) * 2,
        dropout: float = 0.1,
    ):
        super().__init__()
        self.encoder = FlowSAGEEncoder(
            input_dim=input_dim,
            hidden_dim=hidden_dim,
            embedding_dim=embedding_dim,
            edge_dim=edge_dim,
            relation_count=relation_count,
            dropout=dropout,
        )
        self.pair_scorer = PairScorer(embedding_dim=embedding_dim, dropout=dropout)

    def score_pairs(self, graph: FlowGraphTensor, pairs: Tensor) -> Tensor:
        return self.pair_scorer(self.encoder(graph), pairs)


def model_configuration(
    *, hidden_dim: int, embedding_dim: int, dropout: float
) -> dict:
    schema = feature_schema()
    return {
        "model_version": MODEL_VERSION,
        "feature_schema_version": schema["version"],
        "input_dim": FEATURE_DIM + len(NUMERIC_FIELDS),
        "feature_value_dim": FEATURE_DIM,
        "missing_mask_dim": len(NUMERIC_FIELDS),
        "edge_dim": EDGE_FEATURE_DIM,
        "relation_count": len(EDGE_TYPES) * 2,
        "hidden_dim": hidden_dim,
        "embedding_dim": embedding_dim,
        "dropout": dropout,
    }
