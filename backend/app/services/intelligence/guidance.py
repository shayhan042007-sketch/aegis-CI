"""Module 4: Deterministic Investigation Guidance Engine."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.intelligence import (
    IntelCorrelation,
    IntelEntityRelationship,
    IntelGuidanceItem,
    IntelIdentityWindow,
)
from app.models.parsing import CoverageManifest, DuplicateCandidate, RejectedRow
from app.services.intelligence.guidance_history import (
    guidance_fingerprint,
    latest_guidance_decision,
)


def run_investigation_guidance(db: Session, case_id: uuid.UUID) -> dict:
    """Generate advisory next-step guidance from gaps, CGNAT limits, and uncertainties."""
    existing_items = db.execute(
        select(IntelGuidanceItem).where(IntelGuidanceItem.case_id == case_id)
    ).scalars().all()
    existing_by_fingerprint = {
        guidance_fingerprint(db, item): item for item in existing_items
    }

    items: list[IntelGuidanceItem] = []

    # 1. Coverage gaps -> request missing period
    manifests = (
        db.execute(select(CoverageManifest).where(CoverageManifest.case_id == case_id))
        .scalars()
        .all()
    )
    for m in manifests:
        if m.detected_gaps:
            items.append(
                IntelGuidanceItem(
                    case_id=case_id,
                    title="Request missing records covering detected multi-day gap",
                    reason=f"{len(m.detected_gaps)} multi-day gap(s) detected in evidence coverage.",
                    suggested_action="Prepare a supplemental request to the provider for the missing date interval.",
                    missing_or_uncertain="Missing interval means absence of communication cannot be concluded.",
                    priority="HIGH",
                    status="OPEN",
                    entity_refs=[],
                    evidence_refs=[str(m.evidence_id)],
                )
            )

    # 2. CGNAT missing source port -> request ISP port/NAT logs
    cgnat_corrs = (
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
    for c in cgnat_corrs:
        items.append(
            IntelGuidanceItem(
                case_id=case_id,
                title="Request CGNAT source-port logs for shared public IP",
                reason=c.explanation,
                suggested_action="Request exact source-port / NAT translation logs from the ISP for the session timestamp.",
                missing_or_uncertain=c.limitations or "Missing source port.",
                priority="HIGH",
                status="OPEN",
                entity_refs=[],
                evidence_refs=c.source_evidence_ids,
            )
        )

    # 3. Timezone uncertainty -> clarify statement timezone
    tz_corrs = (
        db.execute(
            select(IntelCorrelation).where(
                IntelCorrelation.case_id == case_id,
                IntelCorrelation.is_timezone_uncertain.is_(True),
            )
        )
        .scalars()
        .all()
    )
    if tz_corrs:
        ev_refs = list({eid for c in tz_corrs for eid in c.source_evidence_ids})
        items.append(
            IntelGuidanceItem(
                case_id=case_id,
                title="Clarify timezone metadata in uploaded records",
                reason=f"{len(tz_corrs)} correlation(s) could not be sequenced due to missing/ambiguous timezone.",
                suggested_action="Verify timezone with the issuing bank/provider and re-process with an explicit timezone configuration.",
                missing_or_uncertain="Missing timezone offset (e.g., UTC vs IST).",
                priority="HIGH",
                status="OPEN",
                entity_refs=[],
                evidence_refs=ev_refs,
            )
        )

    # 4. Reissued mobile numbers -> review validity window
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
    seen_nums: set[str] = set()
    for w in conflicts:
        if w.identifier_value in seen_nums:
            continue
        seen_nums.add(w.identifier_value)
        items.append(
            IntelGuidanceItem(
                case_id=case_id,
                title=f"Verify subscriber validity window for reissued number {w.identifier_value}",
                reason=w.conflict_note or "Multiple subscribers associated with the same number over time.",
                suggested_action="Cross-check event timestamps against CAF activation/deactivation dates before attributing calls.",
                missing_or_uncertain="Historical vs current subscriber ownership.",
                priority="HIGH",
                status="OPEN",
                entity_refs=[str(w.holder_entity_id)],
                evidence_refs=[str(w.source_evidence_id)],
            )
        )

    # 5. Uncertain name candidate matches -> IO review
    name_rels = (
        db.execute(
            select(IntelEntityRelationship).where(
                IntelEntityRelationship.case_id == case_id,
                IntelEntityRelationship.relationship_type == "POSSIBLE_MATCH",
                IntelEntityRelationship.review_status == "PENDING_REVIEW",
            )
        )
        .scalars()
        .all()
    )
    if name_rels:
        items.append(
            IntelGuidanceItem(
                case_id=case_id,
                title=f"Review {len(name_rels)} candidate name/initial match(es)",
                reason="Tamil/English name variations or initials were flagged as candidate matches.",
                suggested_action="Inspect CAF/KYC documents to confirm or reject each candidate link.",
                missing_or_uncertain="Fuzzy name similarity is not proof of same person.",
                priority="MEDIUM",
                status="OPEN",
                entity_refs=[str(r.source_entity_id) for r in name_rels],
                evidence_refs=[],
            )
        )

    # 6. Quarantined rows & duplicate candidates
    quar_count = len(
        db.execute(
            select(RejectedRow.id).where(
                RejectedRow.case_id == case_id,
                RejectedRow.review_status == "PENDING_REVIEW",
            )
        ).all()
    )
    if quar_count > 0:
        items.append(
            IntelGuidanceItem(
                case_id=case_id,
                title=f"Examine {quar_count} quarantined evidence row(s)",
                reason="Rows failed validation (e.g., invalid phone/IP, missing timestamp, malformed amount).",
                suggested_action="Review quarantined rows in the Evidence Processing view; request corrected exports if needed.",
                missing_or_uncertain="Malformed or incomplete source rows.",
                priority="MEDIUM",
                status="OPEN",
                entity_refs=[],
                evidence_refs=[],
            )
        )

    dup_count = len(
        db.execute(
            select(DuplicateCandidate.id).where(
                DuplicateCandidate.case_id == case_id,
                DuplicateCandidate.review_status == "PENDING_REVIEW",
            )
        ).all()
    )
    if dup_count > 0:
        items.append(
            IntelGuidanceItem(
                case_id=case_id,
                title=f"Review {dup_count} duplicate transaction/record candidate(s)",
                reason="Repeated records were detected and excluded from independent counts.",
                suggested_action="Confirm duplicate status so totals are not double-counted.",
                missing_or_uncertain="Potential duplicate import.",
                priority="LOW",
                status="OPEN",
                entity_refs=[],
                evidence_refs=[],
            )
        )

    retained_ids: set[uuid.UUID] = set()
    refreshed_items: list[IntelGuidanceItem] = []
    for candidate in items:
        fingerprint = guidance_fingerprint(db, candidate)
        existing = existing_by_fingerprint.get(fingerprint)
        item = candidate
        if existing is not None:
            # Keep a guidance item's identity across reruns so concurrent or
            # subsequent investigator reviews remain attached to that item.
            for field in (
                "title", "reason", "suggested_action", "missing_or_uncertain",
                "priority", "entity_refs", "evidence_refs",
            ):
                setattr(existing, field, getattr(candidate, field))
            item = existing
            retained_ids.add(existing.id)
        prior = latest_guidance_decision(db, case_id, fingerprint)
        if prior is not None:
            item.status = prior.status
            item.updated_by_user_id = prior.reviewed_by_user_id
        elif existing is not None:
            item.status = existing.status
            item.updated_by_user_id = existing.updated_by_user_id
        refreshed_items.append(item)

    for existing in existing_items:
        if existing.id not in retained_ids:
            db.delete(existing)
    db.add_all(refreshed_items)
    db.flush()
    return {"guidance_items_created": len(items)}
