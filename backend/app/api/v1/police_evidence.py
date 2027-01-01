import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Literal
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.permissions import require_io, verify_io_case_access
from app.db.session import get_db
from app.models.case import CaseAssignment
from app.models.evidence import (
    EVIDENCE_TYPES_BY_CATEGORY,
    EvidenceCategory,
    EvidenceChainEvent,
    EvidenceIntegrityCheck,
    EvidenceRecord,
    EvidenceTransfer,
    EvidenceWorkingCopy,
    IntegrityResult,
    TransferStatus,
)
from app.models.user import User
from app.services.notifications import notify_case_users
from app.schemas.case_evidence import (
    AcknowledgeTransferRequest,
    CreateWorkingCopyRequest,
    EvidenceChainEventItem,
    EvidenceDetailResponse,
    EvidenceIntegrityCheckItem,
    EvidenceListItem,
    EvidenceTransferItem,
    EvidenceWorkingCopyItem,
    InitiateTransferRequest,
)
from app.services.evidence_vault import (
    CHUNK_SIZE,
    create_working_copy_file,
    ingest_evidence_file,
    resolve_vault_file,
    verify_vault_file_sha256,
)

router = APIRouter(prefix="/police", tags=["police-evidence"])


def _generate_evidence_number(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    for _ in range(10):
        suffix = f"{secrets.randbelow(900000) + 100000}"
        ev_no = f"AEGIS-EVD-{year}-{suffix}"
        exists = db.execute(
            select(EvidenceRecord.id).where(EvidenceRecord.evidence_number == ev_no)
        ).scalar_one_or_none()
        if exists is None:
            return ev_no
    raise HTTPException(status_code=500, detail="Could not generate unique evidence number.")


def _record_chain_event(
    db: Session,
    *,
    evidence_id: uuid.UUID,
    case_id: uuid.UUID,
    event_type: str,
    actor_user_id: uuid.UUID,
    action_description: str,
    source_officer_id: uuid.UUID | None = None,
    destination_officer_id: uuid.UUID | None = None,
    reason: str | None = None,
    sha256_snapshot: str | None = None,
) -> EvidenceChainEvent:
    ev = EvidenceChainEvent(
        evidence_id=evidence_id,
        case_id=case_id,
        event_type=event_type,
        actor_user_id=actor_user_id,
        source_officer_id=source_officer_id,
        destination_officer_id=destination_officer_id,
        action_description=action_description,
        reason=reason,
        sha256_snapshot=sha256_snapshot,
    )
    db.add(ev)
    db.flush()
    return ev


def _get_authorized_evidence(db: Session, evidence_id: uuid.UUID, user: User) -> EvidenceRecord:
    record = db.execute(
        select(EvidenceRecord).where(EvidenceRecord.id == evidence_id)
    ).scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence record not found.")
    verify_io_case_access(db, record.case_id, user)
    return record


@router.get("/cases/{case_id}/evidence", response_model=list[EvidenceListItem])
def list_case_evidence(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = (
        db.execute(
            select(EvidenceRecord)
            .where(EvidenceRecord.case_id == case_id)
            .order_by(desc(EvidenceRecord.created_at))
        )
        .scalars()
        .all()
    )
    return [
        EvidenceListItem(
            id=r.id,
            evidence_number=r.evidence_number,
            case_id=r.case_id,
            title=r.title,
            category=r.category,
            evidence_type=r.evidence_type,
            source_organization=r.source_organization,
            source_reference_number=r.source_reference_number,
            original_filename=r.original_filename,
            detected_mime_type=r.detected_mime_type,
            file_size_bytes=r.file_size_bytes,
            original_sha256=r.original_sha256,
            review_status=r.review_status,
            reviewed_by_user_id=r.reviewed_by_user_id,
            review_note=r.review_note,
            reviewed_at=r.reviewed_at,
            date_received=r.date_received,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post(
    "/cases/{case_id}/evidence",
    response_model=EvidenceDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_case_evidence(
    case_id: uuid.UUID,
    title: str = Form(..., min_length=3, max_length=200),
    category: EvidenceCategory = Form(...),
    evidence_type: str = Form(..., min_length=2, max_length=80),
    description: str = Form(..., min_length=5, max_length=4000),
    source_organization: str = Form(..., min_length=2, max_length=150),
    source_reference_number: str | None = Form(default=None, max_length=120),
    date_received: datetime = Form(...),
    coverage_start: datetime | None = Form(default=None),
    coverage_end: datetime | None = Form(default=None),
    receiving_officer_name: str = Form(..., min_length=2, max_length=150),
    remarks: str | None = Form(default=None, max_length=2000),
    file: UploadFile = File(...),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)

    allowed_types = EVIDENCE_TYPES_BY_CATEGORY.get(category.value, ())
    if evidence_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid evidence type '{evidence_type}' for category {category.value}.",
        )

    vault_meta = await ingest_evidence_file(case_id, file)
    ev_number = _generate_evidence_number(db)

    record = EvidenceRecord(
        evidence_number=ev_number,
        case_id=case_id,
        uploaded_by_user_id=current_user.id,
        title=title.strip(),
        category=category,
        evidence_type=evidence_type,
        description=description.strip(),
        source_organization=source_organization.strip(),
        source_reference_number=source_reference_number.strip() if source_reference_number else None,
        date_received=date_received,
        coverage_start=coverage_start,
        coverage_end=coverage_end,
        receiving_officer_name=receiving_officer_name.strip(),
        remarks=remarks.strip() if remarks else None,
        **vault_meta,
    )
    db.add(record)
    db.flush()

    _record_chain_event(
        db,
        evidence_id=record.id,
        case_id=case_id,
        event_type="EVIDENCE_RECEIVED",
        actor_user_id=current_user.id,
        action_description=f"Evidence received from {record.source_organization} by {record.receiving_officer_name}.",
        sha256_snapshot=record.original_sha256,
    )
    _record_chain_event(
        db,
        evidence_id=record.id,
        case_id=case_id,
        event_type="EVIDENCE_REGISTERED",
        actor_user_id=current_user.id,
        action_description=f"Original file '{record.original_filename}' registered in vault as {ev_number}.",
        sha256_snapshot=record.original_sha256,
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="EVIDENCE_UPLOADED",
        object_type="evidence_record",
        object_id=str(record.id),
    )
    notify_case_users(db, case_id=case_id, event_key=f"evidence:{record.id}:uploaded",
        kind="EVIDENCE_UPLOADED", title="New evidence uploaded",
        body=f"{record.evidence_number}: {record.title}",
        resource_path=f"/police/evidence/{record.id}", actor_user_id=current_user.id)
    notify_case_users(db, case_id=case_id, event_key=f"evidence:{record.id}:review-pending",
        kind="EVIDENCE_REVIEW_PENDING", title="Evidence review pending",
        body=f"{record.evidence_number}: {record.title}",
        resource_path=f"/police/evidence/{record.id}", actor_user_id=current_user.id)
    db.commit()
    db.refresh(record)

    return EvidenceDetailResponse(
        id=record.id,
        evidence_number=record.evidence_number,
        case_id=record.case_id,
        title=record.title,
        category=record.category,
        evidence_type=record.evidence_type,
        source_organization=record.source_organization,
        source_reference_number=record.source_reference_number,
        original_filename=record.original_filename,
        detected_mime_type=record.detected_mime_type,
        file_size_bytes=record.file_size_bytes,
        original_sha256=record.original_sha256,
        review_status=record.review_status,
        reviewed_by_user_id=record.reviewed_by_user_id,
        review_note=record.review_note,
        reviewed_at=record.reviewed_at,
        date_received=record.date_received,
        created_at=record.created_at,
        description=record.description,
        coverage_start=record.coverage_start,
        coverage_end=record.coverage_end,
        receiving_officer_name=record.receiving_officer_name,
        remarks=record.remarks,
        uploaded_by_user_id=record.uploaded_by_user_id,
        integrity_checks=[],
        working_copies=[],
        transfers=[],
    )


@router.get("/evidence/{evidence_id}", response_model=EvidenceDetailResponse)
def get_evidence_detail(
    evidence_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    record = _get_authorized_evidence(db, evidence_id, current_user)
    _record_chain_event(
        db,
        evidence_id=record.id,
        case_id=record.case_id,
        event_type="EVIDENCE_ACCESSED",
        actor_user_id=current_user.id,
        action_description=f"Evidence metadata viewed by {current_user.full_name}.",
        sha256_snapshot=record.original_sha256,
    )
    db.commit()
    db.refresh(record)

    return EvidenceDetailResponse(
        id=record.id,
        evidence_number=record.evidence_number,
        case_id=record.case_id,
        title=record.title,
        category=record.category,
        evidence_type=record.evidence_type,
        source_organization=record.source_organization,
        source_reference_number=record.source_reference_number,
        original_filename=record.original_filename,
        detected_mime_type=record.detected_mime_type,
        file_size_bytes=record.file_size_bytes,
        original_sha256=record.original_sha256,
        review_status=record.review_status,
        reviewed_by_user_id=record.reviewed_by_user_id,
        review_note=record.review_note,
        reviewed_at=record.reviewed_at,
        date_received=record.date_received,
        created_at=record.created_at,
        description=record.description,
        coverage_start=record.coverage_start,
        coverage_end=record.coverage_end,
        receiving_officer_name=record.receiving_officer_name,
        remarks=record.remarks,
        uploaded_by_user_id=record.uploaded_by_user_id,
        integrity_checks=[
            EvidenceIntegrityCheckItem.model_validate(c) for c in record.integrity_checks
        ],
        working_copies=[
            EvidenceWorkingCopyItem.model_validate(w) for w in record.working_copies
        ],
        transfers=[EvidenceTransferItem.model_validate(t) for t in record.transfers],
    )


@router.get("/evidence/{evidence_id}/download")
def download_evidence_original(
    evidence_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    record = _get_authorized_evidence(db, evidence_id, current_user)
    file_path = resolve_vault_file(record.storage_rel_path)
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original evidence file is missing from the vault.",
        )

    _record_chain_event(
        db,
        evidence_id=record.id,
        case_id=record.case_id,
        event_type="EVIDENCE_DOWNLOADED",
        actor_user_id=current_user.id,
        action_description=f"Original file '{record.original_filename}' downloaded by {current_user.full_name}.",
        sha256_snapshot=record.original_sha256,
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="EVIDENCE_DOWNLOADED",
        object_type="evidence_record",
        object_id=str(record.id),
    )
    db.commit()

    def _iterfile():
        with file_path.open("rb") as f:
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                yield chunk

    safe_disp_name = record.original_filename.replace('"', "")
    return StreamingResponse(
        _iterfile(),
        media_type=record.detected_mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_disp_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/evidence/{evidence_id}/verify-integrity", response_model=EvidenceIntegrityCheckItem)
def verify_evidence_integrity(
    evidence_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    record = _get_authorized_evidence(db, evidence_id, current_user)
    result, computed = verify_vault_file_sha256(record.storage_rel_path, record.original_sha256)

    check = EvidenceIntegrityCheck(
        evidence_id=record.id,
        checked_by_user_id=current_user.id,
        expected_sha256=record.original_sha256,
        computed_sha256=computed,
        result=result,
        remarks=(
            "SHA-256 matched the stored original hash. This confirms file bytes match the stored digest only; it does not establish authenticity or chain of custody."
            if result == IntegrityResult.VERIFIED
            else (
                "The computed SHA-256 differs from the original stored hash. Original hash was preserved; investigate the vault copy."
                if result == IntegrityResult.INTEGRITY_MISMATCH
                else "Verification unavailable: the original file could not be read or was not present in the vault."
            )
        ),
    )
    db.add(check)
    db.flush()

    event_type = (
        "INTEGRITY_VERIFIED"
        if result == IntegrityResult.VERIFIED
        else ("INTEGRITY_MISMATCH" if result == IntegrityResult.INTEGRITY_MISMATCH else "MISSING_FILE")
    )
    _record_chain_event(
        db,
        evidence_id=record.id,
        case_id=record.case_id,
        event_type=event_type,
        actor_user_id=current_user.id,
        action_description=f"SHA-256 verification completed with result {result.value}.",
        sha256_snapshot=computed,
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action=f"EVIDENCE_{event_type}",
        object_type="evidence_record",
        object_id=str(record.id),
    )
    db.commit()
    db.refresh(check)
    return EvidenceIntegrityCheckItem.model_validate(check)


class EvidenceReviewRequest(BaseModel):
    status: Literal["REVIEWED", "REQUIRES_FOLLOW_UP"]
    note: str | None = Field(default=None, max_length=2000)


@router.patch("/evidence/{evidence_id}/review")
def review_evidence(evidence_id: uuid.UUID, payload: EvidenceReviewRequest,
                    current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    record = _get_authorized_evidence(db, evidence_id, current_user)
    if payload.status not in {"REVIEWED", "REQUIRES_FOLLOW_UP"}:
        raise HTTPException(status_code=422, detail="Review status must be REVIEWED or REQUIRES_FOLLOW_UP.")
    if payload.status == "REQUIRES_FOLLOW_UP" and not (payload.note and payload.note.strip()):
        raise HTTPException(status_code=422, detail="A note is required when follow-up is needed.")
    record.review_status = payload.status
    record.reviewed_by_user_id = current_user.id
    record.review_note = payload.note.strip() if payload.note else None
    record.reviewed_at = datetime.now(timezone.utc)
    _record_chain_event(db, evidence_id=record.id, case_id=record.case_id,
        event_type="EVIDENCE_REVIEW_UPDATED", actor_user_id=current_user.id,
        action_description=f"Evidence investigator review marked {payload.status}.",
        reason=record.review_note, sha256_snapshot=record.original_sha256)
    record_audit_event(db, actor_user_id=current_user.id, action="EVIDENCE_REVIEW_UPDATED",
        object_type="evidence_record", object_id=str(record.id))
    from app.services.notifications import notify_case_users
    notify_case_users(db, case_id=record.case_id, event_key=f"evidence-review:{record.id}:{record.reviewed_at.isoformat()}",
        kind="INTELLIGENCE_REVIEW_UPDATE", title="Evidence review updated",
        body=f"{record.evidence_number}: {payload.status}", resource_path=f"/police/evidence/{record.id}",
        actor_user_id=current_user.id)
    db.commit(); db.refresh(record)
    return {"id": record.id, "review_status": record.review_status, "reviewed_by_user_id": record.reviewed_by_user_id,
            "review_note": record.review_note, "reviewed_at": record.reviewed_at,
            "original_sha256": record.original_sha256}


@router.post(
    "/evidence/{evidence_id}/working-copy",
    response_model=EvidenceWorkingCopyItem,
    status_code=status.HTTP_201_CREATED,
)
def create_evidence_working_copy(
    evidence_id: uuid.UUID,
    payload: CreateWorkingCopyRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    record = _get_authorized_evidence(db, evidence_id, current_user)
    wc_meta = create_working_copy_file(
        record.storage_rel_path, record.case_id, record.original_filename
    )
    wc = EvidenceWorkingCopy(
        evidence_id=record.id,
        case_id=record.case_id,
        created_by_user_id=current_user.id,
        purpose=payload.purpose.strip(),
        **wc_meta,
    )
    db.add(wc)
    db.flush()

    _record_chain_event(
        db,
        evidence_id=record.id,
        case_id=record.case_id,
        event_type="WORKING_COPY_CREATED",
        actor_user_id=current_user.id,
        action_description=f"Working copy created for: {wc.purpose}",
        sha256_snapshot=wc.working_sha256,
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="EVIDENCE_WORKING_COPY_CREATED",
        object_type="evidence_working_copy",
        object_id=str(wc.id),
    )
    db.commit()
    db.refresh(wc)
    return EvidenceWorkingCopyItem.model_validate(wc)


@router.get("/evidence/{evidence_id}/chain-of-custody", response_model=list[EvidenceChainEventItem])
def get_chain_of_custody(
    evidence_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    record = _get_authorized_evidence(db, evidence_id, current_user)
    events = (
        db.execute(
            select(EvidenceChainEvent)
            .where(EvidenceChainEvent.evidence_id == record.id)
            .order_by(EvidenceChainEvent.created_at)
        )
        .scalars()
        .all()
    )
    return [EvidenceChainEventItem.model_validate(e) for e in events]


@router.post(
    "/evidence/{evidence_id}/transfer",
    response_model=EvidenceTransferItem,
    status_code=status.HTTP_201_CREATED,
)
def initiate_evidence_transfer(
    evidence_id: uuid.UUID,
    payload: InitiateTransferRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    record = _get_authorized_evidence(db, evidence_id, current_user)
    if payload.to_officer_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot transfer evidence to yourself.")

    recipient_assignment = db.execute(
        select(CaseAssignment).where(
            CaseAssignment.case_id == record.case_id,
            CaseAssignment.io_user_id == payload.to_officer_id,
            CaseAssignment.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if recipient_assignment is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Recipient officer must be actively assigned to this case.",
        )

    transfer = EvidenceTransfer(
        evidence_id=record.id,
        case_id=record.case_id,
        from_officer_id=current_user.id,
        to_officer_id=payload.to_officer_id,
        reason=payload.reason.strip(),
        status=TransferStatus.PENDING_ACKNOWLEDGEMENT,
    )
    db.add(transfer)
    db.flush()

    _record_chain_event(
        db,
        evidence_id=record.id,
        case_id=record.case_id,
        event_type="EVIDENCE_TRANSFERRED",
        actor_user_id=current_user.id,
        source_officer_id=current_user.id,
        destination_officer_id=payload.to_officer_id,
        action_description="Evidence custody transfer initiated (awaiting recipient acknowledgement).",
        reason=transfer.reason,
        sha256_snapshot=record.original_sha256,
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="EVIDENCE_TRANSFER_INITIATED",
        object_type="evidence_transfer",
        object_id=str(transfer.id),
    )
    db.commit()
    db.refresh(transfer)
    return EvidenceTransferItem.model_validate(transfer)


@router.post("/evidence/transfers/{transfer_id}/acknowledge", response_model=EvidenceTransferItem)
def acknowledge_evidence_transfer(
    transfer_id: uuid.UUID,
    payload: AcknowledgeTransferRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    transfer = db.execute(
        select(EvidenceTransfer).where(EvidenceTransfer.id == transfer_id)
    ).scalar_one_or_none()
    if transfer is None:
        raise HTTPException(status_code=404, detail="Transfer record not found.")

    verify_io_case_access(db, transfer.case_id, current_user)
    if transfer.to_officer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the designated recipient officer can acknowledge this transfer.",
        )
    if transfer.status == TransferStatus.ACKNOWLEDGED:
        raise HTTPException(status_code=400, detail="Transfer has already been acknowledged.")

    transfer.status = TransferStatus.ACKNOWLEDGED
    transfer.acknowledged_at = datetime.now(timezone.utc)
    transfer.acknowledgement_remarks = payload.remarks.strip() if payload.remarks else None

    record = db.execute(
        select(EvidenceRecord).where(EvidenceRecord.id == transfer.evidence_id)
    ).scalar_one()

    _record_chain_event(
        db,
        evidence_id=transfer.evidence_id,
        case_id=transfer.case_id,
        event_type="TRANSFER_ACKNOWLEDGED",
        actor_user_id=current_user.id,
        source_officer_id=transfer.from_officer_id,
        destination_officer_id=current_user.id,
        action_description="Recipient officer acknowledged evidence custody transfer.",
        reason=transfer.acknowledgement_remarks,
        sha256_snapshot=record.original_sha256,
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="EVIDENCE_TRANSFER_ACKNOWLEDGED",
        object_type="evidence_transfer",
        object_id=str(transfer.id),
    )
    db.commit()
    db.refresh(transfer)
    return EvidenceTransferItem.model_validate(transfer)
