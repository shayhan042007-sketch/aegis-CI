"""Module A & B & Reassessment: Proof-Carrying Claim Engine & Selective Reassessment."""

import hashlib
import json
import uuid
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.models.apci import (
    AssumptionHistory,
    ClaimAssumption,
    ClaimCounterEvidence,
    ClaimDependency,
    ClaimEvidenceLink,
    ClaimIntelligenceReferenceHistory,
    ClaimStalenessHistory,
    ClaimVersion,
    InvestigationClaim,
)
from app.models.evidence import EvidenceRecord
from app.models.intelligence import (
    IntelGuidanceStatusHistory,
    IntelCorrelation,
    IntelEntity,
    IntelEntityRelationship,
    IntelIdentityWindow,
    IntelPattern,
    IntelRelationshipReviewHistory,
    IntelligenceAnalysisRun,
)
from app.models.parsing import CoverageManifest, DuplicateCandidate, EvidenceProcessingRun, NormalizedEvent, ProcessingStatus
from app.services.apci.counter_evidence import collect_counter_evidence_for_claim
from app.services.apci.robustness import classify_robustness
from app.services.apci.semantic_ceiling import evaluate_semantic_ceiling
from app.services.apci.sweep import run_interpretation_sweep
from app.services.apci.verifier import (
    CLAIM_COMPUTATION_VERSION,
    canonicalize_and_hash,
    verify_claim_reproducibility,
)


_MATERIAL_ASSUMPTION_FIELDS = (
    "description",
    "category",
    "reason_required",
    "supporting_basis",
    "is_critical",
    "impact_if_false",
    "evidence_needed_to_resolve",
)


def _json_safe(value):
    if isinstance(value, uuid.UUID):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _row_material(row, *, excluded: set[str] | None = None) -> dict:
    excluded = excluded or set()
    material = {}
    set_valued_fields = {"source_event_ids", "source_evidence_ids", "triggering_event_ids"}
    for column in row.__table__.columns:
        if column.name in excluded:
            continue
        value = _json_safe(getattr(row, column.name))
        if column.name in set_valued_fields and isinstance(value, list):
            value = sorted(value, key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False))
        material[column.name] = value
    return material


def _source_material_snapshot(db: Session, intel_refs: list[dict], event_ids: list[uuid.UUID]) -> dict:
    models = {
        "identity_window": IntelIdentityWindow,
        "correlation": IntelCorrelation,
        "pattern": IntelPattern,
        "relationship": IntelEntityRelationship,
        "coverage_manifest": CoverageManifest,
        "duplicate": DuplicateCandidate,
    }
    references = []
    for ref in sorted(
        intel_refs,
        key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
    ):
        model = models.get(ref.get("type"))
        try:
            object_id = uuid.UUID(str(ref.get("id")))
        except (TypeError, ValueError):
            references.append({"type": ref.get("type"), "source": None})
            continue
        row = db.get(model, object_id) if model is not None else None
        source = None
        if row is not None:
            excluded = {"id", "created_at", "updated_at"}
            if model is CoverageManifest:
                excluded.add("processing_run_id")
            if model is IntelEntityRelationship:
                source_id, target_id = row.source_entity_id, row.target_entity_id
                excluded.update({"source_entity_id", "target_entity_id"})
                source_entity = db.get(IntelEntity, source_id)
                target_entity = db.get(IntelEntity, target_id)
                source = _row_material(row, excluded=excluded)
                source["source_entity"] = (
                    _row_material(source_entity, excluded={"id", "case_id", "created_at"})
                    if source_entity is not None
                    else None
                )
                source["target_entity"] = (
                    _row_material(target_entity, excluded={"id", "case_id", "created_at"})
                    if target_entity is not None
                    else None
                )
            elif model is IntelIdentityWindow:
                holder = db.get(IntelEntity, row.holder_entity_id)
                excluded.add("holder_entity_id")
                source = _row_material(row, excluded=excluded)
                source["holder_entity"] = (
                    _row_material(holder, excluded={"id", "case_id", "created_at"})
                    if holder is not None
                    else None
                )
            else:
                source = _row_material(
                    row,
                    excluded=excluded | ({"processing_run_id"} if model is DuplicateCandidate else set()),
                )
        references.append({"type": ref.get("type"), "source": source})
    references.sort(
        key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    )
    events = db.execute(
        select(NormalizedEvent).where(NormalizedEvent.id.in_(set(event_ids)))
    ).scalars().all() if event_ids else []
    evidence_ids = {row.evidence_id for row in events if row.evidence_id is not None}
    evidence = db.execute(
        select(EvidenceRecord).where(EvidenceRecord.id.in_(evidence_ids))
    ).scalars().all() if evidence_ids else []
    return {
        "references": references,
        "events": sorted(
            (
                _row_material(row, excluded={"id", "processing_run_id", "created_at", "updated_at"})
                for row in events
            ),
            key=lambda row: json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
        ),
        "evidence": sorted(
            (_row_material(row, excluded={"id", "created_at", "updated_at"}) for row in evidence),
            key=lambda row: json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
        ),
    }


def _claim_material_digest(
    db: Session,
    *,
    case_id: uuid.UUID,
    title: str,
    proposed_statement: str,
    claim_statement: str,
    claim_category: str,
    claim_type: str,
    semantic_ceiling_statement: str,
    semantic_ceiling_violated: bool,
    coverage_limitations: str | None,
    alternatives: list[str],
    intel_refs: list[dict],
    event_ids: list[uuid.UUID],
    assumptions: list[dict],
    has_missing_critical_data: bool,
    has_critical_contradiction: bool,
) -> str:
    counter_evidence = collect_counter_evidence_for_claim(db, case_id, claim_category)
    for item in counter_evidence:
        if isinstance(item.get("source_refs"), list):
            item["source_refs"] = sorted(str(value) for value in item["source_refs"])
    material = {
        "title": title,
        "proposed_statement": proposed_statement,
        "claim_statement": claim_statement,
        "claim_category": claim_category,
        "claim_type": claim_type,
        "semantic_ceiling_statement": semantic_ceiling_statement,
        "semantic_ceiling_violated": semantic_ceiling_violated,
        "coverage_limitations": coverage_limitations,
        "alternatives": alternatives,
        "intelligence_reference_types": sorted(str(ref.get("type", "legacy")) for ref in intel_refs),
        "source_event_ids": sorted(str(event_id) for event_id in set(event_ids)),
        "assumptions": [
            {field: assumption.get(field) for field in _MATERIAL_ASSUMPTION_FIELDS}
            for assumption in assumptions
        ],
        "has_missing_critical_data": has_missing_critical_data,
        "has_critical_contradiction": has_critical_contradiction,
        "source_material": _source_material_snapshot(db, intel_refs, event_ids),
        "counter_evidence": sorted(
            counter_evidence,
            key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
        ),
    }
    canonical = json.dumps(material, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _mark_claim_stale_if_needed(
    db: Session,
    claim: InvestigationClaim,
    *,
    proposed_statement: str,
    claim_category: str,
    claim_type: str,
    event_ids: list[uuid.UUID],
    assumptions_spec: list[dict],
    alternatives: list[str],
    coverage_limitations: str | None,
    intel_refs: list[dict],
    has_missing_critical_data: bool,
    has_critical_contradiction: bool,
) -> None:
    ceiling = evaluate_semantic_ceiling(claim_category, proposed_statement)
    expected_statement = ceiling.corrected_statement if ceiling.violated else proposed_statement
    observed = _claim_material_digest(
        db,
        case_id=claim.case_id,
        title=claim.title,
        proposed_statement=proposed_statement,
        claim_statement=expected_statement,
        claim_category=claim_category,
        claim_type=claim_type,
        semantic_ceiling_statement=ceiling.permitted_ceiling,
        semantic_ceiling_violated=ceiling.violated,
        coverage_limitations=coverage_limitations,
        alternatives=alternatives,
        intel_refs=intel_refs,
        event_ids=event_ids,
        assumptions=assumptions_spec,
        has_missing_critical_data=has_missing_critical_data,
        has_critical_contradiction=has_critical_contradiction,
    )
    prior = claim.material_digest
    if prior is None:
        # Legacy claim has no historical digest. Establish a comparison baseline
        # from its current stored material before considering this regeneration.
        stored_assumptions = [
            {field: getattr(item, field) for field in _MATERIAL_ASSUMPTION_FIELDS}
            for item in claim.assumptions
        ]
        prior = _claim_material_digest(
            db,
            case_id=claim.case_id,
            title=claim.title,
            proposed_statement=claim.proposed_statement,
            claim_statement=claim.claim_statement,
            claim_category=claim.claim_category,
            claim_type=claim.claim_type,
            semantic_ceiling_statement=claim.semantic_ceiling_statement,
            semantic_ceiling_violated=claim.semantic_ceiling_violated,
            coverage_limitations=claim.coverage_limitations,
            alternatives=claim.alternative_interpretations,
            intel_refs=claim.intel_refs or [],
            event_ids=[link.normalized_event_id for link in claim.evidence_links if link.normalized_event_id],
            assumptions=stored_assumptions,
            has_missing_critical_data=False,
            has_critical_contradiction=False,
        )
        claim.material_digest = prior
    comparison_digest = prior
    if claim.is_stale:
        last_stale = db.execute(
            select(ClaimStalenessHistory.observed_digest)
            .where(
                ClaimStalenessHistory.claim_id == claim.id,
                ClaimStalenessHistory.event_type == "STALE",
            )
            .order_by(ClaimStalenessHistory.created_at.desc(), ClaimStalenessHistory.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        comparison_digest = last_stale or prior
    if comparison_digest != observed or claim.is_stale:
        now = datetime.now(timezone.utc)
        reason = (
            "Generated statement, assumptions, limitations, alternatives, or intelligence inputs changed; investigator reassessment is required."
            if comparison_digest != observed
            else "Current material digest was rechecked; investigator reassessment remains pending."
        )
        claim.is_stale = True
        claim.stale_at = now
        claim.stale_reason = reason
        db.add(
            ClaimStalenessHistory(
                claim_id=claim.id,
                event_type="STALE",
                previous_digest=comparison_digest,
                observed_digest=observed,
                reason=reason,
            )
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
    generation_batch_id: uuid.UUID | None = None,
    has_missing_critical_data: bool = False,
    has_critical_contradiction: bool = False,
) -> InvestigationClaim:
    generation_key: str | None = None
    if intel_refs:
        event_keys = sorted(str(event_id) for event_id in set(event_ids))
        key_payload = json.dumps(
            [str(case_id), claim_category, title.strip().casefold(), event_keys],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        generation_key = hashlib.sha256(key_payload.encode("utf-8")).hexdigest()

        existing = db.execute(
            select(InvestigationClaim).where(
                InvestigationClaim.case_id == case_id,
                InvestigationClaim.generation_key == generation_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            _mark_claim_stale_if_needed(
                db,
                existing,
                proposed_statement=proposed_statement,
                claim_category=claim_category,
                claim_type=claim_type,
                event_ids=event_ids,
                assumptions_spec=assumptions_spec,
                alternatives=alternatives,
                coverage_limitations=coverage_limitations,
                intel_refs=intel_refs,
                has_missing_critical_data=has_missing_critical_data,
                has_critical_contradiction=has_critical_contradiction,
            )
            _record_claim_intelligence_references(
                db, existing, intel_refs, generation_batch_id or uuid.uuid4(), newly_discovered=True
            )
            return existing

        # Claims generated before generation_key existed can be matched by their
        # category, title, and normalized source event IDs. Manual claims have no
        # intel_refs and are intentionally excluded from this compatibility path.
        legacy_rows = db.execute(
            select(InvestigationClaim).where(
                InvestigationClaim.case_id == case_id,
                InvestigationClaim.claim_category == claim_category,
                InvestigationClaim.generation_key.is_(None),
            ).order_by(InvestigationClaim.created_at, InvestigationClaim.id)
        ).scalars().all()
        wanted_events = set(event_keys)
        for candidate in legacy_rows:
            if not candidate.intel_refs or candidate.title.strip().casefold() != title.strip().casefold():
                continue
            linked_events = {
                str(link.normalized_event_id)
                for link in candidate.evidence_links
                if link.normalized_event_id is not None
            }
            if linked_events == wanted_events:
                candidate.generation_key = generation_key
                db.flush()
                _mark_claim_stale_if_needed(
                    db,
                    candidate,
                    proposed_statement=proposed_statement,
                    claim_category=claim_category,
                    claim_type=claim_type,
                    event_ids=event_ids,
                    assumptions_spec=assumptions_spec,
                    alternatives=alternatives,
                    coverage_limitations=coverage_limitations,
                    intel_refs=intel_refs,
                    has_missing_critical_data=has_missing_critical_data,
                    has_critical_contradiction=has_critical_contradiction,
                )
                _record_claim_intelligence_references(
                    db, candidate, intel_refs, generation_batch_id or uuid.uuid4(), newly_discovered=True
                )
                return candidate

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
        generation_key=generation_key,
        current_version=1,
        created_by_user_id=user_id,
    )
    db.add(claim)
    db.flush()

    claim.material_digest = _claim_material_digest(
        db,
        case_id=case_id,
        title=claim.title,
        proposed_statement=claim.proposed_statement,
        claim_statement=claim.claim_statement,
        claim_category=claim.claim_category,
        claim_type=claim.claim_type,
        semantic_ceiling_statement=claim.semantic_ceiling_statement,
        semantic_ceiling_violated=claim.semantic_ceiling_violated,
        coverage_limitations=claim.coverage_limitations,
        alternatives=claim.alternative_interpretations,
        intel_refs=claim.intel_refs,
        event_ids=event_ids,
        assumptions=assumptions_spec,
        has_missing_critical_data=has_missing_critical_data,
        has_critical_contradiction=has_critical_contradiction,
    )
    _record_claim_intelligence_references(
        db, claim, intel_refs, generation_batch_id or uuid.uuid4(), newly_discovered=False
    )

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


def _reference_key(payload: dict) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _record_claim_intelligence_references(
    db: Session,
    claim: InvestigationClaim,
    refs: list[dict],
    batch_id: uuid.UUID,
    *,
    newly_discovered: bool,
) -> None:
    if not refs:
        return
    original_keys = set(
        db.execute(
            select(ClaimIntelligenceReferenceHistory.reference_key).where(
                ClaimIntelligenceReferenceHistory.claim_id == claim.id,
                ClaimIntelligenceReferenceHistory.reference_role == "ORIGINAL_INTELLIGENCE",
            )
        ).scalars()
    )
    role = "NEWLY_DISCOVERED_INTELLIGENCE" if newly_discovered else "ORIGINAL_INTELLIGENCE"
    seen: set[str] = set()
    for original_payload in refs:
        payload = original_payload if isinstance(original_payload, dict) else {"type": "legacy", "value": original_payload}
        key = _reference_key(payload)
        if key in seen or (newly_discovered and key in original_keys):
            continue
        seen.add(key)
        db.add(
            ClaimIntelligenceReferenceHistory(
                claim_id=claim.id,
                generation_batch_id=batch_id,
                reference_role=role,
                reference_key=key,
                reference_type=str(payload.get("type", "legacy"))[:80],
                reference_payload=payload,
            )
        )
    db.flush()


def generate_claims_from_intelligence(
    db: Session,
    case_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[InvestigationClaim]:
    """Generate proof-carrying APCI claims from existing Phase 6 intelligence results."""
    generation_batch_id = uuid.uuid4()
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
                generation_batch_id=generation_batch_id,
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
                    generation_batch_id=generation_batch_id,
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
                    generation_batch_id=generation_batch_id,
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
                    generation_batch_id=generation_batch_id,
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
                        generation_batch_id=generation_batch_id,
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
                    generation_batch_id=generation_batch_id,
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
                generation_batch_id=generation_batch_id,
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
                generation_batch_id=generation_batch_id,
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
    unique_created: list[InvestigationClaim] = []
    seen_claim_ids: set[uuid.UUID] = set()
    for claim in created:
        if claim.id not in seen_claim_ids:
            seen_claim_ids.add(claim.id)
            unique_created.append(claim)
    return unique_created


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


def acknowledge_claim_reassessment(
    db: Session,
    claim: InvestigationClaim,
    *,
    rationale: str,
    user_id: uuid.UUID,
) -> InvestigationClaim:
    """Explicitly clear staleness after an IO reviews the newest material digest."""
    if not claim.is_stale:
        return claim
    latest_stale = db.execute(
        select(ClaimStalenessHistory)
        .where(ClaimStalenessHistory.claim_id == claim.id, ClaimStalenessHistory.event_type == "STALE")
        .order_by(ClaimStalenessHistory.created_at.desc(), ClaimStalenessHistory.id.desc())
        .limit(1)
    ).scalar_one()
    if latest_stale.observed_digest == "0" * 64:
        raise ValueError("Regenerate the claim before acknowledging reassessment; no current digest is recorded.")
    latest_intelligence = db.execute(
        select(func.max(IntelligenceAnalysisRun.created_at)).where(
            IntelligenceAnalysisRun.case_id == claim.case_id,
            IntelligenceAnalysisRun.status == "COMPLETED",
        )
    ).scalar_one()
    latest_processing = db.execute(
        select(func.max(EvidenceProcessingRun.completed_at)).where(
            EvidenceProcessingRun.case_id == claim.case_id,
            EvidenceProcessingRun.status == ProcessingStatus.COMPLETED,
        )
    ).scalar_one()
    latest_relationship_decision = db.execute(
        select(func.max(IntelRelationshipReviewHistory.created_at)).where(
            IntelRelationshipReviewHistory.case_id == claim.case_id
        )
    ).scalar_one()
    latest_guidance_decision = db.execute(
        select(func.max(IntelGuidanceStatusHistory.created_at)).where(
            IntelGuidanceStatusHistory.case_id == claim.case_id
        )
    ).scalar_one()
    changed_after_observation = any(
        timestamp is not None and timestamp >= latest_stale.created_at
        for timestamp in (
            latest_intelligence,
            latest_processing,
            latest_relationship_decision,
            latest_guidance_decision,
        )
    )
    pending_processing = db.execute(
        select(EvidenceProcessingRun.id).where(
            EvidenceProcessingRun.case_id == claim.case_id,
            EvidenceProcessingRun.status.in_((ProcessingStatus.QUEUED, ProcessingStatus.RUNNING)),
        ).limit(1)
    ).scalar_one_or_none()
    if changed_after_observation or pending_processing is not None:
        raise ValueError("Intelligence or evidence changed after this digest; regenerate the claim before acknowledgement.")
    claim.material_digest = latest_stale.observed_digest
    claim.is_stale = False
    claim.stale_at = None
    claim.stale_reason = None
    db.add(
        ClaimStalenessHistory(
            claim_id=claim.id,
            event_type="ACKNOWLEDGED",
            previous_digest=latest_stale.previous_digest,
            observed_digest=latest_stale.observed_digest,
            reason="Assigned IO acknowledged reassessment of the latest generated material.",
            actor_user_id=user_id,
            rationale=rationale,
        )
    )
    record_audit_event(
        db,
        actor_user_id=user_id,
        action="APCI_CLAIM_REASSESSMENT_ACKNOWLEDGED",
        object_type="investigation_claim",
        object_id=str(claim.id),
    )
    db.flush()
    return claim
