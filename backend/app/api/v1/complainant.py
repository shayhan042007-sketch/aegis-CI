import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.permissions import require_complainant
from app.db.session import get_db
from app.models.complaint import (
    COMPLAINT_CATEGORIES,
    Complaint,
    ComplaintAttachment,
    ComplaintInformationRequest,
    ComplaintResponse,
    ComplaintStatus,
    ComplaintStatusHistory,
)
from app.models.user import User
from app.schemas.auth import UserPublicResponse
from app.schemas.complaint import (
    AttachmentPublicResponse,
    ComplainantComplaintDetail,
    ComplainantComplaintSummary,
    ComplainantDashboardResponse,
    ComplainantResponseCreateRequest,
    ComplaintCreateRequest,
    ComplaintResponsePublicDTO,
)
from app.services.storage import save_complaint_attachment

router = APIRouter(prefix="/complainant", tags=["complainant"])


def _generate_reference_number(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    for _ in range(10):
        suffix = f"{secrets.randbelow(900000) + 100000}"
        ref = f"AEGIS-CMP-{year}-{suffix}"
        exists = db.execute(select(Complaint.id).where(Complaint.reference_number == ref)).scalar_one_or_none()
        if exists is None:
            return ref
    raise HTTPException(status_code=500, detail="Could not generate unique reference number.")


def _get_owned_complaint(db: Session, complaint_id: uuid.UUID, user: User) -> Complaint:
    complaint = db.execute(select(Complaint).where(Complaint.id == complaint_id)).scalar_one_or_none()
    if complaint is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found.")
    if complaint.complainant_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to access this complaint.",
        )
    return complaint


def _to_complainant_detail(complaint: Complaint) -> ComplainantComplaintDetail:
    public_history = [h for h in complaint.status_history if h.is_public_visible]
    return ComplainantComplaintDetail(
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
        status_history=public_history,
        information_requests=complaint.information_requests,
        responses=complaint.responses,
    )


@router.get("/profile", response_model=UserPublicResponse)
def get_complainant_profile(current_user: User = Depends(require_complainant)):
    phone = current_user.complainant_profile.phone_number if current_user.complainant_profile else None
    return UserPublicResponse(
        id=current_user.id,
        full_name=current_user.full_name,
        email=current_user.email,
        role=current_user.role,
        is_active=current_user.is_active,
        last_login_at=current_user.last_login_at,
        created_at=current_user.created_at,
        phone_number=phone,
    )


@router.get("/dashboard", response_model=ComplainantDashboardResponse)
def get_complainant_dashboard(
    current_user: User = Depends(require_complainant),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Complaint)
        .where(Complaint.complainant_id == current_user.id)
        .order_by(desc(Complaint.updated_at))
    ).scalars().all()

    return ComplainantDashboardResponse(
        total_submitted=len(rows),
        awaiting_review=sum(1 for c in rows if c.status == ComplaintStatus.SUBMITTED),
        info_required=sum(1 for c in rows if c.status == ComplaintStatus.INFORMATION_REQUESTED),
        under_review=sum(
            1
            for c in rows
            if c.status in {ComplaintStatus.UNDER_REVIEW, ComplaintStatus.INFORMATION_RECEIVED}
        ),
        recent_complaints=[ComplainantComplaintSummary.model_validate(c) for c in rows[:5]],
    )


@router.post("/complaints", response_model=ComplainantComplaintDetail, status_code=status.HTTP_201_CREATED)
def submit_complaint(
    payload: ComplaintCreateRequest,
    current_user: User = Depends(require_complainant),
    db: Session = Depends(get_db),
):
    if payload.category not in COMPLAINT_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid complaint category.",
        )

    if payload.idempotency_key:
        existing = db.execute(
            select(Complaint).where(
                Complaint.complainant_id == current_user.id,
                Complaint.idempotency_key == payload.idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return _to_complainant_detail(existing)

    profile_phone = (
        current_user.complainant_profile.phone_number
        if current_user.complainant_profile
        else "+91-00000-00000"
    )
    ref = _generate_reference_number(db)

    complaint = Complaint(
        reference_number=ref,
        complainant_id=current_user.id,
        idempotency_key=payload.idempotency_key,
        complainant_name=(payload.complainant_name or current_user.full_name).strip(),
        complainant_phone=(payload.complainant_phone or profile_phone).strip(),
        complainant_email=current_user.email,
        address=payload.address.strip(),
        district=payload.district.strip(),
        state=payload.state.strip(),
        category=payload.category,
        incident_datetime=payload.incident_datetime,
        incident_description=payload.incident_description.strip(),
        amount_lost=payload.amount_lost,
        transaction_id=payload.transaction_id.strip() if payload.transaction_id else None,
        bank_name=payload.bank_name.strip() if payload.bank_name else None,
        account_or_upi=payload.account_or_upi.strip() if payload.account_or_upi else None,
        suspected_identifiers=payload.suspected_identifiers.strip()
        if payload.suspected_identifiers
        else None,
        status=ComplaintStatus.SUBMITTED,
        public_status_message="Complaint received and pending police verification.",
    )
    db.add(complaint)
    db.flush()

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=None,
            to_status=ComplaintStatus.SUBMITTED.value,
            public_note="Complaint submitted and reference number issued.",
            is_public_visible=True,
            changed_by_user_id=current_user.id,
        )
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="COMPLAINT_SUBMITTED",
        object_type="complaint",
        object_id=str(complaint.id),
    )
    db.commit()
    db.refresh(complaint)
    return _to_complainant_detail(complaint)


@router.get("/complaints", response_model=list[ComplainantComplaintSummary])
def list_my_complaints(
    current_user: User = Depends(require_complainant),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Complaint)
        .where(Complaint.complainant_id == current_user.id)
        .order_by(desc(Complaint.created_at))
    ).scalars().all()
    return [ComplainantComplaintSummary.model_validate(c) for c in rows]


@router.get("/complaints/{complaint_id}", response_model=ComplainantComplaintDetail)
def get_my_complaint_detail(
    complaint_id: uuid.UUID,
    current_user: User = Depends(require_complainant),
    db: Session = Depends(get_db),
):
    complaint = _get_owned_complaint(db, complaint_id, current_user)
    return _to_complainant_detail(complaint)


@router.post(
    "/complaints/{complaint_id}/attachments",
    response_model=AttachmentPublicResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_complaint_attachment(
    complaint_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(require_complainant),
    db: Session = Depends(get_db),
):
    complaint = _get_owned_complaint(db, complaint_id, current_user)
    if complaint.status == ComplaintStatus.REJECTED_CLOSED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot upload attachments to a closed complaint.",
        )

    meta = await save_complaint_attachment(complaint.id, file)
    attachment = ComplaintAttachment(
        complaint_id=complaint.id,
        uploaded_by_user_id=current_user.id,
        **meta,
    )
    db.add(attachment)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="COMPLAINT_ATTACHMENT_UPLOADED",
        object_type="complaint_attachment",
        object_id=str(attachment.id),
    )
    db.commit()
    db.refresh(attachment)
    return AttachmentPublicResponse.model_validate(attachment)


@router.post(
    "/complaints/{complaint_id}/responses",
    response_model=ComplaintResponsePublicDTO,
    status_code=status.HTTP_201_CREATED,
)
def submit_additional_information_response(
    complaint_id: uuid.UUID,
    payload: ComplainantResponseCreateRequest,
    current_user: User = Depends(require_complainant),
    db: Session = Depends(get_db),
):
    complaint = _get_owned_complaint(db, complaint_id, current_user)
    if complaint.status == ComplaintStatus.REJECTED_CLOSED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot respond to a closed complaint.",
        )

    if payload.info_request_id:
        req = db.execute(
            select(ComplaintInformationRequest).where(
                ComplaintInformationRequest.id == payload.info_request_id,
                ComplaintInformationRequest.complaint_id == complaint.id,
            )
        ).scalar_one_or_none()
        if req is None:
            raise HTTPException(status_code=404, detail="Information request not found.")
        req.is_resolved = True
    else:
        open_reqs = db.execute(
            select(ComplaintInformationRequest).where(
                ComplaintInformationRequest.complaint_id == complaint.id,
                ComplaintInformationRequest.is_resolved.is_(False),
            )
        ).scalars().all()
        for req in open_reqs:
            req.is_resolved = True

    resp = ComplaintResponse(
        complaint_id=complaint.id,
        info_request_id=payload.info_request_id,
        responder_user_id=current_user.id,
        response_text=payload.response_text.strip(),
    )
    db.add(resp)

    prev_status = complaint.status.value
    if complaint.status == ComplaintStatus.INFORMATION_REQUESTED:
        complaint.status = ComplaintStatus.INFORMATION_RECEIVED
        complaint.public_status_message = "Additional information received; pending officer review."
        db.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                from_status=prev_status,
                to_status=ComplaintStatus.INFORMATION_RECEIVED.value,
                public_note="Complainant submitted requested information.",
                is_public_visible=True,
                changed_by_user_id=current_user.id,
            )
        )

    db.flush()
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="COMPLAINT_INFO_RESPONSE_SUBMITTED",
        object_type="complaint",
        object_id=str(complaint.id),
    )
    db.commit()
    db.refresh(resp)
    return ComplaintResponsePublicDTO.model_validate(resp)
