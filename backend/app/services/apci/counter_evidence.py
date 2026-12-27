"""Module F: Counter-Evidence & Alternative Interpretations Collector."""

import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.apci import ClaimCounterEvidence
from app.models.intelligence import (
    IntelCorrelation,
    IntelEntityRelationship,
    IntelIdentityWindow,
    IntelPattern,
)
from app.models.parsing import CoverageManifest, DuplicateCandidate


def collect_counter_evidence_for_claim(
    db: Session,
    case_id: uuid.UUID,
    claim_category: str,
) -> list[dict]:
    """Deterministically gather contradicting or weakening evidence for a claim category."""
    items: list[dict] = []

    if claim_category == "IDENTITY_OWNERSHIP":
        conflicts = (
            db.execute(
                select(IntelIdentityWindow).where(
                    IntelIdentityWindow.case_id == case_id,
                    IntelIdentityWindow.is_reissued_conflict.is_(True),
                )
            )
            .scalars()
            .all()
        )
        if conflicts:
            items.append(
                {
                    "counter_type": "CONFLICTING_VALIDITY_PERIOD",
                    "title": "Reissued mobile number across distinct subscriber validity windows",
                    "description": conflicts[0].conflict_note or "Number was reassigned to a different subscriber.",
                    "severity": "CRITICAL",
                    "source_refs": [str(c.source_event_id) for c in conflicts],
                }
            )

    if claim_category == "TEMPORAL_CORRELATION":
        uncertain = (
            db.execute(
                select(IntelCorrelation).where(
                    IntelCorrelation.case_id == case_id,
                    IntelCorrelation.is_timezone_uncertain.is_(True),
                )
            )
            .scalars()
            .all()
        )
        if uncertain:
            items.append(
                {
                    "counter_type": "TIMEZONE_CONFLICT",
                    "title": "Ambiguous or missing timezone provenance prevents reliable sequencing",
                    "description": uncertain[0].explanation,
                    "severity": "CRITICAL",
                    "source_refs": uncertain[0].source_event_ids,
                }
            )

    if claim_category == "CGNAT_ATTRIBUTION":
        cgnat = (
            db.execute(
                select(IntelCorrelation).where(
                    IntelCorrelation.case_id == case_id,
                    IntelCorrelation.correlation_type == "SHARED_IP_CGNAT",
                    IntelCorrelation.attribution_grade != "GRADE_A_EXACT",
                )
            )
            .scalars()
            .all()
        )
        if cgnat:
            items.append(
                {
                    "counter_type": "MISSING_SOURCE_PORT",
                    "title": "Shared CGNAT public IP without source-port mapping",
                    "description": cgnat[0].limitations or "Multiple subscribers share the same public IP.",
                    "severity": "CRITICAL",
                    "source_refs": cgnat[0].source_event_ids,
                }
            )

    if claim_category == "COVERAGE_GAP":
        manifests = (
            db.execute(select(CoverageManifest).where(CoverageManifest.case_id == case_id))
            .scalars()
            .all()
        )
        for m in manifests:
            if m.detected_gaps:
                items.append(
                    {
                        "counter_type": "INCOMPLETE_COVERAGE",
                        "title": f"Multi-day coverage gap ({len(m.detected_gaps)} interval(s))",
                        "description": "Missing intervals cannot be interpreted as absence of communication.",
                        "severity": "CRITICAL",
                        "source_refs": [str(m.evidence_id)],
                    }
                )

    if claim_category in {"DUPLICATE_TXN", "FINANCIAL_PROPORTIONALITY", "NODAL_ESCROW"}:
        dups = (
            db.execute(select(DuplicateCandidate).where(DuplicateCandidate.case_id == case_id))
            .scalars()
            .all()
        )
        if dups and claim_category == "DUPLICATE_TXN":
            items.append(
                {
                    "counter_type": "DUPLICATE_CANDIDATE",
                    "title": f"{len(dups)} duplicate transaction candidate(s) detected",
                    "description": "Repeated statement import matches an earlier record fingerprint.",
                    "severity": "MODERATE",
                    "source_refs": [str(d.event_id) for d in dups],
                }
            )
        nodal = (
            db.execute(
                select(IntelPattern).where(
                    IntelPattern.case_id == case_id,
                    IntelPattern.pattern_type == "NODAL_ESCROW_REVIEW",
                )
            )
            .scalars()
            .all()
        )
        if nodal and claim_category == "NODAL_ESCROW":
            items.append(
                {
                    "counter_type": "LEGITIMATE_INFRASTRUCTURE",
                    "title": "Nodal / escrow / payment gateway narration",
                    "description": nodal[0].alternative_explanations or "May represent legitimate merchant settlement.",
                    "severity": "MODERATE",
                    "source_refs": nodal[0].triggering_event_ids,
                }
            )

    if claim_category == "CANDIDATE_NAME_MATCH":
        weak = (
            db.execute(
                select(IntelEntityRelationship).where(
                    IntelEntityRelationship.case_id == case_id,
                    IntelEntityRelationship.relationship_type == "POSSIBLE_MATCH",
                )
            )
            .scalars()
            .all()
        )
        if weak:
            items.append(
                {
                    "counter_type": "WEAK_NAME_SIMILARITY",
                    "title": "Fuzzy Tamil/English initial similarity is not identity proof",
                    "description": weak[0].limitations or "Coincidental name similarity must be ruled out via KYC.",
                    "severity": "MODERATE",
                    "source_refs": weak[0].source_event_ids,
                }
            )

    return items
