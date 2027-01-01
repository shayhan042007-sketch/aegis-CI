import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.permissions import require_io, verify_io_case_access
from app.db.session import get_db
from app.models.case import (
    CaseAssignment,
    CaseInvestigationNote,
    CaseStatus,
    CaseStatusHistory,
    InvestigationCase,
)
from app.models.complaint import Complaint
from app.models.evidence import EvidenceRecord
from app.models.user import User
from app.services.notifications import notify_case_users
from app.schemas.case_evidence import (
    CaseAssignmentItem,
    CaseDashboardResponse,
    CaseDetailResponse,
    CaseInvestigationNoteItem,
    CaseListItem,
    CaseListResponse,
    CaseNoteCreateRequest,
    CaseStatusHistoryItem,
    CaseStatusUpdateRequest,
)

router = APIRouter(prefix="/police/cases", tags=["police-cases"])


def _build_case_list_item(db: Session, c: InvestigationCase) -> CaseListItem:
    comp_ref = db.execute(
        select(Complaint.reference_number).where(Complaint.id == c.origin_complaint_id)
    ).scalar_one()
    io_names = (
        db.execute(
            select(User.full_name)
            .join(CaseAssignment, CaseAssignment.io_user_id == User.id)
            .where(CaseAssignment.case_id == c.id, CaseAssignment.is_active.is_(True))
        )
        .scalars()
        .all()
    )
    return CaseListItem(
        id=c.id,
        case_number=c.case_number,
        origin_complaint_id=c.origin_complaint_id,
        origin_complaint_ref=comp_ref,
        title=c.title,
        category=c.category,
        district=c.district,
        status=c.status,
        assigned_io_names=list(io_names),
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


@router.get("/dashboard", response_model=CaseDashboardResponse)
def get_case_dashboard(
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    assigned_cases = (
        db.execute(
            select(InvestigationCase)
            .join(CaseAssignment, CaseAssignment.case_id == InvestigationCase.id)
            .where(
                CaseAssignment.io_user_id == current_user.id,
                CaseAssignment.is_active.is_(True),
            )
            .order_by(desc(InvestigationCase.updated_at))
        )
        .scalars()
        .all()
    )

    return CaseDashboardResponse(
        total_assigned=len(assigned_cases),
        newly_assigned=sum(1 for c in assigned_cases if c.status == CaseStatus.OPEN.value),
        under_investigation=sum(
            1 for c in assigned_cases if c.status == CaseStatus.UNDER_INVESTIGATION.value
        ),
        awaiting_evidence=sum(
            1 for c in assigned_cases if c.status == CaseStatus.EVIDENCE_COLLECTION.value
        ),
        requiring_attention=sum(
            1
            for c in assigned_cases
            if c.status in {CaseStatus.ANALYSIS_PENDING.value, CaseStatus.ON_HOLD.value}
        ),
        recent_cases=[_build_case_list_item(db, c) for c in assigned_cases[:5]],
    )


@router.get("", response_model=CaseListResponse)
def list_assigned_cases(
    search: str | None = Query(default=None, max_length=120),
    status_filter: CaseStatus | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None, max_length=80),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    base_filter = [
        CaseAssignment.io_user_id == current_user.id,
        CaseAssignment.is_active.is_(True),
    ]
    if search:
        pattern = f"%{search.strip()}%"
        base_filter.append(
            or_(
                InvestigationCase.case_number.ilike(pattern),
                InvestigationCase.title.ilike(pattern),
            )
        )
    if status_filter:
        base_filter.append(InvestigationCase.status == status_filter.value)
    if category:
        base_filter.append(InvestigationCase.category == category)

    total = db.execute(
        select(func.count(InvestigationCase.id))
        .join(CaseAssignment, CaseAssignment.case_id == InvestigationCase.id)
        .where(*base_filter)
    ).scalar_one()

    order_col = (
        asc(InvestigationCase.updated_at)
        if sort_order == "asc"
        else desc(InvestigationCase.updated_at)
    )
    rows = (
        db.execute(
            select(InvestigationCase)
            .join(CaseAssignment, CaseAssignment.case_id == InvestigationCase.id)
            .where(*base_filter)
            .order_by(order_col)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )

    return CaseListResponse(
        items=[_build_case_list_item(db, c) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{case_id}", response_model=CaseDetailResponse)
def get_case_workspace(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    case = verify_io_case_access(db, case_id, current_user)
    comp = db.execute(
        select(Complaint).where(Complaint.id == case.origin_complaint_id)
    ).scalar_one()

    user_map = {
        u.id: u
        for u in db.execute(select(User)).scalars().all()
    }

    assignment_items = [
        CaseAssignmentItem(
            id=a.id,
            io_user_id=a.io_user_id,
            io_full_name=user_map[a.io_user_id].full_name if a.io_user_id in user_map else "Unknown",
            io_email=user_map[a.io_user_id].email if a.io_user_id in user_map else "",
            assigned_by_user_id=a.assigned_by_user_id,
            assignment_reason=a.assignment_reason,
            is_active=a.is_active,
            assigned_at=a.assigned_at,
            unassigned_at=a.unassigned_at,
            unassigned_reason=a.unassigned_reason,
        )
        for a in case.assignments
    ]

    note_items = [
        CaseInvestigationNoteItem(
            id=n.id,
            author_user_id=n.author_user_id,
            author_name=user_map[n.author_user_id].full_name if n.author_user_id in user_map else "Officer",
            category=n.category,
            note_text=n.note_text,
            created_at=n.created_at,
        )
        for n in case.investigation_notes
    ]

    evidence_count = db.execute(
        select(func.count(EvidenceRecord.id)).where(EvidenceRecord.case_id == case.id)
    ).scalar_one()

    return CaseDetailResponse(
        id=case.id,
        case_number=case.case_number,
        origin_complaint_id=case.origin_complaint_id,
        origin_complaint_ref=comp.reference_number,
        origin_complaint_summary=comp.incident_description,
        title=case.title,
        category=case.category,
        district=case.district,
        status=case.status,
        status_reason=case.status_reason,
        created_by_user_id=case.created_by_user_id,
        created_at=case.created_at,
        updated_at=case.updated_at,
        assignments=assignment_items,
        status_history=[CaseStatusHistoryItem.model_validate(h) for h in case.status_history],
        investigation_notes=note_items,
        evidence_count=evidence_count,
    )


@router.patch("/{case_id}/status", response_model=CaseStatusHistoryItem)
def update_case_status(
    case_id: uuid.UUID,
    payload: CaseStatusUpdateRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    case = verify_io_case_access(db, case_id, current_user)
    if payload.status in {CaseStatus.ON_HOLD, CaseStatus.CLOSED}:
        if not payload.reason or len(payload.reason.strip()) < 5:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A reason (minimum 5 characters) is required when placing a case on hold or closing it.",
            )

    prev_status = case.status
    case.status = payload.status.value
    case.status_reason = payload.reason.strip() if payload.reason else None

    hist = CaseStatusHistory(
        case_id=case.id,
        from_status=prev_status,
        to_status=payload.status.value,
        reason=case.status_reason,
        changed_by_user_id=current_user.id,
    )
    db.add(hist)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="CASE_STATUS_UPDATED",
        object_type="case",
        object_id=str(case.id),
    )
    notify_case_users(db, case_id=case.id, event_key=f"case-status:{hist.id}", kind="CASE_UPDATE",
        title="Case status updated", body=f"{case.case_number}: {prev_status} → {case.status}",
        resource_path=f"/police/cases/{case.id}", actor_user_id=current_user.id)
    db.commit()
    db.refresh(hist)
    return CaseStatusHistoryItem.model_validate(hist)


@router.post("/{case_id}/notes", response_model=CaseInvestigationNoteItem, status_code=status.HTTP_201_CREATED)
def add_case_investigation_note(
    case_id: uuid.UUID,
    payload: CaseNoteCreateRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    case = verify_io_case_access(db, case_id, current_user)
    note = CaseInvestigationNote(
        case_id=case.id,
        author_user_id=current_user.id,
        category=payload.category.strip() if payload.category else None,
        note_text=payload.note_text.strip(),
    )
    db.add(note)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="CASE_NOTE_ADDED",
        object_type="case_investigation_note",
        object_id=str(note.id),
    )
    notify_case_users(db, case_id=case.id, event_key=f"case-note:{note.id}", kind="CASE_UPDATE",
        title="Case note added", body=f"A case note was added to {case.case_number}.",
        resource_path=f"/police/cases/{case.id}", actor_user_id=current_user.id)
    db.commit()
    db.refresh(note)
    return CaseInvestigationNoteItem(
        id=note.id,
        author_user_id=note.author_user_id,
        author_name=current_user.full_name,
        category=note.category,
        note_text=note.note_text,
        created_at=note.created_at,
    )
