"""Background processing runner, duplicate detector, and coverage manifest builder."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.permissions import verify_io_case_access
from app.db.session import SessionLocal
from app.models.evidence import EvidenceRecord, EvidenceWorkingCopy
from app.models.parsing import (
    CoverageManifest,
    DuplicateCandidate,
    EvidenceProcessingRun,
    NormalizedEvent,
    ProcessingStatus,
    RejectedRow,
)
from app.models.user import User, UserRole
from app.services.evidence_vault import create_working_copy_file, resolve_vault_file
from app.services.parsing.column_mapper import CANONICAL_FIELDS, build_column_mapping_preview
from app.services.parsing.parsers import PARSER_VERSION, parse_row
from app.services.parsing.readers import read_evidence_table
from app.services.intelligence.case_lock import case_lifecycle_lock

GAP_THRESHOLD_HOURS = 48.0


def execute_processing_run(run_id) -> None:
    """Execute a queued processing run inside a dedicated DB session (safe for BackgroundTasks)."""
    original_db: Session = SessionLocal()
    db = original_db
    lifecycle_context = None
    lifecycle_lock_held = False
    try:
        run = db.execute(
            select(EvidenceProcessingRun).where(EvidenceProcessingRun.id == run_id)
        ).scalar_one_or_none()
        if run is None or run.status in {ProcessingStatus.CANCELLED, ProcessingStatus.COMPLETED}:
            return

        lifecycle_context = case_lifecycle_lock(db, run.case_id)
        db = lifecycle_context.__enter__()
        lifecycle_lock_held = True
        # Re-read only after serialization; another task may have completed or
        # cancelled this queued run while it waited for the case lock.
        run = db.execute(
            select(EvidenceProcessingRun).where(EvidenceProcessingRun.id == run_id)
        ).scalar_one_or_none()
        if run is None or run.status in {ProcessingStatus.CANCELLED, ProcessingStatus.COMPLETED}:
            return
        initiator = db.get(User, run.initiated_by_user_id)
        if initiator is None or initiator.role != UserRole.IO or not initiator.is_active:
            raise PermissionError("Processing run initiator is no longer an active IO.")
        verify_io_case_access(db, run.case_id, initiator)

        run.status = ProcessingStatus.RUNNING
        run.started_at = datetime.now(timezone.utc)
        db.commit()

        evidence = db.execute(
            select(EvidenceRecord).where(EvidenceRecord.id == run.evidence_id)
        ).scalar_one()

        # Always operate on a working copy (never alter original)
        wc_meta = create_working_copy_file(
            evidence.storage_rel_path, evidence.case_id, evidence.original_filename
        )
        wc = EvidenceWorkingCopy(
            evidence_id=evidence.id,
            case_id=evidence.case_id,
            created_by_user_id=run.initiated_by_user_id,
            purpose=f"Automated parsing run {run.id}",
            **wc_meta,
        )
        db.add(wc)
        db.flush()
        run.working_copy_id = wc.id

        wc_path = resolve_vault_file(wc.storage_rel_path)
        ext = Path(evidence.original_filename).suffix.lower()
        read_res = read_evidence_table(wc_path, ext)

        if read_res.requires_ocr_review:
            run.status = ProcessingStatus.FAILED
            run.error_message = (
                "Scanned PDF detected with insufficient extractable text; "
                "marked for OCR / manual review without inventing data."
            )
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            return

        cfg = run.config_snapshot or {}
        manual_mapping = cfg.get("column_mapping") or {}
        preview = build_column_mapping_preview(run.parser_type, read_res.headers, manual_mapping)
        if not preview.is_ready:
            raise ValueError(
                f"Column mapping incomplete. Missing: {preview.missing_required_fields}; "
                f"Ambiguous: {list(preview.ambiguous_fields.keys())}"
            )

        default_tz = cfg.get("default_timezone")
        default_curr = cfg.get("default_currency")
        req_start_str = cfg.get("requested_start")
        req_end_str = cfg.get("requested_end")
        req_start = datetime.fromisoformat(req_start_str) if req_start_str else None
        req_end = datetime.fromisoformat(req_end_str) if req_end_str else None

        # Preload existing events in this case of same record_type for cross-import duplicate detection
        existing_fp_rows = db.execute(
            select(NormalizedEvent.id, NormalizedEvent.evidence_id, NormalizedEvent.fingerprint)
            .where(
                NormalizedEvent.case_id == run.case_id,
                NormalizedEvent.record_type == run.parser_type,
                NormalizedEvent.processing_run_id != run.id,
            )
        ).all()
        existing_fp_map: dict[str, tuple] = {}
        for eid, evd_id, fp in existing_fp_rows:
            existing_fp_map.setdefault(fp, (eid, evd_id))

        in_run_fp_map: dict[str, tuple] = {}
        valid_count = 0
        warning_count = 0
        quarantined_count = 0
        duplicate_count = 0
        observed_timestamps: list[datetime] = []

        for idx, raw_row in enumerate(read_res.rows, start=1):
            parsed = parse_row(
                run.parser_type,
                raw_row,
                idx,
                preview.proposed_mapping,
                default_timezone=default_tz,
                default_currency=default_curr,
            )
            if parsed.validation_status == "QUARANTINED":
                quarantined_count += 1
                db.add(
                    RejectedRow(
                        case_id=run.case_id,
                        evidence_id=run.evidence_id,
                        processing_run_id=run.id,
                        source_row_number=parsed.source_row_number,
                        original_row_data=parsed.original_row_data,
                        validation_errors=parsed.validation_errors,
                        warning_messages=parsed.warning_messages,
                    )
                )
                continue

            if parsed.validation_status == "VALID_WITH_WARNINGS":
                warning_count += 1
            else:
                valid_count += 1

            if parsed.normalized_timestamp_utc is not None:
                observed_timestamps.append(parsed.normalized_timestamp_utc)

            ev = NormalizedEvent(
                case_id=run.case_id,
                evidence_id=run.evidence_id,
                processing_run_id=run.id,
                record_type=run.parser_type,
                source_row_number=parsed.source_row_number,
                source_page_number=parsed.source_page_number,
                source_record_id=parsed.source_record_id,
                validation_status=parsed.validation_status,
                warning_messages=parsed.warning_messages,
                original_timestamp_raw=parsed.original_timestamp_raw,
                original_timezone_raw=parsed.original_timezone_raw,
                normalized_timestamp_utc=parsed.normalized_timestamp_utc,
                timestamp_uncertain=parsed.timestamp_uncertain,
                timezone_assumption=parsed.timezone_assumption,
                primary_identifier_raw=parsed.primary_identifier_raw,
                primary_identifier_norm=parsed.primary_identifier_norm,
                secondary_identifier_raw=parsed.secondary_identifier_raw,
                secondary_identifier_norm=parsed.secondary_identifier_norm,
                amount_raw=parsed.amount_raw,
                amount_decimal=parsed.amount_decimal,
                currency=parsed.currency,
                ip_address_raw=parsed.ip_address_raw,
                ip_address_norm=parsed.ip_address_norm,
                source_port=parsed.source_port,
                dest_ip_norm=parsed.dest_ip_norm,
                dest_port=parsed.dest_port,
                latitude=parsed.latitude,
                longitude=parsed.longitude,
                fingerprint=parsed.fingerprint,
                normalized_payload=parsed.normalized_payload,
                original_row_data=parsed.original_row_data,
            )
            db.add(ev)
            db.flush()

            # Non-destructive duplicate detection
            if parsed.fingerprint in in_run_fp_map:
                matched_id, matched_evd = in_run_fp_map[parsed.fingerprint]
                duplicate_count += 1
                db.add(
                    DuplicateCandidate(
                        case_id=run.case_id,
                        processing_run_id=run.id,
                        event_id=ev.id,
                        matched_event_id=matched_id,
                        evidence_id=run.evidence_id,
                        matched_evidence_id=matched_evd,
                        duplicate_kind="EXACT_DUPLICATE",
                        matching_basis="Identical canonical fingerprint within same import",
                        fingerprint=parsed.fingerprint,
                    )
                )
            elif parsed.fingerprint in existing_fp_map:
                matched_id, matched_evd = existing_fp_map[parsed.fingerprint]
                duplicate_count += 1
                db.add(
                    DuplicateCandidate(
                        case_id=run.case_id,
                        processing_run_id=run.id,
                        event_id=ev.id,
                        matched_event_id=matched_id,
                        evidence_id=run.evidence_id,
                        matched_evidence_id=matched_evd,
                        duplicate_kind="EXACT_DUPLICATE",
                        matching_basis="Identical canonical fingerprint across case imports",
                        fingerprint=parsed.fingerprint,
                    )
                )
            else:
                in_run_fp_map[parsed.fingerprint] = (ev.id, run.evidence_id)

        # Coverage Manifest & Gap Detection
        observed_timestamps.sort()
        obs_start = observed_timestamps[0] if observed_timestamps else None
        obs_end = observed_timestamps[-1] if observed_timestamps else None
        gaps: list[dict] = []

        if req_start and obs_start and (obs_start - req_start) > timedelta(hours=GAP_THRESHOLD_HOURS):
            gaps.append(
                {
                    "gap_start": req_start.isoformat(),
                    "gap_end": obs_start.isoformat(),
                    "duration_hours": round((obs_start - req_start).total_seconds() / 3600, 1),
                    "basis": "Missing leading interval vs requested start",
                }
            )
        for i in range(1, len(observed_timestamps)):
            diff = observed_timestamps[i] - observed_timestamps[i - 1]
            if diff > timedelta(hours=GAP_THRESHOLD_HOURS):
                gaps.append(
                    {
                        "gap_start": observed_timestamps[i - 1].isoformat(),
                        "gap_end": observed_timestamps[i].isoformat(),
                        "duration_hours": round(diff.total_seconds() / 3600, 1),
                        "basis": "Internal multi-day gap between observed events",
                    }
                )
        if req_end and obs_end and (req_end - obs_end) > timedelta(hours=GAP_THRESHOLD_HOURS):
            gaps.append(
                {
                    "gap_start": obs_end.isoformat(),
                    "gap_end": req_end.isoformat(),
                    "duration_hours": round((req_end - obs_end).total_seconds() / 3600, 1),
                    "basis": "Missing trailing interval vs requested end",
                }
            )

        if not observed_timestamps:
            cov_class = "UNKNOWN_COVERAGE"
        elif gaps:
            cov_class = "EXPLICIT_GAPS_DETECTED"
        elif req_start and req_end:
            cov_class = "CONFIRMED_COVERAGE"
        else:
            cov_class = "OBSERVED_RANGE_ONLY"

        missing_req_cols = [
            f for f in CANONICAL_FIELDS[run.parser_type]["required"] if f not in preview.proposed_mapping
        ]

        manifest = CoverageManifest(
            case_id=run.case_id,
            evidence_id=run.evidence_id,
            processing_run_id=run.id,
            parser_version=PARSER_VERSION,
            requested_start=req_start,
            requested_end=req_end,
            observed_start=obs_start,
            observed_end=obs_end,
            coverage_classification=cov_class,
            total_rows=len(read_res.rows),
            valid_rows=valid_count,
            warning_rows=warning_count,
            quarantined_rows=quarantined_count,
            duplicate_rows=duplicate_count,
            missing_required_fields=missing_req_cols,
            detected_gaps=gaps,
            notes="Missing records do not prove absence of activity.",
        )
        db.add(manifest)

        run.total_rows = len(read_res.rows)
        run.valid_rows = valid_count
        run.warning_rows = warning_count
        run.quarantined_rows = quarantined_count
        run.duplicate_rows = duplicate_count
        run.status = ProcessingStatus.COMPLETED
        run.completed_at = datetime.now(timezone.utc)
        run.output_summary = {
            "format": read_res.format_name,
            "coverage_classification": cov_class,
            "gap_count": len(gaps),
            "mapping_used": preview.proposed_mapping,
        }
        record_audit_event(
            db,
            actor_user_id=run.initiated_by_user_id,
            action="EVIDENCE_PROCESSING_COMPLETED",
            object_type="evidence_processing_run",
            object_id=str(run.id),
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        failed_run = db.execute(
            select(EvidenceProcessingRun).where(EvidenceProcessingRun.id == run_id)
        ).scalar_one_or_none()
        if failed_run is not None:
            failed_run.status = ProcessingStatus.FAILED
            failed_run.error_message = str(exc)[:2000]
            failed_run.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        try:
            if lifecycle_lock_held and lifecycle_context is not None:
                lifecycle_context.__exit__(None, None, None)
        finally:
            try:
                db.close()
            finally:
                if db is not original_db:
                    original_db.close()
