from datetime import datetime, timezone
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select, text
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.config import settings
from app.core.permissions import require_admin
from app.core.security import hash_password, validate_password_strength
from app.db.session import get_db
from app.services.intelligence.case_lock import case_lifecycle_lock
from app.models.audit import AuditLog
from app.models.case import CaseAssignment, InvestigationCase
from app.models.user import User, UserRole
from app.schemas.auth import AdminCreateUserRequest, AdminToggleUserRequest, UserPublicResponse
from app.schemas.case_evidence import (
    CaseAssignmentCreateRequest,
    CaseAssignmentItem,
    CaseAssignmentRemoveRequest,
)
from app.schemas.common import AuditLogResponse, HealthResponse
from app.services.intelligence.model_monitoring import monitoring_snapshot

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[UserPublicResponse])
def list_users(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.execute(select(User).order_by(User.created_at)).scalars().all()
    return [
        UserPublicResponse(
            id=u.id,
            full_name=u.full_name,
            email=u.email,
            role=u.role,
            is_active=u.is_active,
            last_login_at=u.last_login_at,
            created_at=u.created_at,
            phone_number=u.complainant_profile.phone_number if u.complainant_profile else None,
        )
        for u in users
    ]


@router.post("/users", response_model=UserPublicResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminCreateUserRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    email = payload.email.lower().strip()
    if db.execute(select(User.id).where(User.email == email)).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists.")

    pw_errors = validate_password_strength(payload.password)
    if pw_errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=" ".join(pw_errors),
        )

    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="ADMIN_CREATED_USER",
        object_type="user",
        object_id=str(user.id),
    )
    db.commit()
    db.refresh(user)
    return UserPublicResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.patch("/users/{user_id}/status", response_model=UserPublicResponse)
def toggle_user_status(
    user_id: uuid.UUID,
    payload: AdminToggleUserRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.id == current_user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot disable their own account.",
        )

    user.is_active = payload.is_active
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="ADMIN_UPDATED_USER_STATUS",
        object_type="user",
        object_id=str(user.id),
    )
    db.commit()
    db.refresh(user)
    return UserPublicResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    limit: int = 100,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    safe_limit = max(1, min(limit, 500))
    entries = db.execute(
        select(AuditLog).order_by(desc(AuditLog.id)).limit(safe_limit)
    ).scalars().all()
    return list(entries)


@router.get("/system-health", response_model=HealthResponse)
def admin_system_health(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        db.execute(text("SELECT 1"))
        return HealthResponse(
            api_status="ok",
            database_status="connected",
            version=settings.APP_VERSION,
        )
    except Exception:
        return HealthResponse(
            api_status="degraded",
            database_status="unavailable",
            version=settings.APP_VERSION,
        )


@router.get("/intelligence-monitoring")
def admin_intelligence_monitoring(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Read-only aggregate model health and investigator disposition statistics."""
    return monitoring_snapshot(db)


@router.get("/cases")
def list_cases_for_assignment(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Administrative metadata-only view of cases and assignments (no evidence/notes)."""
    cases = db.execute(select(InvestigationCase).order_by(desc(InvestigationCase.created_at))).scalars().all()
    user_map = {u.id: u for u in db.execute(select(User)).scalars().all()}
    return [
        {
            "id": str(c.id),
            "case_number": c.case_number,
            "title": c.title,
            "category": c.category,
            "district": c.district,
            "status": c.status,
            "created_at": c.created_at.isoformat(),
            "assignments": [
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
                ).model_dump()
                for a in c.assignments
            ],
        }
        for c in cases
    ]


@router.post("/cases/{case_id}/assignments", response_model=CaseAssignmentItem, status_code=status.HTTP_201_CREATED)
def assign_io_to_case(
    case_id: uuid.UUID,
    payload: CaseAssignmentCreateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        case = db.execute(select(InvestigationCase).where(InvestigationCase.id == case_id)).scalar_one_or_none()
        if case is None:
            raise HTTPException(status_code=404, detail="Case not found.")

        io_user = db.execute(select(User).where(User.id == payload.io_user_id)).scalar_one_or_none()
        if io_user is None or io_user.role != UserRole.IO or not io_user.is_active:
            raise HTTPException(status_code=400, detail="Target user must be an active Investigating Officer.")

        existing_active = db.execute(
            select(CaseAssignment).where(
                CaseAssignment.case_id == case_id,
                CaseAssignment.io_user_id == payload.io_user_id,
                CaseAssignment.is_active.is_(True),
            )
        ).scalar_one_or_none()
        if existing_active is not None:
            raise HTTPException(status_code=409, detail="Officer is already actively assigned to this case.")

        assignment = CaseAssignment(
            case_id=case.id,
            io_user_id=io_user.id,
            assigned_by_user_id=current_user.id,
            assignment_reason=payload.reason.strip(),
            is_active=True,
        )
        db.add(assignment)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="ADMIN_ASSIGNED_IO_TO_CASE",
            object_type="case_assignment",
            object_id=str(assignment.id),
        )
        db.commit()
        db.refresh(assignment)
        return CaseAssignmentItem(
            id=assignment.id,
            io_user_id=io_user.id,
            io_full_name=io_user.full_name,
            io_email=io_user.email,
            assigned_by_user_id=assignment.assigned_by_user_id,
            assignment_reason=assignment.assignment_reason,
            is_active=assignment.is_active,
            assigned_at=assignment.assigned_at,
            unassigned_at=assignment.unassigned_at,
            unassigned_reason=assignment.unassigned_reason,
        )


@router.post("/cases/{case_id}/assignments/{io_user_id}/unassign", response_model=CaseAssignmentItem)
def unassign_io_from_case(
    case_id: uuid.UUID,
    io_user_id: uuid.UUID,
    payload: CaseAssignmentRemoveRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        assignment = db.execute(
            select(CaseAssignment).where(
                CaseAssignment.case_id == case_id,
                CaseAssignment.io_user_id == io_user_id,
                CaseAssignment.is_active.is_(True),
            )
        ).scalar_one_or_none()
        if assignment is None:
            raise HTTPException(status_code=404, detail="Active assignment not found.")

        assignment.is_active = False
        assignment.unassigned_at = datetime.now(timezone.utc)
        assignment.unassigned_by_user_id = current_user.id
        assignment.unassigned_reason = payload.reason.strip()

        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="ADMIN_UNASSIGNED_IO_FROM_CASE",
            object_type="case_assignment",
            object_id=str(assignment.id),
        )
        db.commit()
        db.refresh(assignment)
        io_user = db.execute(select(User).where(User.id == io_user_id)).scalar_one()
        return CaseAssignmentItem(
            id=assignment.id,
            io_user_id=io_user.id,
            io_full_name=io_user.full_name,
            io_email=io_user.email,
            assigned_by_user_id=assignment.assigned_by_user_id,
            assignment_reason=assignment.assignment_reason,
            is_active=assignment.is_active,
            assigned_at=assignment.assigned_at,
            unassigned_at=assignment.unassigned_at,
            unassigned_reason=assignment.unassigned_reason,
        )
