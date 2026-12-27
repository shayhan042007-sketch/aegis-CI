"""Module G: Deterministic Assumption Unlock Value (AUV) Prioritisation."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.apci import AuvEvaluation, ClaimAssumption, InvestigationClaim

AUV_FORMULA_DOC = (
    "AUV = ((affected_claims * 2.0) + (critical_assumptions_resolved * 3.0) + "
    "(blocking_bonus: 5.0 if resolves BLOCKED else 0.0)) / effort_weight"
)

REQUEST_TEMPLATES: dict[str, tuple[str, str, float]] = {
    "COVERAGE_COMPLETENESS": (
        "Request missing-period telecom CDR/IPDR export",
        "Issue supplemental provider request for the missing date interval identified in Coverage Manifest.",
        1.2,
    ),
    "CGNAT_PORT_ATTRIBUTION": (
        "Request ISP CGNAT source-port / NAT translation logs",
        "Request exact source-port mapping for the shared public IP and session timestamp.",
        1.3,
    ),
    "TIMEZONE_ALIGNMENT": (
        "Confirm statement timezone offset with bank/provider",
        "Obtain written confirmation of whether timestamps are UTC or IST (+05:30).",
        0.8,
    ),
    "SUBSCRIBER_CONTINUITY": (
        "Request CAF activation/deactivation & IMEI handset history",
        "Verify subscriber validity window and IMEI binding for the reissued number.",
        1.1,
    ),
    "NAME_IDENTITY_LINK": (
        "Obtain KYC / official ID comparison for candidate name match",
        "Compare father's name, DOB, and address across CAF/bank KYC records.",
        0.9,
    ),
    "LEGITIMATE_INFRASTRUCTURE": (
        "Verify nodal/escrow merchant agreement or crowd-tower corroboration",
        "Request merchant settlement details or corroborating CCTV/POS records.",
        1.4,
    ),
}


def compute_auv_rankings(db: Session, case_id: uuid.UUID) -> list[AuvEvaluation]:
    """Deterministically rank evidence requests by how much uncertainty they can unlock."""
    db.execute(delete(AuvEvaluation).where(AuvEvaluation.case_id == case_id))
    db.flush()

    claims = (
        db.execute(select(InvestigationClaim).where(InvestigationClaim.case_id == case_id))
        .scalars()
        .all()
    )
    claim_map = {c.id: c for c in claims}
    assumptions = (
        db.execute(
            select(ClaimAssumption).where(
                ClaimAssumption.case_id == case_id,
                ClaimAssumption.status.in_(["UNRESOLVED", "REJECTED"]),
            )
        )
        .scalars()
        .all()
    )

    by_category: dict[str, list[ClaimAssumption]] = {}
    for a in assumptions:
        by_category.setdefault(a.category, []).append(a)

    evals: list[AuvEvaluation] = []
    for cat, assump_list in by_category.items():
        affected_cids = list({a.claim_id for a in assump_list})
        resolves_block = any(
            claim_map[cid].robustness == "BLOCKED" for cid in affected_cids if cid in claim_map
        )
        critical_count = sum(1 for a in assump_list if a.is_critical)
        req_title, req_text, effort = REQUEST_TEMPLATES.get(
            cat,
            (
                f"Resolve {cat} uncertainty",
                assump_list[0].evidence_needed_to_resolve,
                1.0,
            ),
        )
        raw_score = (len(affected_cids) * 2.0) + (critical_count * 3.0) + (5.0 if resolves_block else 0.0)
        auv_score = round(raw_score / effort, 2)
        priority = "HIGH" if auv_score >= 7.0 else ("MEDIUM" if auv_score >= 4.0 else "LOW")

        evals.append(
            AuvEvaluation(
                case_id=case_id,
                request_title=req_title,
                suggested_evidence_request=req_text,
                assumption_category=cat,
                auv_score=auv_score,
                priority=priority,
                affected_claim_ids=[str(cid) for cid in affected_cids],
                affected_assumption_ids=[str(a.id) for a in assump_list],
                resolves_blocking_issue=resolves_block,
                effort_weight=effort,
                explanation=(
                    f"Prioritisation aid: addresses {len(affected_cids)} claim(s) and {critical_count} "
                    f"critical assumption(s) (resolves BLOCKED={resolves_block}, effort={effort})."
                ),
                formula_used=AUV_FORMULA_DOC,
            )
        )

    evals.sort(key=lambda e: e.auv_score, reverse=True)
    db.add_all(evals)
    db.commit()
    return evals
