"""Deterministic fusion of existing FlowSAGE and LightGBM case suggestions."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.intelligence.flow_inference import CandidateLead
from app.services.intelligence.lead_ranking_dataset import CandidateProvenance
from app.services.intelligence.lead_ranking_inference import ExplainedRankedLead
from app.services.intelligence.lead_review_history import lead_fingerprint

FUSED_LEAD_LABEL = "UNVERIFIED INVESTIGATIVE LEAD"


@dataclass(frozen=True)
class FusionWeights:
    flow_sage: float = 0.5
    lead_ranking: float = 0.5
    score_disagreement_threshold: float = 0.25

    def validate(self) -> None:
        if self.flow_sage < 0.0 or self.lead_ranking < 0.0:
            raise ValueError("fusion model weights must be non-negative")
        if self.flow_sage + self.lead_ranking <= 0.0:
            raise ValueError("at least one fusion model weight must be positive")
        if not 0.0 <= self.score_disagreement_threshold <= 1.0:
            raise ValueError("score disagreement threshold must be in [0, 1]")


@dataclass(frozen=True)
class UnifiedLead:
    lead_fingerprint: str
    source_node_id: str
    target_node_id: str
    source_entity_type: str | None
    target_entity_type: str | None
    fused_score: float
    flow_sage_score: float | None
    lead_ranking_score: float | None
    agreement_status: str
    flow_sage_explanation: str | None
    lead_ranking_explanation: dict | None
    flow_sage_source_event_ids: tuple[str, ...]
    flow_sage_source_evidence_ids: tuple[str, ...]
    lead_ranking_source_event_ids: tuple[str, ...]
    lead_ranking_source_evidence_ids: tuple[str, ...]
    source_event_ids: tuple[str, ...]
    source_evidence_ids: tuple[str, ...]


def _pair(source: str, target: str) -> tuple[str, str]:
    return tuple(sorted((source, target)))


def fuse_model_suggestions(
    *,
    case_id: str,
    flow_sage_leads: tuple[CandidateLead, ...] | list[CandidateLead],
    lead_ranking_leads: tuple[ExplainedRankedLead, ...] | list[ExplainedRankedLead],
    weights: FusionWeights = FusionWeights(),
    top_k: int = 20,
) -> tuple[UnifiedLead, ...]:
    """Merge model outputs on undirected stable node references and rank them.

    Scores are weighted means over the models that emitted a candidate. A model
    configured with zero weight does not contribute candidates to the fused set.
    Ties are resolved by stable endpoint references.
    """
    weights.validate()
    if not case_id:
        raise ValueError("case id must be non-empty")
    if top_k < 1:
        raise ValueError("top_k must be positive")

    rows: dict[tuple[str, str], dict] = {}
    for lead in flow_sage_leads:
        pair = _pair(lead.source.node_id, lead.target.node_id)
        if pair[0] == pair[1]:
            continue
        item = rows.setdefault(pair, {})
        if item.get("flow") is None or lead.relationship_score > item["flow"].relationship_score:
            item["flow"] = lead
    for lead in lead_ranking_leads:
        pair = _pair(lead.left_node_id, lead.right_node_id)
        if pair[0] == pair[1]:
            continue
        item = rows.setdefault(pair, {})
        if item.get("ranker") is None or lead.relevance_score > item["ranker"].relevance_score:
            item["ranker"] = lead

    fused: list[UnifiedLead] = []
    for (source_id, target_id), item in rows.items():
        flow: CandidateLead | None = item.get("flow")
        ranker: ExplainedRankedLead | None = item.get("ranker")
        weighted = []
        if flow is not None and weights.flow_sage > 0.0:
            weighted.append((flow.relationship_score, weights.flow_sage))
        if ranker is not None and weights.lead_ranking > 0.0:
            weighted.append((ranker.relevance_score, weights.lead_ranking))
        if not weighted:
            continue
        total_weight = sum(weight for _, weight in weighted)
        fused_score = sum(score * weight for score, weight in weighted) / total_weight
        if flow is not None and ranker is not None:
            status = (
                "AGREEMENT"
                if abs(flow.relationship_score - ranker.relevance_score)
                <= weights.score_disagreement_threshold
                else "SCORE_DISAGREEMENT"
            )
        elif flow is not None:
            status = "FLOW_SAGE_ONLY"
        else:
            status = "LEAD_RANKER_ONLY"

        flow_events = flow.evidence_provenance.source_event_ids if flow else ()
        flow_evidence = flow.evidence_provenance.source_evidence_ids if flow else ()
        rank_events = ranker.provenance.source_event_ids if ranker else ()
        rank_evidence = ranker.provenance.source_evidence_ids if ranker else ()
        types_by_node: dict[str, str | None] = {}
        if flow is not None:
            types_by_node[flow.source.node_id] = flow.source.entity_type
            types_by_node[flow.target.node_id] = flow.target.entity_type
        if ranker is not None:
            types_by_node.setdefault(ranker.left_node_id, ranker.left_entity_type)
            types_by_node.setdefault(ranker.right_node_id, ranker.right_entity_type)
        fused.append(
            UnifiedLead(
                lead_fingerprint=lead_fingerprint(case_id, source_id, target_id),
                source_node_id=source_id,
                target_node_id=target_id,
                source_entity_type=types_by_node.get(source_id),
                target_entity_type=types_by_node.get(target_id),
                fused_score=fused_score,
                flow_sage_score=flow.relationship_score if flow else None,
                lead_ranking_score=ranker.relevance_score if ranker else None,
                agreement_status=status,
                flow_sage_explanation=flow.explanation if flow else None,
                lead_ranking_explanation=ranker.explanation if ranker else None,
                flow_sage_source_event_ids=tuple(sorted(set(flow_events))),
                flow_sage_source_evidence_ids=tuple(sorted(set(flow_evidence))),
                lead_ranking_source_event_ids=tuple(sorted(set(rank_events))),
                lead_ranking_source_evidence_ids=tuple(sorted(set(rank_evidence))),
                source_event_ids=tuple(sorted(set(flow_events) | set(rank_events))),
                source_evidence_ids=tuple(sorted(set(flow_evidence) | set(rank_evidence))),
            )
        )
    fused.sort(key=lambda item: (-item.fused_score, item.source_node_id, item.target_node_id))
    return tuple(fused[:top_k])
