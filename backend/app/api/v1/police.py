import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.permissions import require_complaint_queue_access, require_io
from app.db.session import get_db
from app.models.case import CaseAssignment, InvestigationCase
from app.models.complaint import (
    Complaint,
    ComplaintInformationRequest,
    ComplaintInternalNote,
    ComplaintStatus,
    ComplaintStatusHistory,
)
from app.models.user import User
from app.schemas.complaint import (
    AcceptComplaintPayload,
    InternalNotePayload,
    InternalNoteResponse,
    LinkedCaseSummary,
    MarkInfoReceivedPayload,
    PoliceComplaintDetail,
    PoliceQueueItem,
    PoliceQueueResponse,
    RejectComplaintPayload,
    RequestInformationPayload,
)

router = APIRouter(prefix="/police", tags=["police"])


def _get_complaint_or_404(db: Session, complaint_id: uuid.UUID) -> Complaint:
    complaint = db.execute(select(Complaint).where(Complaint.id == complaint_id)).scalar_one_or_none()
    if complaint is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found.")
    return complaint


def _generate_case_number(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    for _ in range(10):
        suffix = f"{secrets.randbelow(900000) + 100000}"
        case_no = f"TN-CYB-{year}-{suffix}"
        exists = db.execute(
            select(InvestigationCase.id).where(InvestigationCase.case_number == case_no)
        ).scalar_one_or_none()
        if exists is None:
            return case_no
    raise HTTPException(status_code=500, detail="Could not generate unique case number.")


def _to_police_detail(db: Session, complaint: Complaint) -> PoliceComplaintDetail:
    linked_case = db.execute(
        select(InvestigationCase).where(InvestigationCase.origin_complaint_id == complaint.id)
    ).scalar_one_or_none()
    return PoliceComplaintDetail(
        id=complaint.id,
        reference_number=complaint.reference_number,
        category=complaint.category,
        district=complaint.district,
        status=complaint.status,
        amount_lost=complaint.amount_lost,
        public_status_message=complaint.public_status_message,
        created_at=complaint.created_at,
        updated_at=complaint.updated_at,
        complainant_name=complaint.complainant_name,
        complainant_phone=complaint.complainant_phone,
        complainant_email=complaint.complainant_email,
        address=complaint.address,
        state=complaint.state,
        incident_datetime=complaint.incident_datetime,
        incident_description=complaint.incident_description,
        transaction_id=complaint.transaction_id,
        bank_name=complaint.bank_name,
        account_or_upi=complaint.account_or_upi,
        suspected_identifiers=complaint.suspected_identifiers,
        attachments=complaint.attachments,
        status_history=complaint.status_history,
        information_requests=complaint.information_requests,
        responses=complaint.responses,
        assigned_reviewer_id=complaint.assigned_reviewer_id,
        is_accepted_decision=complaint.is_accepted_decision,
        decision_reason=complaint.decision_reason,
        internal_notes=complaint.internal_notes,
        linked_case=LinkedCaseSummary.model_validate(linked_case) if linked_case else None,
    )


@router.get("/dashboard")
def get_police_dashboard(
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    assigned_cases_count = db.execute(
        select(func.count(CaseAssignment.id)).where(
            CaseAssignment.io_user_id == current_user.id,
            CaseAssignment.is_active.is_(True),
        )
    ).scalar_one()
    pending_queue_count = db.execute(
        select(func.count(Complaint.id)).where(
            Complaint.status.in_(
                [
                    ComplaintStatus.SUBMITTED,
                    ComplaintStatus.UNDER_REVIEW,
                    ComplaintStatus.INFORMATION_RECEIVED,
                ]
            )
        )
    ).scalar_one()
    return {
        "officer_id": str(current_user.id),
        "full_name": current_user.full_name,
        "role": current_user.role.value,
        "assigned_cases_count": assigned_cases_count,
        "pending_queue_count": pending_queue_count,
        "pending_queue_access": True,
    }


@router.get("/complaint-queue", response_model=PoliceQueueResponse)
def get_complaint_review_queue(
    search: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=80),
    status_filter: ComplaintStatus | None = Query(default=None, alias="status"),
    district: str | None = Query(default=None, max_length=100),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(require_complaint_queue_access),
    db: Session = Depends(get_db),
):
    """Separately authorised complaint review queue (no case assignment required)."""
    stmt = select(Complaint)
    count_stmt = select(func.count(Complaint.id))

    filters = []
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Complaint.reference_number.ilike(pattern),
                Complaint.complainant_name.ilike(pattern),
            )
        )
    if category:
        filters.append(Complaint.category == category)
    if status_filter:
        filters.append(Complaint.status == status_filter)
    if district:
        filters.append(Complaint.district.ilike(f"%{district.strip()}%"))

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = db.execute(count_stmt).scalar_one()
    order_col = asc(Complaint.created_at) if sort_order == "asc" else desc(Complaint.created_at)
    rows = (
        db.execute(stmt.order_by(order_col).offset((page - 1) * page_size).limit(page_size))
        .scalars()
        .all()
    )

    return PoliceQueueResponse(
        items=[PoliceQueueItem.model_validate(c, from_attributes=True) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/complaints/{complaint_id}", response_model=PoliceComplaintDetail)
def get_complaint_detail_for_review(
    complaint_id: uuid.UUID,
    current_user: User = Depends(require_complaint_queue_access),
    db: Session = Depends(get_db),
):
    complaint = _get_complaint_or_404(db, complaint_id)
    if complaint.status == ComplaintStatus.SUBMITTED:
        complaint.status = ComplaintStatus.UNDER_REVIEW
        complaint.assigned_reviewer_id = current_user.id
        complaint.public_status_message = "Complaint is under review by an Investigating Officer."
        db.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                from_status=ComplaintStatus.SUBMITTED.value,
                to_status=ComplaintStatus.UNDER_REVIEW.value,
                public_note="Complaint opened for review by authorised officer.",
                is_public_visible=True,
                changed_by_user_id=current_user.id,
            )
        )
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="COMPLAINT_REVIEW_STARTED",
            object_type="complaint",
            object_id=str(complaint.id),
        )
        db.commit()
        db.refresh(complaint)
    return _to_police_detail(db, complaint)


@router.post("/complaints/{complaint_id}/request-information", response_model=PoliceComplaintDetail)
def request_additional_information(
    complaint_id: uuid.UUID,
    payload: RequestInformationPayload,
    current_user: User = Depends(require_complaint_queue_access),
    db: Session = Depends(get_db),
):
    complaint = _get_complaint_or_404(db, complaint_id)
    if complaint.status in {ComplaintStatus.REJECTED_CLOSED, ComplaintStatus.ACCEPTED_FOR_INVESTIGATION}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot request information for a finalized complaint.",
        )

    prev_status = complaint.status.value
    complaint.status = ComplaintStatus.INFORMATION_REQUESTED
    complaint.assigned_reviewer_id = current_user.id
    complaint.public_status_message = "Additional information has been requested by the reviewing officer."

    db.add(
        ComplaintInformationRequest(
            complaint_id=complaint.id,
            requested_by_user_id=current_user.id,
            question_text=payload.question_text.strip(),
        )
    )
    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=prev_status,
            to_status=ComplaintStatus.INFORMATION_REQUESTED.value,
            public_note=f"Information requested: {payload.question_text.strip()}",
            is_public_visible=True,
            changed_by_user_id=current_user.id,
        )
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="COMPLAINT_INFORMATION_REQUESTED",
        object_type="complaint",
        object_id=str(complaint.id),
    )
    db.commit()
    db.refresh(complaint)
    return _to_police_detail(db, complaint)


@router.post("/complaints/{complaint_id}/mark-information-received", response_model=PoliceComplaintDetail)
def mark_information_received(
    complaint_id: uuid.UUID,
    payload: MarkInfoReceivedPayload,
    current_user: User = Depends(require_complaint_queue_access),
    db: Session = Depends(get_db),
):
    complaint = _get_complaint_or_404(db, complaint_id)
    if complaint.status not in {ComplaintStatus.INFORMATION_REQUESTED, ComplaintStatus.INFORMATION_RECEIVED}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Complaint is not awaiting or reviewing additional information.",
        )

    prev_status = complaint.status.value
    complaint.status = ComplaintStatus.UNDER_REVIEW
    complaint.assigned_reviewer_id = current_user.id
    complaint.public_status_message = "Additional information acknowledged; complaint is under review."

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=prev_status,
            to_status=ComplaintStatus.UNDER_REVIEW.value,
            public_note=payload.public_note or "Additional information acknowledged by officer.",
            is_public_visible=True,
            changed_by_user_id=current_user.id,
        )
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="COMPLAINT_INFO_MARKED_RECEIVED",
        object_type="complaint",
        object_id=str(complaint.id),
    )
    db.commit()
    db.refresh(complaint)
    return _to_police_detail(db, complaint)


@router.post(
    "/complaints/{complaint_id}/internal-notes",
    response_model=InternalNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_internal_note(
    complaint_id: uuid.UUID,
    payload: InternalNotePayload,
    current_user: User = Depends(require_complaint_queue_access),
    db: Session = Depends(get_db),
):
    complaint = _get_complaint_or_404(db, complaint_id)
    note = ComplaintInternalNote(
        complaint_id=complaint.id,
        author_user_id=current_user.id,
        note_text=payload.note_text.strip(),
    )
    db.add(note)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="COMPLAINT_INTERNAL_NOTE_ADDED",
        object_type="complaint_internal_note",
        object_id=str(note.id),
    )
    db.commit()
    db.refresh(note)
    return InternalNoteResponse.model_validate(note)


@router.post("/complaints/{complaint_id}/accept", response_model=PoliceComplaintDetail)
def accept_complaint_for_review(
    complaint_id: uuid.UUID,
    payload: AcceptComplaintPayload,
    current_user: User = Depends(require_complaint_queue_access),
    db: Session = Depends(get_db),
):
    """Record acceptance decision without automatically creating an investigation case."""
    complaint = _get_complaint_or_404(db, complaint_id)
    if complaint.status == ComplaintStatus.REJECTED_CLOSED:
        raise HTTPException(status_code=400, detail="Cannot accept a rejected/closed complaint.")

    prev_status = complaint.status.value
    complaint.is_accepted_decision = True
    complaint.assigned_reviewer_id = current_user.id
    if complaint.status != ComplaintStatus.ACCEPTED_FOR_INVESTIGATION:
        complaint.status = ComplaintStatus.UNDER_REVIEW
    complaint.decision_reason = payload.note
    complaint.public_status_message = "Complaint verified and approved for case creation."

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=prev_status,
            to_status=complaint.status.value,
            public_note=payload.note or "Complaint accepted for investigation.",
            is_public_visible=True,
            changed_by_user_id=current_user.id,
        )
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="COMPLAINT_ACCEPTED",
        object_type="complaint",
        object_id=str(complaint.id),
    )
    db.commit()
    db.refresh(complaint)
    return _to_police_detail(db, complaint)


@router.post("/complaints/{complaint_id}/reject", response_model=PoliceComplaintDetail)
def reject_complaint(
    complaint_id: uuid.UUID,
    payload: RejectComplaintPayload,
    current_user: User = Depends(require_complaint_queue_access),
    db: Session = Depends(get_db),
):
    complaint = _get_complaint_or_404(db, complaint_id)
    if complaint.status == ComplaintStatus.ACCEPTED_FOR_INVESTIGATION:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot reject a complaint that already has an investigation case.",
        )

    prev_status = complaint.status.value
    complaint.status = ComplaintStatus.REJECTED_CLOSED
    complaint.assigned_reviewer_id = current_user.id
    complaint.decision_reason = payload.reason.strip()
    complaint.public_status_message = payload.public_explanation.strip()

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=prev_status,
            to_status=ComplaintStatus.REJECTED_CLOSED.value,
            public_note=payload.public_explanation.strip(),
            is_public_visible=True,
            changed_by_user_id=current_user.id,
        )
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="COMPLAINT_REJECTED_CLOSED",
        object_type="complaint",
        object_id=str(complaint.id),
    )
    db.commit()
    db.refresh(complaint)
    return _to_police_detail(db, complaint)


@router.post(
    "/complaints/{complaint_id}/create-case",
    response_model=LinkedCaseSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_investigation_case_from_complaint(
    complaint_id: uuid.UUID,
    current_user: User = Depends(require_complaint_queue_access),
    db: Session = Depends(get_db),
):
    """Explicit CREATE INVESTIGATION CASE action with duplicate prevention."""
    complaint = _get_complaint_or_404(db, complaint_id)
    if complaint.status == ComplaintStatus.REJECTED_CLOSED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot create a case from a rejected complaint.",
        )

    existing_case = db.execute(
        select(InvestigationCase).where(InvestigationCase.origin_complaint_id == complaint.id)
    ).scalar_one_or_none()
    if existing_case is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Investigation case {existing_case.case_number} already exists for this complaint.",
        )

    case_number = _generate_case_number(db)
    new_case = InvestigationCase(
        case_number=case_number,
        origin_complaint_id=complaint.id,
        title=f"{complaint.category} — {complaint.reference_number}",
        category=complaint.category,
        district=complaint.district,
        status="OPEN",
        created_by_user_id=current_user.id,
    )
    db.add(new_case)
    db.flush()

    db.add(
        CaseAssignment(
            case_id=new_case.id,
            io_user_id=current_user.id,
            assigned_by_user_id=current_user.id,
            is_active=True,
        )
    )

    prev_status = complaint.status.value
    complaint.is_accepted_decision = True
    complaint.status = ComplaintStatus.ACCEPTED_FOR_INVESTIGATION
    complaint.assigned_reviewer_id = current_user.id
    complaint.public_status_message = (
        f"Accepted for investigation. Associated case reference: {case_number}."
    )

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=prev_status,
            to_status=ComplaintStatus.ACCEPTED_FOR_INVESTIGATION.value,
            public_note=f"Investigation case {case_number} created.",
            is_public_visible=True,
            changed_by_user_id=current_user.id,
        )
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="INVESTIGATION_CASE_CREATED",
        object_type="case",
        object_id=str(new_case.id),
    )
    db.commit()
    db.refresh(new_case)
    return LinkedCaseSummary.model_validate(new_case)
