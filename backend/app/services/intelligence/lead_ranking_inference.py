"""Read-only, provenance-preserving inference for investigator lead ranking."""

from __future__ import annotations

import hashlib
import json
import numpy as np
from dataclasses import asdict, dataclass
from itertools import combinations
from pathlib import Path
from typing import Iterator

from app.services.intelligence.flow_graph import FlowGraph
from app.services.intelligence.lead_ranking_dataset import CandidateProvenance
from app.services.intelligence.lead_ranking_evaluation import explain_candidate
from app.services.intelligence.lead_ranking_features import (
    CandidateGraphIndex,
    build_candidate_graph_index,
    encode_candidate_features,
)
from app.services.intelligence.lead_review_history import lead_fingerprint
from app.services.intelligence.lead_ranking_model import (
    DEFAULT_MAX_CANDIDATES,
    MAX_TOP_K,
    CandidateScoringInput,
    LeadRankerModel,
    ModelCompatibilityError,
    RankingResult,
)

LEAD_LABEL = "UNVERIFIED INVESTIGATIVE LEAD"
DEFAULT_TOP_K = 20
API_MAX_TOP_K = 50


class LeadRankingInferenceError(ValueError):
    """Raised when a case graph cannot be safely scored."""


@dataclass(frozen=True)
class ExplainedRankedLead:
    lead_fingerprint: str
    left_node_id: str
    right_node_id: str
    left_entity_type: str | None
    right_entity_type: str | None
    relevance_score: float
    provenance: CandidateProvenance
    explanation: dict


@dataclass(frozen=True)
class LeadRankingInferenceResult:
    case_id: str
    model_version: str
    model_artifact_sha256: str
    feature_schema_version: str
    graph_snapshot_ref: str
    ranking: RankingResult
    leads: tuple[ExplainedRankedLead, ...]
    feature_distribution: dict | None = None


def _snapshot_reference(graph: FlowGraph) -> str:
    payload = {
        "case_id": graph.case_id,
        "nodes": [asdict(graph.nodes[key]) for key in sorted(graph.nodes)],
        "edges": [
            asdict(edge)
            for edge in sorted(
                graph.edges,
                key=lambda item: (item.source, item.target, item.edge_type, item.source_event_ids),
            )
        ],
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return f"sha256:{hashlib.sha256(encoded).hexdigest()}"


def _candidate_provenance(
    graph: FlowGraph,
    left: str,
    right: str,
    *,
    graph_index: CandidateGraphIndex | None = None,
) -> CandidateProvenance:
    graph_index = graph_index or build_candidate_graph_index(graph)
    endpoint_ids = {left, right}
    related_nodes = set(endpoint_ids)
    event_ids: set[str] = set()
    evidence_ids: set[str] = set()
    incident = (*graph_index.incident_edges[left], *graph_index.incident_edges[right])
    for edge in incident:
        other = edge.target if edge.source in endpoint_ids else edge.source
        if other in graph.nodes:
            related_nodes.add(other)
        event_ids.update(edge.source_event_ids)
        evidence_ids.update(edge.source_evidence_ids)
    for node_id in related_nodes:
        node = graph.nodes.get(node_id)
        if node is not None:
            event_ids.update(node.source_event_ids)
            evidence_ids.update(node.source_evidence_ids)
    return CandidateProvenance(tuple(sorted(event_ids)), tuple(sorted(evidence_ids)))


def generate_case_candidates(
    graph: FlowGraph,
    *,
    max_candidates: int = DEFAULT_MAX_CANDIDATES,
    graph_index: CandidateGraphIndex | None = None,
) -> Iterator[CandidateScoringInput]:
    """Yield deterministic label-free entity pairs, capped by the ranker."""
    if max_candidates < 1:
        raise ValueError("max_candidates must be positive")
    graph_index = graph_index or build_candidate_graph_index(graph)
    entities = sorted(
        (node_id, node)
        for node_id, node in graph.nodes.items()
        if node.node_kind == "ENTITY" and node.node_id == node_id
    )
    yielded = 0
    for left_item, right_item in combinations(entities, 2):
        left, left_node = left_item
        right, right_node = right_item
        if tuple(sorted((left, right))) in graph_index.existing_entity_relationships:
            continue
        # M2's synthetic supervision includes same-type identity candidates and
        # cross-type flow positives. Keep both candidate classes available.
        del left_node, right_node
        yield CandidateScoringInput(
            left_node_id=left,
            right_node_id=right,
            features=encode_candidate_features(graph, left, right, graph_index=graph_index),
            provenance=_candidate_provenance(graph, left, right, graph_index=graph_index),
        )
        yielded += 1
        if yielded >= max_candidates:
            return


class LeadRankingInferenceEngine:
    """Artifact-backed inference; does not persist scores or review decisions."""

    def __init__(
        self,
        model: LeadRankerModel,
        *,
        max_candidates: int = DEFAULT_MAX_CANDIDATES,
    ):
        if max_candidates < 1:
            raise ValueError("max_candidates must be positive")
        self.model = model
        self.max_candidates = min(max_candidates, DEFAULT_MAX_CANDIDATES)

    @classmethod
    def from_artifact(
        cls,
        artifact_directory: str | Path,
        *,
        max_candidates: int = DEFAULT_MAX_CANDIDATES,
    ) -> "LeadRankingInferenceEngine":
        try:
            return cls(LeadRankerModel.from_artifact(artifact_directory), max_candidates=max_candidates)
        except ModelCompatibilityError:
            raise
        except Exception as exc:
            raise ModelCompatibilityError(f"could not load compatible lead-ranker artifact: {exc}") from exc

    def infer(self, graph: FlowGraph, *, top_k: int = DEFAULT_TOP_K) -> LeadRankingInferenceResult:
        if not 1 <= top_k <= min(MAX_TOP_K, API_MAX_TOP_K):
            raise ValueError(f"top_k must be between 1 and {min(MAX_TOP_K, API_MAX_TOP_K)}")
        if not isinstance(graph.case_id, str) or not graph.case_id:
            raise LeadRankingInferenceError("graph must have a non-empty case id")
        graph_index = build_candidate_graph_index(graph)
        candidates = list(generate_case_candidates(
            graph,
            max_candidates=self.max_candidates + 1,
            graph_index=graph_index,
        ))
        ranking = self.model.rank_candidates(
            candidates,
            top_k=top_k,
            max_candidates=self.max_candidates,
        )
        explained: list[ExplainedRankedLead] = []
        feature_by_pair = {
            (candidate.left_node_id, candidate.right_node_id): candidate.features
            for candidate in candidates[: self.max_candidates]
        }
        for lead in ranking.leads:
            pair = (lead.left_node_id, lead.right_node_id)
            try:
                explanation = explain_candidate(self.model, feature_by_pair[pair], top_n=5)
            except (KeyError, ValueError, RuntimeError) as exc:
                raise LeadRankingInferenceError("candidate explanation could not be aligned to model features") from exc
            explained.append(
                ExplainedRankedLead(
                    lead_fingerprint=lead_fingerprint(graph.case_id, lead.left_node_id, lead.right_node_id),
                    left_node_id=lead.left_node_id,
                    right_node_id=lead.right_node_id,
                    left_entity_type=graph.nodes[lead.left_node_id].entity_type,
                    right_entity_type=graph.nodes[lead.right_node_id].entity_type,
                    relevance_score=lead.relevance_score,
                    provenance=lead.provenance,
                    explanation=explanation,
                )
            )
        return LeadRankingInferenceResult(
            case_id=graph.case_id,
            model_version=self.model.metadata["model_version"],
            model_artifact_sha256=self.model.artifact_sha256,
            feature_schema_version=self.model.metadata["feature_schema_version"],
            graph_snapshot_ref=_snapshot_reference(graph),
            ranking=ranking,
            leads=tuple(explained),
            feature_distribution=_feature_distribution(candidates[: self.max_candidates], self.model.metadata.get("feature_distribution_baseline")),
        )


def _feature_distribution(candidates, baseline: dict | None) -> dict | None:
    if not baseline or not candidates:
        return None
    result = []
    matrix = np.asarray([candidate.features.model_input for candidate in candidates], dtype=float)
    for index, feature in enumerate(baseline.get("features", [])):
        edges = feature.get("edges", [])
        proportions = feature.get("proportions", [])
        if len(proportions) != 10 or len(edges) != 9 or index >= matrix.shape[1]:
            continue
        buckets = np.searchsorted(edges, matrix[:, index], side="right")
        counts = np.bincount(buckets, minlength=10).astype(float)
        result.append({"name": feature.get("name", str(index)),
                       "baseline_proportions": proportions,
                       "proportions": (counts / max(counts.sum(), 1.0)).tolist()})
    return {"features": result} if result else None
