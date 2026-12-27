"""Module A & B & Reassessment: Proof-Carrying Claim Engine & Selective Reassessment."""

import uuid
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.models.apci import (
    AssumptionHistory,
    ClaimAssumption,
    ClaimCounterEvidence,
    ClaimDependency,
    ClaimEvidenceLink,
    ClaimVersion,
    InvestigationClaim,
)
from app.models.evidence import EvidenceRecord
from app.models.intelligence import (
    IntelCorrelation,
    IntelEntityRelationship,
    IntelIdentityWindow,
    IntelPattern,
)
from app.models.parsing import CoverageManifest, DuplicateCandidate, NormalizedEvent
from app.services.apci.counter_evidence import collect_counter_evidence_for_claim
from app.services.apci.robustness import classify_robustness
from app.services.apci.semantic_ceiling import evaluate_semantic_ceiling
from app.services.apci.sweep import run_interpretation_sweep
from app.services.apci.verifier import (
    CLAIM_COMPUTATION_VERSION,
    canonicalize_and_hash,
    verify_claim_reproducibility,
)


def _create_claim_with_proof(
    db: Session,
    *,
    case_id: uuid.UUID,
    user_id: uuid.UUID,
    title: str,
    proposed_statement: str,
    claim_category: str,
    claim_type: str,
    event_ids: list[uuid.UUID],
    assumptions_spec: list[dict],
    alternatives: list[str],
    coverage_limitations: str | None,
    intel_refs: list[dict],
    has_missing_critical_data: bool = False,
    has_critical_contradiction: bool = False,
) -> InvestigationClaim:
    ceiling = evaluate_semantic_ceiling(claim_category, proposed_statement)
    final_statement = ceiling.corrected_statement if ceiling.violated else proposed_statement

    claim = InvestigationClaim(
        case_id=case_id,
        title=title,
        proposed_statement=proposed_statement,
        claim_statement=final_statement,
        claim_category=claim_category,
        claim_type=claim_type,
        robustness="FRAGILE",
        robustness_explanation="Evaluating...",
        semantic_ceiling_statement=ceiling.permitted_ceiling,
        semantic_ceiling_violated=ceiling.violated,
        coverage_limitations=coverage_limitations,
        alternative_interpretations=alternatives,
        intel_refs=intel_refs,
        computation_metadata={"computation_version": CLAIM_COMPUTATION_VERSION},
        current_version=1,
        created_by_user_id=user_id,
    )
    db.add(claim)
    db.flush()

    # Link verified source evidence & hashes
    ev_links_added = 0
    for eid in event_ids:
        ev_row = db.execute(select(NormalizedEvent).where(NormalizedEvent.id == eid)).scalar_one_or_none()
        if ev_row is None:
            continue
        ev_rec = db.execute(select(EvidenceRecord).where(EvidenceRecord.id == ev_row.evidence_id)).scalar_one_or_none()
        if ev_rec is None:
            continue
        db.add(
            ClaimEvidenceLink(
                claim_id=claim.id,
                evidence_id=ev_rec.id,
                evidence_sha256=ev_rec.original_sha256,
                processing_run_id=ev_row.processing_run_id,
                normalized_event_id=ev_row.id,
                source_row_number=ev_row.source_row_number,
                source_page_number=ev_row.source_page_number,
                relevant_fields={
                    "record_type": ev_row.record_type,
                    "primary": ev_row.primary_identifier_raw,
                    "secondary": ev_row.secondary_identifier_raw,
                    "timestamp": ev_row.original_timestamp_raw,
                },
                provenance_note=f"Evidence {ev_rec.evidence_number} row #{ev_row.source_row_number}",
            )
        )
        db.add(
            ClaimDependency(
                case_id=case_id,
                claim_id=claim.id,
                dependency_type="EVIDENCE",
                dependency_object_id=str(ev_rec.id),
            )
        )
        ev_links_added += 1

    # Create Assumption Ledger entries
    assumptions: list[ClaimAssumption] = []
    for aspec in assumptions_spec:
        a = ClaimAssumption(
            claim_id=claim.id,
            case_id=case_id,
            description=aspec["description"],
            category=aspec["category"],
            reason_required=aspec["reason_required"],
            supporting_basis=aspec.get("supporting_basis"),
            status=aspec.get("status", "UNRESOLVED"),
            is_critical=aspec.get("is_critical", True),
            impact_if_false=aspec["impact_if_false"],
            evidence_needed_to_resolve=aspec["evidence_needed_to_resolve"],
        )
        db.add(a)
        assumptions.append(a)
    db.flush()

    # Counter-evidence
    counter_items = collect_counter_evidence_for_claim(db, case_id, claim_category)
    for ci in counter_items:
        db.add(ClaimCounterEvidence(claim_id=claim.id, **ci))
    db.flush()
    db.refresh(claim)

    # Sweep + Robustness
    sweep, all_survive = run_interpretation_sweep(db, claim, assumptions)
    rob = classify_robustness(
        has_verifiable_evidence=ev_links_added > 0,
        semantic_ceiling_violated=ceiling.violated,
        has_critical_contradiction=has_critical_contradiction,
        has_missing_critical_data=has_missing_critical_data,
        assumptions=assumptions,
        sweep_all_survive=all_survive,
    )
    claim.robustness = rob.classification
    claim.robustness_explanation = rob.explanation
    sweep.resulting_robustness = rob.classification

    # Version 1 snapshot + verification
    canonical_in = {
        "title": claim.title,
        "claim_statement": claim.claim_statement,
        "assumptions": [(str(a.id), a.status) for a in assumptions],
        "robustness": claim.robustness,
    }
    db.add(
        ClaimVersion(
            claim_id=claim.id,
            version_number=1,
            claim_statement=claim.claim_statement,
            robustness=claim.robustness,
            robustness_explanation=claim.robustness_explanation,
            semantic_ceiling_violated=claim.semantic_ceiling_violated,
            change_reason="Initial APCI claim generation",
            canonical_input_json=canonical_in,
            output_hash=canonicalize_and_hash(canonical_in),
            computation_version=CLAIM_COMPUTATION_VERSION,
            created_by_user_id=user_id,
        )
    )
    db.flush()
    verify_claim_reproducibility(db, claim, executed_by_user_id=user_id)
    return claim


def generate_claims_from_intelligence(
    db: Session,
    case_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[InvestigationClaim]:
    """Generate proof-carrying APCI claims from existing Phase 6 intelligence results."""
    db.execute(delete(InvestigationClaim).where(InvestigationClaim.case_id == case_id))
    db.flush()

    created: list[InvestigationClaim] = []

    # 1. Reissued number / Identity Ownership
    windows = (
        db.execute(select(IntelIdentityWindow).where(IntelIdentityWindow.case_id == case_id))
        .scalars()
        .all()
    )
    reissued = [w for w in windows if w.is_reissued_conflict]
    if reissued:
        w0 = reissued[0]
        created.append(
            _create_claim_with_proof(
                db,
                case_id=case_id,
                user_id=user_id,
                title=f"Subscriber validity window for reissued number {w0.identifier_value}",
                proposed_statement=(
                    f"CAF records associate {w0.identifier_value} with distinct subscribers across "
                    "separate validity periods; historical calls cannot be attributed to the later subscriber."
                ),
                claim_category="IDENTITY_OWNERSHIP",
                claim_type="OBSERVATION",
                event_ids=[w.source_event_id for w in reissued],
                assumptions_spec=[
                    {
                        "description": "Mobile number was used by the registered subscriber during the documented validity window.",
                        "category": "SUBSCRIBER_CONTINUITY",
                        "reason_required": "CAF records identify the subscriber, not the physical handset holder.",
                        "status": "UNRESOLVED",
                        "impact_if_false": "Another person may have used the SIM during that window.",
                        "evidence_needed_to_resolve": "Handset IMEI/device attribution and witness corroboration.",
                    }
                ],
                alternatives=["SIM shared within family or reissued prior to deactivation record."],
                coverage_limitations="CAF proves registered subscriber only, not physical user.",
                intel_refs=[{"type": "identity_window", "id": str(w0.id)}],
                has_critical_contradiction=True,
            )
        )

    # 2. Temporal correlation & timezone ambiguity
    corrs = (
        db.execute(select(IntelCorrelation).where(IntelCorrelation.case_id == case_id))
        .scalars()
        .all()
    )
    for c in corrs:
        if c.correlation_type == "CALL_NEAR_TXN":
            ev_uuids = [uuid.UUID(eid) for eid in c.source_event_ids]
            created.append(
                _create_claim_with_proof(
                    db,
                    case_id=case_id,
                    user_id=user_id,
                    title=c.title,
                    proposed_statement=c.explanation,
                    claim_category="TEMPORAL_CORRELATION",
                    claim_type="INFERENCE",
                    event_ids=ev_uuids,
                    assumptions_spec=[
                        {
                            "description": "Timestamps in both telecom and financial records have verified timezone offsets.",
                            "category": "TIMEZONE_ALIGNMENT",
                            "reason_required": "Comparing UTC and IST timestamps without offset alignment reverses sequence.",
                            "status": "UNRESOLVED" if c.is_timezone_uncertain else "SUPPORTED",
                            "impact_if_false": "Call-before-transaction sequence could be reversed.",
                            "evidence_needed_to_resolve": "Provider/bank confirmation of statement timezone.",
                        }
                    ],
                    alternatives=["Coincidental timing or reversed sequence under UTC vs IST."],
                    coverage_limitations=c.limitations,
                    intel_refs=[{"type": "correlation", "id": str(c.id)}],
                    has_missing_critical_data=c.is_timezone_uncertain,
                )
            )
            break

    # 3. CGNAT shared IP attribution
    for c in corrs:
        if c.correlation_type == "SHARED_IP_CGNAT":
            ev_uuids = [uuid.UUID(eid) for eid in c.source_event_ids]
            is_limited = c.attribution_grade != "GRADE_A_EXACT"
            created.append(
                _create_claim_with_proof(
                    db,
                    case_id=case_id,
                    user_id=user_id,
                    title=c.title,
                    proposed_statement=c.explanation,
                    claim_category="CGNAT_ATTRIBUTION",
                    claim_type="OBSERVATION",
                    event_ids=ev_uuids,
                    assumptions_spec=[
                        {
                            "description": "Shared CGNAT public IP session can be attributed to a single subscriber.",
                            "category": "CGNAT_PORT_ATTRIBUTION",
                            "reason_required": "Multiple subscribers share one public IPv4 address under CGNAT.",
                            "status": "UNRESOLVED" if is_limited else "SUPPORTED",
                            "impact_if_false": "Session may belong to any of the co-located CGNAT subscribers.",
                            "evidence_needed_to_resolve": "ISP NAT translation logs with source port.",
                        }
                    ],
                    alternatives=["Another subscriber behind the same CGNAT gateway initiated the connection."],
                    coverage_limitations=c.limitations,
                    intel_refs=[{"type": "correlation", "id": str(c.id)}],
                    has_missing_critical_data=is_limited,
                )
            )
            break

    # 4. Tower overlap
    for c in corrs:
        if c.correlation_type == "TOWER_OVERLAP":
            ev_uuids = [uuid.UUID(eid) for eid in c.source_event_ids]
            created.append(
                _create_claim_with_proof(
                    db,
                    case_id=case_id,
                    user_id=user_id,
                    title=c.title,
                    proposed_statement=c.explanation,
                    claim_category="TOWER_OVERLAP",
                    claim_type="OBSERVATION",
                    event_ids=ev_uuids,
                    assumptions_spec=[
                        {
                            "description": "Tower overlap reflects genuine proximity rather than busy-market crowd coincidence.",
                            "category": "LEGITIMATE_INFRASTRUCTURE",
                            "reason_required": "Busy-market towers cover thousands of unrelated subscribers.",
                            "status": "UNRESOLVED",
                            "impact_if_false": "Overlap is coincidental background presence.",
                            "evidence_needed_to_resolve": "Corroborating CCTV, merchant POS, or multi-tower handoff sequence.",
                        }
                    ],
                    alternatives=["Unrelated commuters in the same busy market sector."],
                    coverage_limitations=c.limitations,
                    intel_refs=[{"type": "correlation", "id": str(c.id)}],
                )
            )
            break

    # 5. Coverage gap limitation
    manifests = (
        db.execute(select(CoverageManifest).where(CoverageManifest.case_id == case_id))
        .scalars()
        .all()
    )
    for m in manifests:
        if m.detected_gaps:
            ev_row = db.execute(
                select(NormalizedEvent).where(NormalizedEvent.evidence_id == m.evidence_id).limit(1)
            ).scalar_one_or_none()
            if ev_row:
                created.append(
                    _create_claim_with_proof(
                        db,
                        case_id=case_id,
                        user_id=user_id,
                        title="CDR coverage gap prevents concluding absence of communication",
                        proposed_statement=(
                            f"CDR evidence contains {len(m.detected_gaps)} multi-day gap(s); "
                            "absence of records does not establish absence of communication."
                        ),
                        claim_category="COVERAGE_GAP",
                        claim_type="OBSERVATION",
                        event_ids=[ev_row.id],
                        assumptions_spec=[
                            {
                                "description": "Supplied CDR export covers the entire relevant investigation period.",
                                "category": "COVERAGE_COMPLETENESS",
                                "reason_required": "Missing intervals could hide material calls.",
                                "status": "REJECTED",
                                "impact_if_false": "Relevant calls may have occurred during the gap.",
                                "evidence_needed_to_resolve": "Complete CDR export covering the missing date interval.",
                            }
                        ],
                        alternatives=["Calls occurred during the missing 14-day interval."],
                        coverage_limitations="Missing records do not prove no activity occurred.",
                        intel_refs=[{"type": "coverage_manifest", "id": str(m.id)}],
                        has_missing_critical_data=True,
                    )
                )
                break

    # 6. Patterns: Nodal/Escrow & Proportionality
    patterns = db.execute(select(IntelPattern).where(IntelPattern.case_id == case_id)).scalars().all()
    for p in patterns:
        if p.pattern_type in {"NODAL_ESCROW_REVIEW", "BALANCE_PROPORTIONALITY_NOTICE"} and p.triggering_event_ids:
            cat = "NODAL_ESCROW" if p.pattern_type == "NODAL_ESCROW_REVIEW" else "FINANCIAL_PROPORTIONALITY"
            created.append(
                _create_claim_with_proof(
                    db,
                    case_id=case_id,
                    user_id=user_id,
                    title=p.title,
                    proposed_statement=p.explanation,
                    claim_category=cat,
                    claim_type="HYPOTHESIS" if cat == "NODAL_ESCROW" else "OBSERVATION",
                    event_ids=[uuid.UUID(eid) for eid in p.triggering_event_ids],
                    assumptions_spec=[
                        {
                            "description": "Account activity is not solely legitimate nodal/escrow commercial settlement.",
                            "category": "LEGITIMATE_INFRASTRUCTURE",
                            "reason_required": "Nodal/escrow and high-balance accounts often belong to legitimate merchants.",
                            "status": "UNRESOLVED",
                            "impact_if_false": "Account is a legitimate payment gateway or commercial account.",
                            "evidence_needed_to_resolve": "Bank KYC and merchant settlement agreement.",
                        }
                    ],
                    alternatives=[p.alternative_explanations or "Legitimate commercial activity."],
                    coverage_limitations=p.limitations,
                    intel_refs=[{"type": "pattern", "id": str(p.id)}],
                )
            )

    # 7. Candidate Tamil/English Name Match
    rels = (
        db.execute(
            select(IntelEntityRelationship).where(
                IntelEntityRelationship.case_id == case_id,
                IntelEntityRelationship.relationship_type == "POSSIBLE_MATCH",
            )
        )
        .scalars()
        .all()
    )
    if rels:
        r0 = rels[0]
        created.append(
            _create_claim_with_proof(
                db,
                case_id=case_id,
                user_id=user_id,
                title="Candidate Tamil/English name variation match requires KYC verification",
                proposed_statement=r0.explanation,
                claim_category="CANDIDATE_NAME_MATCH",
                claim_type="HYPOTHESIS",
                event_ids=[uuid.UUID(eid) for eid in r0.source_event_ids],
                assumptions_spec=[
                    {
                        "description": "Similar Tamil/English name variants refer to the same natural person.",
                        "category": "NAME_IDENTITY_LINK",
                        "reason_required": "Initials and transliterations frequently collide.",
                        "status": "SUPPORTED" if r0.review_status == "CONFIRMED_BY_IO" else "UNRESOLVED",
                        "impact_if_false": "Records belong to two different individuals with similar names.",
                        "evidence_needed_to_resolve": "Official KYC / father's name / DOB comparison.",
                    }
                ],
                alternatives=["Two distinct individuals sharing similar Tamil/English initials."],
                coverage_limitations=r0.limitations,
                intel_refs=[{"type": "relationship", "id": str(r0.id)}],
            )
        )

    # 8. Duplicate Transaction Exclusion
    dups = (
        db.execute(select(DuplicateCandidate).where(DuplicateCandidate.case_id == case_id))
        .scalars()
        .all()
    )
    if dups:
        created.append(
            _create_claim_with_proof(
                db,
                case_id=case_id,
                user_id=user_id,
                title="Duplicate transaction import excluded from independent totals",
                proposed_statement=f"{len(dups)} repeated bank/transaction record(s) matched an earlier fingerprint and were excluded from independent counts.",
                claim_category="DUPLICATE_TXN",
                claim_type="OBSERVATION",
                event_ids=[dups[0].event_id],
                assumptions_spec=[
                    {
                        "description": "Identical fingerprint rows represent a duplicate import rather than two separate transfers.",
                        "category": "DUPLICATE_EXCLUSION",
                        "reason_required": "Double-counting imports distorts financial loss.",
                        "status": "SUPPORTED",
                        "is_critical": True,
                        "impact_if_false": "Two separate transfers occurred with identical metadata.",
                        "evidence_needed_to_resolve": "Bank UTR confirmation.",
                    }
                ],
                alternatives=["Two separate transfers with identical timestamp and UTR (unlikely)."],
                coverage_limitations="Source row retained non-destructively.",
                intel_refs=[{"type": "duplicate", "id": str(dups[0].id)}],
            )
        )

    record_audit_event(
        db,
        actor_user_id=user_id,
        action="APCI_CLAIMS_GENERATED",
        object_type="case",
        object_id=str(case_id),
    )
    db.commit()
    return created


def reassess_claim_selective(
    db: Session,
    claim: InvestigationClaim,
    *,
    change_reason: str,
    user_id: uuid.UUID,
) -> InvestigationClaim:
    """Selectively reassess a single claim and append a new immutable ClaimVersion."""
    assumptions = (
        db.execute(select(ClaimAssumption).where(ClaimAssumption.claim_id == claim.id))
        .scalars()
        .all()
    )
    sweep, all_survive = run_interpretation_sweep(db, claim, assumptions)

    has_missing = claim.claim_category == "COVERAGE_GAP" and any(
        a.status != "SUPPORTED" for a in assumptions
    )
    rob = classify_robustness(
        has_verifiable_evidence=len(claim.evidence_links) > 0,
        semantic_ceiling_violated=claim.semantic_ceiling_violated,
        has_critical_contradiction=False,
        has_missing_critical_data=has_missing,
        assumptions=assumptions,
        sweep_all_survive=all_survive,
    )

    claim.current_version += 1
    claim.robustness = rob.classification
    claim.robustness_explanation = rob.explanation
    sweep.resulting_robustness = rob.classification

    canonical_in = {
        "title": claim.title,
        "claim_statement": claim.claim_statement,
        "assumptions": [(str(a.id), a.status) for a in assumptions],
        "robustness": claim.robustness,
    }
    db.add(
        ClaimVersion(
            claim_id=claim.id,
            version_number=claim.current_version,
            claim_statement=claim.claim_statement,
            robustness=claim.robustness,
            robustness_explanation=claim.robustness_explanation,
            semantic_ceiling_violated=claim.semantic_ceiling_violated,
            change_reason=change_reason,
            canonical_input_json=canonical_in,
            output_hash=canonicalize_and_hash(canonical_in),
            computation_version=CLAIM_COMPUTATION_VERSION,
            created_by_user_id=user_id,
        )
    )
    db.flush()
    verify_claim_reproducibility(db, claim, executed_by_user_id=user_id)
    return claim


def update_assumption_status(
    db: Session,
    assumption: ClaimAssumption,
    *,
    new_status: str,
    rationale: str,
    user_id: uuid.UUID,
) -> InvestigationClaim:
    """Update assumption status, record history + audit event, and selectively reassess dependent claim."""
    old_status = assumption.status
    assumption.status = new_status
    db.add(
        AssumptionHistory(
            assumption_id=assumption.id,
            from_status=old_status,
            to_status=new_status,
            rationale=rationale,
            changed_by_user_id=user_id,
        )
    )
    record_audit_event(
        db,
        actor_user_id=user_id,
        action="APCI_ASSUMPTION_UPDATED",
        object_type="claim_assumption",
        object_id=str(assumption.id),
    )
    db.flush()

    claim = db.execute(
        select(InvestigationClaim).where(InvestigationClaim.id == assumption.claim_id)
    ).scalar_one()
    reassess_claim_selective(
        db,
        claim,
        change_reason=f"Assumption '{assumption.category}' changed {old_status} -> {new_status}: {rationale}",
        user_id=user_id,
    )
    db.commit()
    db.refresh(claim)
    return claim
