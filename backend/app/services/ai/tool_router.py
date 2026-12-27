"""Investigation Tool Router: maps intents strictly to existing Phase 5-7 services."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.apci import (
    AuvEvaluation,
    ClaimAssumption,
    ClaimCounterEvidence,
    InvestigationClaim,
)
from app.models.evidence import EvidenceRecord
from app.models.intelligence import (
    IntelCorrelation,
    IntelEntity,
    IntelEntityRelationship,
    IntelGuidanceItem,
    IntelIdentityWindow,
    IntelPattern,
)
from app.models.parsing import CoverageManifest, DuplicateCandidate, NormalizedEvent
from app.services.intelligence.graph import build_evidence_graph


@dataclass
class ToolBundle:
    tools_executed: list[str] = field(default_factory=list)
    entities: list[IntelEntity] = field(default_factory=list)
    relationships: list[IntelEntityRelationship] = field(default_factory=list)
    identity_windows: list[IntelIdentityWindow] = field(default_factory=list)
    correlations: list[IntelCorrelation] = field(default_factory=list)
    patterns: list[IntelPattern] = field(default_factory=list)
    guidance: list[IntelGuidanceItem] = field(default_factory=list)
    financial_events: list[NormalizedEvent] = field(default_factory=list)
    duplicates: list[DuplicateCandidate] = field(default_factory=list)
    coverage_manifests: list[CoverageManifest] = field(default_factory=list)
    claims: list[InvestigationClaim] = field(default_factory=list)
    assumptions: list[ClaimAssumption] = field(default_factory=list)
    counter_evidence: list[ClaimCounterEvidence] = field(default_factory=list)
    auv_items: list[AuvEvaluation] = field(default_factory=list)
    graph_summary: dict | None = None
    evidence_map: dict[str, EvidenceRecord] = field(default_factory=dict)


def route_investigation_tools(
    db: Session,
    case_id: uuid.UUID,
    intents: list[str],
) -> ToolBundle:
    """Execute read-only deterministic queries against Phase 4-7 tables for this case only."""
    bundle = ToolBundle()

    # Load case evidence metadata for provenance lookup (no filesystem paths exposed)
    ev_rows = db.execute(select(EvidenceRecord).where(EvidenceRecord.case_id == case_id)).scalars().all()
    bundle.evidence_map = {str(e.id): e for e in ev_rows}

    intent_set = set(intents)

    if intent_set & {"ENTITY_LOOKUP", "GRAPH_EXPLORATION", "GENERAL_CASE_SUMMARY", "IDENTITY_HISTORY"}:
        bundle.tools_executed.append("EntityResolutionStore")
        bundle.entities = (
            db.execute(select(IntelEntity).where(IntelEntity.case_id == case_id)).scalars().all()
        )
        bundle.relationships = (
            db.execute(select(IntelEntityRelationship).where(IntelEntityRelationship.case_id == case_id))
            .scalars()
            .all()
        )

    if intent_set & {"IDENTITY_HISTORY", "ENTITY_LOOKUP", "GENERAL_CASE_SUMMARY"}:
        bundle.tools_executed.append("IdentityLifecycleLedger")
        bundle.identity_windows = (
            db.execute(select(IntelIdentityWindow).where(IntelIdentityWindow.case_id == case_id))
            .scalars()
            .all()
        )

    if intent_set & {"CORRELATION_ANALYSIS", "IP_ATTRIBUTION", "GENERAL_CASE_SUMMARY"}:
        bundle.tools_executed.append("CrossRecordCorrelation")
        bundle.correlations = (
            db.execute(select(IntelCorrelation).where(IntelCorrelation.case_id == case_id))
            .scalars()
            .all()
        )

    if intent_set & {"FINANCIAL_ANALYSIS", "PATTERN_ANALYSIS", "GENERAL_CASE_SUMMARY"}:
        bundle.tools_executed.append("NormalizedFinancialRecords")
        bundle.financial_events = (
            db.execute(
                select(NormalizedEvent).where(
                    NormalizedEvent.case_id == case_id,
                    NormalizedEvent.record_type.in_(["BANK", "UPI"]),
                )
            )
            .scalars()
            .all()
        )
        bundle.duplicates = (
            db.execute(select(DuplicateCandidate).where(DuplicateCandidate.case_id == case_id))
            .scalars()
            .all()
        )

    if intent_set & {"PATTERN_ANALYSIS", "FINANCIAL_ANALYSIS", "COUNTER_EVIDENCE", "GENERAL_CASE_SUMMARY"}:
        bundle.tools_executed.append("PatternDetection")
        bundle.patterns = (
            db.execute(select(IntelPattern).where(IntelPattern.case_id == case_id)).scalars().all()
        )

    if intent_set & {"EVIDENCE_COVERAGE", "GENERAL_CASE_SUMMARY", "CORRELATION_ANALYSIS"}:
        bundle.tools_executed.append("CoverageManifest")
        bundle.coverage_manifests = (
            db.execute(select(CoverageManifest).where(CoverageManifest.case_id == case_id))
            .scalars()
            .all()
        )

    if intent_set & {"INVESTIGATION_GUIDANCE", "AUV_PRIORITISATION", "EVIDENCE_COVERAGE", "GENERAL_CASE_SUMMARY"}:
        bundle.tools_executed.append("InvestigationGuidance")
        bundle.guidance = (
            db.execute(select(IntelGuidanceItem).where(IntelGuidanceItem.case_id == case_id))
            .scalars()
            .all()
        )

    if intent_set & {
        "CLAIM_REVIEW",
        "ASSUMPTION_REVIEW",
        "COUNTER_EVIDENCE",
        "IP_ATTRIBUTION",
        "IDENTITY_HISTORY",
        "EVIDENCE_COVERAGE",
        "FINANCIAL_ANALYSIS",
        "CORRELATION_ANALYSIS",
        "GENERAL_CASE_SUMMARY",
    }:
        bundle.tools_executed.append("APCIClaimStore")
        bundle.claims = (
            db.execute(
                select(InvestigationClaim)
                .where(InvestigationClaim.case_id == case_id)
                .order_by(desc(InvestigationClaim.created_at))
            )
            .scalars()
            .all()
        )
        bundle.assumptions = (
            db.execute(select(ClaimAssumption).where(ClaimAssumption.case_id == case_id))
            .scalars()
            .all()
        )
        bundle.counter_evidence = (
            db.execute(
                select(ClaimCounterEvidence)
                .join(InvestigationClaim, InvestigationClaim.id == ClaimCounterEvidence.claim_id)
                .where(InvestigationClaim.case_id == case_id)
            )
            .scalars()
            .all()
        )

    if intent_set & {"AUV_PRIORITISATION", "EVIDENCE_COVERAGE", "INVESTIGATION_GUIDANCE", "GENERAL_CASE_SUMMARY"}:
        bundle.tools_executed.append("AUVPrioritisation")
        bundle.auv_items = (
            db.execute(
                select(AuvEvaluation)
                .where(AuvEvaluation.case_id == case_id)
                .order_by(desc(AuvEvaluation.auv_score))
            )
            .scalars()
            .all()
        )

    if "GRAPH_EXPLORATION" in intent_set:
        bundle.tools_executed.append("EvidenceGraph")
        bundle.graph_summary = build_evidence_graph(db, case_id)

    return bundle
