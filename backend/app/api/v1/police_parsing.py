import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.permissions import require_io, verify_io_case_access
from app.db.session import get_db
from app.models.evidence import EvidenceRecord
from app.models.parsing import (
    CoverageManifest,
    DuplicateCandidate,
    EvidenceProcessingRun,
    NormalizedEvent,
    ProcessingStatus,
    RejectedRow,
)
from app.models.user import User
from app.schemas.parsing import (
    CoverageManifestResponse,
    DuplicateCandidateResponse,
    MappingPreviewRequest,
    MappingPreviewResponse,
    NormalizedEventResponse,
    ProcessingRunResponse,
    RejectedRowResponse,
    ReviewActionRequest,
    StartProcessingRequest,
)
from app.services.evidence_vault import resolve_vault_file
from app.services.parsing.column_mapper import (
    build_column_mapping_preview,
    detect_best_parser_type,
)
from app.services.parsing.parsers import PARSER_VERSION
from app.services.parsing.readers import read_evidence_table
from app.services.parsing.runner import execute_processing_run
from app.services.intelligence.case_lock import case_lifecycle_lock

router = APIRouter(prefix="/police", tags=["police-parsing"])


def _get_authorized_evidence(db: Session, evidence_id: uuid.UUID, user: User) -> EvidenceRecord:
    record = db.execute(
        select(EvidenceRecord).where(EvidenceRecord.id == evidence_id)
    ).scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    verify_io_case_access(db, record.case_id, user)
    return record


def _get_authorized_run(db: Session, run_id: uuid.UUID, user: User) -> EvidenceProcessingRun:
    run = db.execute(
        select(EvidenceProcessingRun).where(EvidenceProcessingRun.id == run_id)
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="Processing run not found.")
    verify_io_case_access(db, run.case_id, user)
    return run


@router.post("/evidence/{evidence_id}/mapping-preview", response_model=MappingPreviewResponse)
def preview_evidence_mapping(
    evidence_id: uuid.UUID,
    payload: MappingPreviewRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    record = _get_authorized_evidence(db, evidence_id, current_user)
    file_path = resolve_vault_file(record.storage_rel_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Original evidence file missing from vault.")

    ext = Path(record.original_filename).suffix.lower()
    read_res = read_evidence_table(file_path, ext)
    chosen_type = (
        payload.parser_type.value
        if payload.parser_type is not None
        else detect_best_parser_type(read_res.headers, record.evidence_type)
    )
    preview = build_column_mapping_preview(
        chosen_type,
        read_res.headers,
        payload.manual_mapping,
    )

    sample = [
        {k: v for k, v in row.items() if k != "__source_page"}
        for row in read_res.rows[:5]
    ]
    return MappingPreviewResponse(
        evidence_id=record.id,
        format_name=read_res.format_name,
        requires_ocr_review=read_res.requires_ocr_review,
        parser_type=preview.parser_type,
        source_headers=preview.source_headers,
        proposed_mapping=preview.proposed_mapping,
        ambiguous_fields=preview.ambiguous_fields,
        missing_required_fields=preview.missing_required_fields,
        is_ready=preview.is_ready,
        sample_rows=sample,
    )


@router.post(
    "/evidence/{evidence_id}/process",
    response_model=ProcessingRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_evidence_processing(
    evidence_id: uuid.UUID,
    payload: StartProcessingRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    record = _get_authorized_evidence(db, evidence_id, current_user)

    active_run = db.execute(
        select(EvidenceProcessingRun).where(
            EvidenceProcessingRun.evidence_id == record.id,
            EvidenceProcessingRun.status.in_([ProcessingStatus.QUEUED, ProcessingStatus.RUNNING]),
        )
    ).scalar_one_or_none()
    if active_run is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A processing run is already queued or running for this evidence.",
        )

    config_snapshot = {
        "column_mapping": payload.column_mapping or {},
        "default_timezone": payload.default_timezone,
        "default_currency": payload.default_currency,
        "requested_start": payload.requested_start.isoformat() if payload.requested_start else None,
        "requested_end": payload.requested_end.isoformat() if payload.requested_end else None,
    }

    run = EvidenceProcessingRun(
        case_id=record.case_id,
        evidence_id=record.id,
        initiated_by_user_id=current_user.id,
        parser_type=payload.parser_type.value,
        parser_name=f"{payload.parser_type.value}_PARSER",
        parser_version=PARSER_VERSION,
        input_sha256=record.original_sha256,
        status=ProcessingStatus.QUEUED,
        config_snapshot=config_snapshot,
    )
    db.add(run)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="EVIDENCE_PROCESSING_QUEUED",
        object_type="evidence_processing_run",
        object_id=str(run.id),
    )
    db.commit()
    db.refresh(run)

    if payload.run_synchronously:
        execute_processing_run(run.id)
        db.refresh(run)
    else:
        background_tasks.add_task(execute_processing_run, run.id)

    return ProcessingRunResponse.model_validate(run)


@router.get("/evidence/{evidence_id}/processing-runs", response_model=list[ProcessingRunResponse])
def list_evidence_processing_runs(
    evidence_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    record = _get_authorized_evidence(db, evidence_id, current_user)
    runs = (
        db.execute(
            select(EvidenceProcessingRun)
            .where(EvidenceProcessingRun.evidence_id == record.id)
            .order_by(desc(EvidenceProcessingRun.created_at))
        )
        .scalars()
        .all()
    )
    return [ProcessingRunResponse.model_validate(r) for r in runs]


@router.post("/cases/{case_id}/evidence/auto-process-all", response_model=list[ProcessingRunResponse])
def auto_process_all_case_evidence(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    """One-click auto-detection and parsing of all unprocessed structured evidence in a case."""
    verify_io_case_access(db, case_id, current_user)
    ev_records = (
        db.execute(select(EvidenceRecord).where(EvidenceRecord.case_id == case_id))
        .scalars()
        .all()
    )
    created_runs: list[ProcessingRunResponse] = []

    for rec in ev_records:
        ext = Path(rec.original_filename).suffix.lower()
        if ext not in {".csv", ".tsv", ".xlsx", ".json", ".pdf"}:
            continue
        already_done = db.execute(
            select(EvidenceProcessingRun.id).where(
                EvidenceProcessingRun.evidence_id == rec.id,
                EvidenceProcessingRun.status.in_(
                    [ProcessingStatus.COMPLETED, ProcessingStatus.QUEUED, ProcessingStatus.RUNNING]
                ),
            )
        ).scalar_one_or_none()
        if already_done is not None:
            continue

        file_path = resolve_vault_file(rec.storage_rel_path)
        if not file_path.exists():
            continue
        try:
            read_res = read_evidence_table(file_path, ext)
        except Exception:
            continue
        if read_res.requires_ocr_review or not read_res.headers:
            continue

        best_type = detect_best_parser_type(read_res.headers, rec.evidence_type)
        preview = build_column_mapping_preview(best_type, read_res.headers)
        if not preview.is_ready:
            continue

        run = EvidenceProcessingRun(
            case_id=rec.case_id,
            evidence_id=rec.id,
            initiated_by_user_id=current_user.id,
            parser_type=best_type,
            parser_name=f"{best_type}_PARSER",
            parser_version=PARSER_VERSION,
            input_sha256=rec.original_sha256,
            status=ProcessingStatus.QUEUED,
            config_snapshot={"column_mapping": preview.proposed_mapping},
        )
        db.add(run)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="EVIDENCE_PROCESSING_QUEUED",
            object_type="evidence_processing_run",
            object_id=str(run.id),
        )
        db.commit()
        execute_processing_run(run.id)
        db.refresh(run)
        created_runs.append(ProcessingRunResponse.model_validate(run))

    return created_runs


@router.get("/processing-runs/{run_id}", response_model=ProcessingRunResponse)
def get_processing_run(
    run_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    run = _get_authorized_run(db, run_id, current_user)
    return ProcessingRunResponse.model_validate(run)


@router.post("/processing-runs/{run_id}/retry", response_model=ProcessingRunResponse)
def retry_failed_run(
    run_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    run_synchronously: bool = Query(default=False),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    old_run = _get_authorized_run(db, run_id, current_user)
    if old_run.status != ProcessingStatus.FAILED:
        raise HTTPException(status_code=400, detail="Only FAILED processing runs can be retried.")

    new_run = EvidenceProcessingRun(
        case_id=old_run.case_id,
        evidence_id=old_run.evidence_id,
        initiated_by_user_id=current_user.id,
        parser_type=old_run.parser_type,
        parser_name=old_run.parser_name,
        parser_version=old_run.parser_version,
        input_sha256=old_run.input_sha256,
        status=ProcessingStatus.QUEUED,
        config_snapshot=old_run.config_snapshot,
    )
    db.add(new_run)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="EVIDENCE_PROCESSING_RETRIED",
        object_type="evidence_processing_run",
        object_id=str(new_run.id),
    )
    db.commit()
    db.refresh(new_run)

    if run_synchronously:
        execute_processing_run(new_run.id)
        db.refresh(new_run)
    else:
        background_tasks.add_task(execute_processing_run, new_run.id)
    return ProcessingRunResponse.model_validate(new_run)


@router.get("/processing-runs/{run_id}/normalized-events", response_model=list[NormalizedEventResponse])
def list_normalized_events(
    run_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    run = _get_authorized_run(db, run_id, current_user)
    rows = (
        db.execute(
            select(NormalizedEvent)
            .where(NormalizedEvent.processing_run_id == run.id)
            .order_by(NormalizedEvent.source_row_number)
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return [NormalizedEventResponse.model_validate(r) for r in rows]


@router.get("/processing-runs/{run_id}/quarantine", response_model=list[RejectedRowResponse])
def list_quarantined_rows(
    run_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    run = _get_authorized_run(db, run_id, current_user)
    rows = (
        db.execute(
            select(RejectedRow)
            .where(RejectedRow.processing_run_id == run.id)
            .order_by(RejectedRow.source_row_number)
        )
        .scalars()
        .all()
    )
    return [RejectedRowResponse.model_validate(r) for r in rows]


@router.patch("/quarantine/{row_id}", response_model=RejectedRowResponse)
def review_quarantined_row(
    row_id: uuid.UUID,
    payload: ReviewActionRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    row = db.execute(select(RejectedRow).where(RejectedRow.id == row_id)).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Quarantined row not found.")
    case_id = row.case_id
    verify_io_case_access(db, case_id, current_user)
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        row = db.execute(
            select(RejectedRow).where(RejectedRow.id == row_id, RejectedRow.case_id == case_id)
        ).scalar_one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="Quarantined row not found.")
        row.review_status = payload.review_status
        row.review_note = payload.review_note
        row.reviewed_by_user_id = current_user.id
        row.reviewed_at = datetime.now(timezone.utc)
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="QUARANTINE_ROW_REVIEWED",
            object_type="rejected_row",
            object_id=str(row.id),
        )
        db.commit()
        db.refresh(row)
        return RejectedRowResponse.model_validate(row)


@router.get("/processing-runs/{run_id}/duplicates", response_model=list[DuplicateCandidateResponse])
def list_duplicate_candidates(
    run_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    run = _get_authorized_run(db, run_id, current_user)
    rows = (
        db.execute(
            select(DuplicateCandidate).where(DuplicateCandidate.processing_run_id == run.id)
        )
        .scalars()
        .all()
    )
    return [DuplicateCandidateResponse.model_validate(r) for r in rows]


@router.patch("/duplicates/{dup_id}", response_model=DuplicateCandidateResponse)
def review_duplicate_candidate(
    dup_id: uuid.UUID,
    payload: ReviewActionRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    dup = db.execute(
        select(DuplicateCandidate).where(DuplicateCandidate.id == dup_id)
    ).scalar_one_or_none()
    if dup is None:
        raise HTTPException(status_code=404, detail="Duplicate candidate not found.")
    case_id = dup.case_id
    verify_io_case_access(db, case_id, current_user)
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        dup = db.execute(
            select(DuplicateCandidate).where(
                DuplicateCandidate.id == dup_id,
                DuplicateCandidate.case_id == case_id,
            )
        ).scalar_one_or_none()
        if dup is None:
            raise HTTPException(status_code=404, detail="Duplicate candidate not found.")
        dup.review_status = payload.review_status
        dup.reviewed_by_user_id = current_user.id
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="DUPLICATE_CANDIDATE_REVIEWED",
            object_type="duplicate_candidate",
            object_id=str(dup.id),
        )
        db.commit()
        db.refresh(dup)
        return DuplicateCandidateResponse.model_validate(dup)


@router.get("/processing-runs/{run_id}/coverage", response_model=CoverageManifestResponse)
def get_coverage_manifest(
    run_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    run = _get_authorized_run(db, run_id, current_user)
    manifest = db.execute(
        select(CoverageManifest).where(CoverageManifest.processing_run_id == run.id)
    ).scalar_one_or_none()
    if manifest is None:
        raise HTTPException(status_code=404, detail="Coverage manifest not available for this run.")
    return CoverageManifestResponse.model_validate(manifest)
