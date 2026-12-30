"""Report data collector & validator: gathers real Phase 3-7 records for a case."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.session import repeatable_read_only_session
from app.models.apci import (
    AuvEvaluation,
    ClaimAssumption,
    ClaimCounterEvidence,
    InvestigationClaim,
)
from app.models.case import CaseAssignment, CaseStatusHistory, InvestigationCase
from app.models.complaint import Complaint
from app.models.evidence import (
    EvidenceChainEvent,
    EvidenceIntegrityCheck,
    EvidenceRecord,
    EvidenceTransfer,
    EvidenceWorkingCopy,
)
from app.models.intelligence import (
    IntelCorrelation,
    IntelEntity,
    IntelEntityRelationship,
    IntelGuidanceItem,
    IntelIdentityWindow,
    IntelPattern,
)
from app.models.parsing import (
    CoverageManifest,
    DuplicateCandidate,
    EvidenceProcessingRun,
    NormalizedEvent,
    RejectedRow,
)
from app.models.report import ReportType
from app.models.user import User
from app.services.apci.semantic_ceiling import evaluate_semantic_ceiling


def collect_and_validate_report_data(
    db: Session,
    case_id: uuid.UUID,
    report_type: ReportType,
    prepared_by: User,
) -> tuple[dict, list[str]]:
    """Collect report data from a single read-only PostgreSQL snapshot."""
    with repeatable_read_only_session() as snapshot_db:
        return _collect_and_validate_report_data_snapshot(
            snapshot_db, case_id, report_type, prepared_by
        )


def _collect_and_validate_report_data_snapshot(
    db: Session,
    case_id: uuid.UUID,
    report_type: ReportType,
    prepared_by: User,
) -> tuple[dict, list[str]]:
    """Collect authorised case data from Phases 3-7 and validate APCI/evidence integrity."""
    case = db.execute(select(InvestigationCase).where(InvestigationCase.id == case_id)).scalar_one()
    complaint = db.execute(select(Complaint).where(Complaint.id == case.origin_complaint_id)).scalar_one()
    users = {u.id: u for u in db.execute(select(User)).scalars().all()}

    assignments = db.execute(
        select(CaseAssignment).where(CaseAssignment.case_id == case_id)
    ).scalars().all()
    assigned_ios = [
        users[a.io_user_id].full_name
        for a in assignments
        if a.is_active and a.io_user_id in users
    ]

    status_hist = db.execute(
        select(CaseStatusHistory)
        .where(CaseStatusHistory.case_id == case_id)
        .order_by(CaseStatusHistory.created_at)
    ).scalars().all()

    evidence_list = db.execute(
        select(EvidenceRecord)
        .where(EvidenceRecord.case_id == case_id)
        .order_by(EvidenceRecord.created_at)
    ).scalars().all()

    runs = db.execute(
        select(EvidenceProcessingRun)
        .where(EvidenceProcessingRun.case_id == case_id)
        .order_by(EvidenceProcessingRun.created_at)
    ).scalars().all()

    manifests = db.execute(
        select(CoverageManifest).where(CoverageManifest.case_id == case_id)
    ).scalars().all()

    duplicates = db.execute(
        select(DuplicateCandidate).where(DuplicateCandidate.case_id == case_id)
    ).scalars().all()

    rejected_rows = db.execute(
        select(RejectedRow).where(RejectedRow.case_id == case_id)
    ).scalars().all()

    events = db.execute(
        select(NormalizedEvent)
        .where(NormalizedEvent.case_id == case_id)
        .order_by(NormalizedEvent.source_row_number)
        .limit(200)
    ).scalars().all()

    entities = db.execute(
        select(IntelEntity).where(IntelEntity.case_id == case_id)
    ).scalars().all()

    relationships = db.execute(
        select(IntelEntityRelationship)
        .where(IntelEntityRelationship.case_id == case_id)
        .order_by(IntelEntityRelationship.id)
    ).scalars().all()

    windows = db.execute(
        select(IntelIdentityWindow).where(IntelIdentityWindow.case_id == case_id)
    ).scalars().all()

    correlations = db.execute(
        select(IntelCorrelation).where(IntelCorrelation.case_id == case_id)
    ).scalars().all()

    patterns = db.execute(
        select(IntelPattern).where(IntelPattern.case_id == case_id)
    ).scalars().all()

    guidance = db.execute(
        select(IntelGuidanceItem).where(IntelGuidanceItem.case_id == case_id)
    ).scalars().all()

    claims = db.execute(
        select(InvestigationClaim)
        .where(InvestigationClaim.case_id == case_id)
        .order_by(desc(InvestigationClaim.created_at))
    ).scalars().all()

    assumptions = db.execute(
        select(ClaimAssumption).where(ClaimAssumption.case_id == case_id)
    ).scalars().all()

    auv_items = db.execute(
        select(AuvEvaluation)
        .where(AuvEvaluation.case_id == case_id)
        .order_by(desc(AuvEvaluation.auv_score))
    ).scalars().all()

    chain_events = db.execute(
        select(EvidenceChainEvent)
        .where(EvidenceChainEvent.case_id == case_id)
        .order_by(EvidenceChainEvent.created_at)
    ).scalars().all()

    integrity_checks = db.execute(
        select(EvidenceIntegrityCheck)
        .join(EvidenceRecord, EvidenceRecord.id == EvidenceIntegrityCheck.evidence_id)
        .where(EvidenceRecord.case_id == case_id)
        .order_by(EvidenceIntegrityCheck.checked_at)
    ).scalars().all()

    working_copies = db.execute(
        select(EvidenceWorkingCopy).where(EvidenceWorkingCopy.case_id == case_id)
    ).scalars().all()

    transfers = db.execute(
        select(EvidenceTransfer).where(EvidenceTransfer.case_id == case_id)
    ).scalars().all()

    warnings: list[str] = []
    if not evidence_list:
        warnings.append("No evidence records have been uploaded to this case.")
    if not claims and report_type == ReportType.APCI_INTELLIGENCE:
        warnings.append("No APCI Proof-Carrying Claims have been generated yet.")

    # Verify APCI semantic ceilings on all claims before rendering
    validated_claims = []
    for c in claims:
        ceil = evaluate_semantic_ceiling(c.claim_category, c.claim_statement)
        stmt = ceil.corrected_statement if ceil.violated else c.claim_statement
        validated_claims.append(
            {
                "id": str(c.id),
                "title": c.title,
                "category": c.claim_category,
                "claim_type": c.claim_type,
                "proposed_statement": c.proposed_statement,
                "permitted_statement": stmt,
                "semantic_ceiling": c.semantic_ceiling_statement,
                "semantic_ceiling_violated": c.semantic_ceiling_violated or ceil.violated,
                "robustness": c.robustness,
                "robustness_explanation": c.robustness_explanation,
                "coverage_limitations": c.coverage_limitations,
                "version": c.current_version,
                "evidence_links": [
                    {
                        "evidence_id": str(l.evidence_id),
                        "sha256": l.evidence_sha256,
                        "row": l.source_row_number,
                        "page": l.source_page_number,
                        "provenance": l.provenance_note,
                    }
                    for l in c.evidence_links
                ],
                "assumptions": [
                    {
                        "description": a.description,
                        "category": a.category,
                        "status": a.status,
                        "impact_if_false": a.impact_if_false,
                        "history_count": len(a.history),
                    }
                    for a in c.assumptions
                ],
                "sweeps": [
                    {
                        "claim_version": s.claim_version,
                        "resulting_robustness": s.resulting_robustness,
                        "scope_note": s.scope_note,
                        "scenarios": [
                            {
                                "key": sc.scenario_key,
                                "description": sc.scenario_description,
                                "survives": sc.claim_survives,
                                "outcome": sc.outcome_summary,
                            }
                            for sc in s.scenarios
                        ],
                    }
                    for s in c.sweeps
                ],
                "counter_evidence": [
                    {
                        "type": ce.counter_type,
                        "title": ce.title,
                        "description": ce.description,
                        "severity": ce.severity,
                    }
                    for ce in c.counter_evidence
                ],
                "verifications": [
                    {
                        "version": v.claim_version,
                        "passed": v.verification_passed,
                        "output_hash": v.output_hash,
                    }
                    for v in c.verifications
                ],
            }
        )

    snapshot = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "report_type": report_type.value,
        "confidentiality": "RESTRICTED — LAW ENFORCEMENT INVESTIGATION USE ONLY",
        "prepared_by": {
            "user_id": str(prepared_by.id),
            "full_name": prepared_by.full_name,
            "email": prepared_by.email,
            "role": prepared_by.role.value,
        },
        "case": {
            "id": str(case.id),
            "case_number": case.case_number,
            "title": case.title,
            "category": case.category,
            "district": case.district,
            "status": case.status,
            "created_at": case.created_at.isoformat(),
            "origin_complaint_ref": complaint.reference_number,
            "incident_description": complaint.incident_description,
            "assigned_ios": assigned_ios,
        },
        "timeline": [
            {
                "timestamp": h.created_at.isoformat(),
                "event": f"Case status -> {h.to_status}",
                "detail": h.reason or "Status updated",
            }
            for h in status_hist
        ]
        + [
            {
                "timestamp": ev.created_at.isoformat(),
                "event": f"Evidence {ev.evidence_number} received",
                "detail": f"{ev.category.value}/{ev.evidence_type} from {ev.source_organization} (SHA-256: {ev.original_sha256[:16]}...)",
            }
            for ev in evidence_list
        ],
        "evidence": [
            {
                "id": str(ev.id),
                "evidence_number": ev.evidence_number,
                "category": ev.category.value,
                "evidence_type": ev.evidence_type,
                "original_filename": ev.original_filename,
                "sha256": ev.original_sha256,
                "date_received": ev.date_received.isoformat(),
                "source_org": ev.source_organization,
            }
            for ev in evidence_list
        ],
        "processing_runs": [
            {
                "id": str(r.id),
                "parser_type": r.parser_type,
                "status": r.status.value,
                "total_rows": r.total_rows,
                "valid_rows": r.valid_rows,
                "warning_rows": r.warning_rows,
                "quarantined_rows": r.quarantined_rows,
                "duplicate_rows": r.duplicate_rows,
                "format": (r.output_summary or {}).get("format", "—"),
            }
            for r in runs
        ],
        "events_sample": [
            {
                "record_type": e.record_type,
                "row": e.source_row_number,
                "primary": e.primary_identifier_norm or e.primary_identifier_raw or "—",
                "secondary": e.secondary_identifier_norm or e.secondary_identifier_raw or "—",
                "timestamp": e.normalized_timestamp_utc.isoformat()
                if e.normalized_timestamp_utc
                else f"UNCERTAIN ({e.original_timestamp_raw})",
                "amount": f"{e.currency or ''} {e.amount_decimal}" if e.amount_decimal else (e.ip_address_norm or "—"),
            }
            for e in events[:40]
        ],
        "coverage_manifests": [
            {
                "evidence_id": str(m.evidence_id),
                "classification": m.coverage_classification,
                "observed_start": m.observed_start.isoformat() if m.observed_start else "—",
                "observed_end": m.observed_end.isoformat() if m.observed_end else "—",
                "gaps": m.detected_gaps,
                "notes": m.notes,
            }
            for m in manifests
        ],
        "duplicates_count": len(duplicates),
        "quarantined_count": len(rejected_rows),
        "entities": [
            {
                "type": e.entity_type,
                "display_name": e.display_name,
                "confidence": e.confidence_category,
            }
            for e in entities
        ],
        "relationships": [
            {
                "id": str(r.id),
                "type": r.relationship_type,
                "confidence": r.confidence_category,
                "review_status": r.review_status,
                "explanation": r.explanation,
                "limitations": r.limitations,
            }
            for r in relationships
        ],
        "identity_windows": [
            {
                "identifier": w.identifier_value,
                "holder": w.holder_name,
                "valid_from": w.valid_from.isoformat() if w.valid_from else "—",
                "valid_to": w.valid_to.isoformat() if w.valid_to else "Active",
                "reissued_conflict": w.is_reissued_conflict,
                "conflict_note": w.conflict_note,
            }
            for w in windows
        ],
        "correlations": [
            {
                "type": c.correlation_type,
                "title": c.title,
                "grade": c.attribution_grade,
                "explanation": c.explanation,
                "limitations": c.limitations,
                "timezone_uncertain": c.is_timezone_uncertain,
            }
            for c in correlations
        ],
        "patterns": [
            {
                "type": p.pattern_type,
                "title": p.title,
                "explanation": p.explanation,
                "alternatives": p.alternative_explanations,
                "limitations": p.limitations,
            }
            for p in patterns
        ],
        "guidance": [
            {
                "title": g.title,
                "priority": g.priority,
                "status": g.status,
                "action": g.suggested_action,
                "uncertainty": g.missing_or_uncertain,
            }
            for g in guidance
        ],
        "claims": validated_claims,
        "assumptions_summary": [
            {
                "category": a.category,
                "description": a.description,
                "status": a.status,
                "impact": a.impact_if_false,
            }
            for a in assumptions
        ],
        "auv_rankings": [
            {
                "title": a.request_title,
                "score": a.auv_score,
                "priority": a.priority,
                "resolves_blocking": a.resolves_blocking_issue,
                "effort": a.effort_weight,
                "explanation": a.explanation,
                "formula": a.formula_used,
            }
            for a in auv_items
        ],
        "chain_of_custody": [
            {
                "timestamp": ce.created_at.isoformat(),
                "event_type": ce.event_type,
                "description": ce.action_description,
                "sha256": ce.sha256_snapshot[:16] + "..." if ce.sha256_snapshot else "—",
            }
            for ce in chain_events[:50]
        ],
        "integrity_checks": [
            {
                "result": ic.result.value,
                "checked_at": ic.checked_at.isoformat(),
                "expected": ic.expected_sha256[:16] + "...",
            }
            for ic in integrity_checks
        ],
        "working_copies_count": len(working_copies),
        "transfers_count": len(transfers),
    }

    return snapshot, warnings
