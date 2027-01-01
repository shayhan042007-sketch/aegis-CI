import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.permissions import require_io, get_current_user, verify_io_case_access
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.case import CaseAssignment, CaseInvestigationNote, CaseStatusHistory, InvestigationCase
from app.models.evidence import EvidenceChainEvent, EvidenceRecord
from app.models.report import InvestigationReport
from app.models.intelligence import IntelEntity, IntelEntityIdentifier, IntelEntityRelationship, IntelGuidanceItem, IntelLeadReviewHistory, IntelScamTypologyReview, IntelligenceAnalysisRun
from app.models.apci import ClaimAssumption, InvestigationClaim
from app.models.complaint import Complaint
from app.models.parsing import NormalizedEvent
from app.models.user import User
from app.models.workflow import CaseHandover, EvidenceChecklistItem, GraphBookmark, InvestigationTask, InvestigationTaskComment, UserNotification
from app.models.user import UserRole
from app.services.notifications import notify_case_users

router = APIRouter(prefix="/police", tags=["police-workflow"])


class TaskCreate(BaseModel):
    assigned_to_user_id: uuid.UUID
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=4000)
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    due_at: datetime | None = None


class TaskPatch(BaseModel):
    status: Literal["PENDING", "IN_PROGRESS", "COMPLETED", "CANCELLED"] | None = None
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None
    description: str | None = Field(default=None, max_length=4000)
    due_at: datetime | None = None


class ChecklistPatch(BaseModel):
    category: str = Field(min_length=2, max_length=100)
    status: Literal["PENDING", "COLLECTED", "NOT_APPLICABLE"]
    notes: str | None = Field(default=None, max_length=2000)
    evidence_id: uuid.UUID | None = None


class BookmarkCreate(BaseModel):
    item_kind: Literal["ENTITY", "RELATIONSHIP"]
    item_id: uuid.UUID
    note: str | None = Field(default=None, max_length=2000)


class HandoverCreate(BaseModel):
    receiver_user_id: uuid.UUID
    investigator_notes: str | None = Field(default=None, max_length=12000)


def _active_access(db: Session, case_id: uuid.UUID, user: User) -> None:
    verify_io_case_access(db, case_id, user)


def _require_workflow_user(user: User) -> None:
    if user.role != UserRole.IO:
        raise HTTPException(403, "Investigator access is required.")


def build_case_handover_summary(db: Session, case_id: uuid.UUID, actor: User, investigator_notes: str | None) -> str:
    """Build a source-backed handover snapshot without upgrading leads to findings."""
    from app.models.apci import ClaimVerificationRun, InvestigationClaim
    from app.models.case import CaseInvestigationNote, CaseStatusHistory
    from app.models.evidence import EvidenceIntegrityCheck
    from app.models.intelligence import IntelGuidanceItem
    from app.models.parsing import CoverageManifest
    case = db.get(InvestigationCase, case_id)
    assignments = db.execute(select(CaseAssignment).where(CaseAssignment.case_id == case_id, CaseAssignment.is_active.is_(True))).scalars().all()
    users = {row.id: row.full_name for row in db.execute(select(User)).scalars().all()}
    evidence = db.execute(select(EvidenceRecord).where(EvidenceRecord.case_id == case_id).order_by(EvidenceRecord.created_at)).scalars().all()
    evidence_ids = [row.id for row in evidence]
    checks = db.execute(select(EvidenceIntegrityCheck).where(EvidenceIntegrityCheck.evidence_id.in_(evidence_ids)).order_by(desc(EvidenceIntegrityCheck.checked_at))).scalars().all() if evidence_ids else []
    latest_check = {}
    for check in checks: latest_check.setdefault(check.evidence_id, check)
    tasks = db.execute(select(InvestigationTask).where(InvestigationTask.case_id == case_id).order_by(InvestigationTask.due_at)).scalars().all()
    notes = db.execute(select(CaseInvestigationNote).where(CaseInvestigationNote.case_id == case_id).order_by(desc(CaseInvestigationNote.created_at)).limit(30)).scalars().all()
    statuses = db.execute(select(CaseStatusHistory).where(CaseStatusHistory.case_id == case_id).order_by(CaseStatusHistory.created_at)).scalars().all()
    relationships = db.execute(select(IntelEntityRelationship).where(IntelEntityRelationship.case_id == case_id).order_by(IntelEntityRelationship.created_at)).scalars().all()
    guidance = db.execute(select(IntelGuidanceItem).where(IntelGuidanceItem.case_id == case_id).order_by(IntelGuidanceItem.priority)).scalars().all()
    claims = db.execute(select(InvestigationClaim).where(InvestigationClaim.case_id == case_id).order_by(desc(InvestigationClaim.created_at))).scalars().all()
    claim_ids = [row.id for row in claims]
    verification_runs = db.execute(select(ClaimVerificationRun).where(ClaimVerificationRun.claim_id.in_(claim_ids)).order_by(desc(ClaimVerificationRun.executed_at))).scalars().all() if claim_ids else []
    verified = {}
    for result in verification_runs: verified.setdefault(result.claim_id, result)
    manifests = db.execute(select(CoverageManifest).where(CoverageManifest.case_id == case_id)).scalars().all()
    lines = [f"CASE OVERVIEW\n{case.case_number}: {case.title}\nStatus: {case.status}\nCategory / district: {case.category} / {case.district}",
             "ASSIGNED INVESTIGATORS\n" + (", ".join(users.get(row.io_user_id, "Former user") for row in assignments) or "None currently assigned."),
             "VERIFIED FINDINGS\n" + ("\n".join(f"- {claim.title}: {claim.claim_statement} (APCI verification passed, v{claim.current_version})" for claim in claims if claim.robustness == "ROBUST" and verified.get(claim.id) and verified[claim.id].verification_passed and verified[claim.id].claim_version == claim.current_version) or "No current APCI claims have passed verification."),
             "UNVERIFIED INTELLIGENCE LEADS\n" + ("\n".join(f"- {row.relationship_type}: {row.explanation} [{row.review_status}; {row.confidence_category}]" for row in relationships if row.review_status not in {"CONFIRMED_BY_IO", "REJECTED_BY_IO"}) or "No pending relationship suggestions."),
             "EVIDENCE INVENTORY / INTEGRITY\n" + ("\n".join(f"- {row.evidence_number} | {row.original_filename} | investigator review: {row.review_status} | latest hash check: {getattr(latest_check.get(row.id), 'result', 'NOT CHECKED')}" for row in evidence) or "No evidence registered."),
             "INVESTIGATION TIMELINE\n" + ("\n".join(f"- {row.created_at.isoformat()}: {row.from_status or 'CREATED'} → {row.to_status}" for row in statuses) or "No status transitions recorded."),
             "PENDING TASKS\n" + ("\n".join(f"- {row.title} | {row.priority} | {row.status} | due {row.due_at.isoformat() if row.due_at else 'unscheduled'} | assignee {users.get(row.assigned_to_user_id, 'Former user')}" for row in tasks if row.status in {"PENDING", "IN_PROGRESS"}) or "No outstanding tasks."),
             "OUTSTANDING GAPS / GUIDANCE\n" + ("\n".join(f"- {row.title}: {row.missing_or_uncertain}" for row in guidance if row.status not in {"COMPLETED", "DISMISSED"}) or "No open guidance items."),
             "COVERAGE NOTES\n" + ("\n".join(f"- {row.coverage_classification}: {len(row.detected_gaps or [])} detected gap(s); {row.notes or ''}" for row in manifests) or "No coverage manifests."),
             "INVESTIGATOR NOTES\n" + ("\n".join(f"- {users.get(row.author_user_id, 'Former user')}: {row.note_text}" for row in notes) or "No case notes recorded.")]
    if investigator_notes and investigator_notes.strip():
        lines.append("HANDOVER NOTES FROM " + actor.full_name + "\n" + investigator_notes.strip())
    lines.append("\nAdvisory intelligence is not proof. AI suggestions do not establish identity, relationship, criminal involvement, or guilt. Evidence and investigator review remain authoritative.")
    return "\n\n".join(lines)


@router.get("/notifications")
def list_notifications(unread_only: bool = False, limit: int = Query(50, ge=1, le=100), current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_workflow_user(current_user)
    # Due-soon reminders are generated only when a real task enters the 24-hour window.
    now = datetime.now(timezone.utc)
    due_tasks = db.execute(select(InvestigationTask).where(
        InvestigationTask.assigned_to_user_id == current_user.id,
        InvestigationTask.status.in_(["PENDING", "IN_PROGRESS"]),
        InvestigationTask.due_at > now,
        InvestigationTask.due_at <= now + timedelta(hours=24),
    )).scalars().all()
    if due_tasks:
        db.execute(pg_insert(UserNotification).values([{
            "id": uuid.uuid4(), "user_id": current_user.id, "case_id": task.case_id,
            "event_key": f"task:{task.id}:due:{task.due_at.date()}", "kind": "TASK_DUE_SOON",
            "title": "Investigation task due soon", "body": task.title,
            "resource_path": f"/police/cases/{task.case_id}",
        } for task in due_tasks]).on_conflict_do_nothing(index_elements=["event_key"]))
        db.commit()
    scope = [UserNotification.user_id == current_user.id]
    allowed_cases = select(CaseAssignment.case_id).where(CaseAssignment.io_user_id == current_user.id, CaseAssignment.is_active.is_(True))
    scope.append(or_(UserNotification.case_id.is_(None), UserNotification.case_id.in_(allowed_cases)))
    q = select(UserNotification).where(*scope)
    if unread_only:
        q = q.where(UserNotification.is_read.is_(False))
    rows = db.execute(q.order_by(desc(UserNotification.created_at)).limit(limit)).scalars().all()
    unread = db.execute(select(func.count(UserNotification.id)).where(*scope, UserNotification.is_read.is_(False))).scalar_one()
    return {"items": rows, "unread_count": unread}


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_workflow_user(current_user)
    row = db.execute(select(UserNotification).where(UserNotification.id == notification_id, UserNotification.user_id == current_user.id)).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "Notification not found.")
    if row.case_id:
        _active_access(db, row.case_id, current_user)
    row.is_read = True
    db.commit()
    return {"id": row.id, "is_read": True}


@router.post("/notifications/read-all")
def read_all_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_workflow_user(current_user)
    scope = [UserNotification.user_id == current_user.id]
    allowed_cases = select(CaseAssignment.case_id).where(CaseAssignment.io_user_id == current_user.id, CaseAssignment.is_active.is_(True))
    scope.append(or_(UserNotification.case_id.is_(None), UserNotification.case_id.in_(allowed_cases)))
    query = db.query(UserNotification).filter(*scope, UserNotification.is_read.is_(False))
    query.update({"is_read": True}, synchronize_session=False)
    db.commit()
    return {"updated": True}


@router.get("/cases/{case_id}/timeline")
def case_timeline(case_id: uuid.UUID, category: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100), current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    _active_access(db, case_id, current_user)
    items = []
    actors = {u.id: u.full_name for u in db.execute(select(User)).scalars().all()}
    case = db.get(InvestigationCase, case_id)
    if case is not None:
        items.append({"id": str(case.id), "category": "case", "timestamp": case.created_at, "actor": actors.get(case.created_by_user_id, "Former user"), "activity": "Case created", "reference": str(case.id), "path": f"/police/cases/{case_id}"})
    for row in db.execute(select(CaseStatusHistory).where(CaseStatusHistory.case_id == case_id)).scalars():
        items.append({"id": str(row.id), "category": "case_status", "timestamp": row.created_at, "actor": actors.get(row.changed_by_user_id, "Former user"), "activity": f"Case status changed to {row.to_status}", "reference": str(row.id), "path": f"/police/cases/{case_id}"})
    for row in db.execute(select(CaseInvestigationNote).where(CaseInvestigationNote.case_id == case_id)).scalars():
        items.append({"id": str(row.id), "category": "note", "timestamp": row.created_at, "actor": actors.get(row.author_user_id, "Former user"), "activity": row.note_text[:180], "reference": str(row.id), "path": f"/police/cases/{case_id}"})
    for row in db.execute(select(EvidenceChainEvent).where(EvidenceChainEvent.case_id == case_id)).scalars():
        items.append({"id": str(row.id), "category": "evidence", "timestamp": row.created_at, "actor": actors.get(row.actor_user_id, "Former user"), "activity": row.action_description, "reference": str(row.evidence_id), "path": f"/police/evidence/{row.evidence_id}"})
    for row in db.execute(select(CaseAssignment).where(CaseAssignment.case_id == case_id)).scalars():
        event_time = row.assigned_at if row.is_active or not row.unassigned_at else row.unassigned_at
        event_actor = row.assigned_by_user_id if row.is_active or not row.unassigned_by_user_id else row.unassigned_by_user_id
        items.append({"id": str(row.id), "category": "assignment", "timestamp": event_time, "actor": actors.get(event_actor, "Former user"), "activity": ("Investigator assigned" if row.is_active else "Investigator assignment ended"), "reference": str(row.id), "path": f"/police/cases/{case_id}"})
    review_object_ids = [str(row) for row in db.execute(select(IntelEntityRelationship.id).where(IntelEntityRelationship.case_id == case_id)).scalars().all()]
    tasks_for_timeline = db.execute(select(InvestigationTask).where(InvestigationTask.case_id == case_id)).scalars().all()
    task_ids = [row.id for row in tasks_for_timeline]
    if task_ids:
        comments = db.execute(select(InvestigationTaskComment).where(InvestigationTaskComment.task_id.in_(task_ids))).scalars().all()
        for comment in comments:
            items.append({"id": str(comment.id), "category": "task", "timestamp": comment.created_at, "actor": actors.get(comment.author_user_id, "Former user"), "activity": "Investigation task comment added", "reference": str(comment.task_id), "path": f"/police/cases/{case_id}"})
        task_audit = db.execute(select(AuditLog).where(AuditLog.object_type == "investigation_task", AuditLog.object_id.in_([str(task_id) for task_id in task_ids])).order_by(desc(AuditLog.timestamp))).scalars().all()
        for row in task_audit:
            items.append({"id": str(row.id), "category": "task", "timestamp": row.timestamp, "actor": actors.get(row.actor_user_id, "Former user"), "activity": row.action.replace("_", " ").title(), "reference": row.object_id, "path": f"/police/cases/{case_id}"})
    intelligence_ids = review_object_ids
    intelligence_ids += [str(row) for row in db.execute(select(IntelGuidanceItem.id).where(IntelGuidanceItem.case_id == case_id)).scalars().all()]
    intelligence_ids += [str(row) for row in db.execute(select(IntelScamTypologyReview.id).where(IntelScamTypologyReview.case_id == case_id)).scalars().all()]
    intelligence_ids += [str(row) for row in db.execute(select(IntelLeadReviewHistory.id).where(IntelLeadReviewHistory.case_id == case_id)).scalars().all()]
    claim_ids = [str(row) for row in db.execute(select(InvestigationClaim.id).where(InvestigationClaim.case_id == case_id)).scalars().all()]
    assumption_ids = [str(row) for row in db.execute(select(ClaimAssumption.id).where(ClaimAssumption.case_id == case_id)).scalars().all()]
    apci_object_ids = claim_ids + assumption_ids
    if intelligence_ids:
        reviews = db.execute(select(AuditLog).where(AuditLog.object_id.in_(intelligence_ids), or_(AuditLog.action.ilike("%REVIEW%"), AuditLog.action.ilike("GUIDANCE_STATUS%"), AuditLog.action.ilike("LEAD_DISPOSITION%"))).order_by(desc(AuditLog.timestamp))).scalars().all()
        for row in reviews:
            items.append({"id": str(row.id), "category": "intelligence_review", "timestamp": row.timestamp, "actor": actors.get(row.actor_user_id, "Former user"), "activity": row.action.replace("_", " ").title(), "reference": row.object_id, "path": f"/police/cases/{case_id}/intelligence"})
    if apci_object_ids:
        reviews = db.execute(select(AuditLog).where(AuditLog.object_id.in_(apci_object_ids), or_(AuditLog.action.ilike("%CLAIM%"), AuditLog.action.ilike("%ASSUMPTION%"), AuditLog.action.ilike("%VERIFICATION%"))).order_by(desc(AuditLog.timestamp))).scalars().all()
        for row in reviews:
            items.append({"id": str(row.id), "category": "review", "timestamp": row.timestamp, "actor": actors.get(row.actor_user_id, "Former user"), "activity": row.action.replace("_", " ").title(), "reference": row.object_id, "path": f"/police/cases/{case_id}/apci"})
    for run in db.execute(select(IntelligenceAnalysisRun).where(IntelligenceAnalysisRun.case_id == case_id)).scalars():
        items.append({"id": str(run.id), "category": "intelligence", "timestamp": run.created_at, "actor": actors.get(run.initiated_by_user_id, "Former user"), "activity": f"{run.module_name} intelligence run {run.status.lower()}", "reference": str(run.id), "path": f"/police/cases/{case_id}/intelligence"})
    handovers = db.execute(select(CaseHandover).where(CaseHandover.case_id == case_id)).scalars().all()
    for handover in handovers:
        items.append({"id": str(handover.id), "category": "handover", "timestamp": handover.created_at, "actor": actors.get(handover.sender_user_id, "Former user"), "activity": "Case handover prepared", "reference": str(handover.id), "path": f"/police/cases/{case_id}"})
        if handover.acknowledged_at:
            items.append({"id": f"{handover.id}:ack", "category": "handover", "timestamp": handover.acknowledged_at, "actor": actors.get(handover.receiver_user_id, "Former user"), "activity": "Case handover acknowledged", "reference": str(handover.id), "path": f"/police/cases/{case_id}"})
    items.sort(key=lambda item: item["timestamp"], reverse=True)
    if category:
        items = [item for item in items if item["category"] == category]
    total = len(items)
    return {"items": items[(page - 1) * page_size:page * page_size], "total": total, "page": page, "page_size": page_size}


@router.get("/cases/{case_id}/tasks")
def list_tasks(case_id: uuid.UUID, status: str | None = None, priority: str | None = None, assigned_to_user_id: uuid.UUID | None = None, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    _active_access(db, case_id, current_user)
    q = select(InvestigationTask).where(InvestigationTask.case_id == case_id)
    if status: q = q.where(InvestigationTask.status == status)
    if priority: q = q.where(InvestigationTask.priority == priority)
    if assigned_to_user_id: q = q.where(InvestigationTask.assigned_to_user_id == assigned_to_user_id)
    return db.execute(q.order_by(InvestigationTask.due_at, desc(InvestigationTask.created_at))).scalars().all()


@router.post("/cases/{case_id}/tasks", status_code=201)
def create_task(case_id: uuid.UUID, payload: TaskCreate, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    _active_access(db, case_id, current_user)
    if payload.priority not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}: raise HTTPException(422, "Invalid priority.")
    assigned = db.execute(select(CaseAssignment.id).where(CaseAssignment.case_id == case_id, CaseAssignment.io_user_id == payload.assigned_to_user_id, CaseAssignment.is_active.is_(True))).scalar_one_or_none()
    if assigned is None: raise HTTPException(422, "Assignee must be actively assigned to this case.")
    task = InvestigationTask(case_id=case_id, assigned_to_user_id=payload.assigned_to_user_id, created_by_user_id=current_user.id, title=payload.title.strip(), description=payload.description.strip(), priority=payload.priority, due_at=payload.due_at)
    db.add(task); db.flush()
    db.add(UserNotification(user_id=payload.assigned_to_user_id, case_id=case_id, event_key=f"task:{task.id}:assigned", kind="TASK_ASSIGNED", title="Investigation task assigned", body=task.title, resource_path=f"/police/cases/{case_id}"))
    record_audit_event(db, actor_user_id=current_user.id, action="INVESTIGATION_TASK_CREATED", object_type="investigation_task", object_id=str(task.id))
    db.commit(); db.refresh(task)
    return task


@router.patch("/tasks/{task_id}")
def update_task(task_id: uuid.UUID, payload: TaskPatch, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    task = db.get(InvestigationTask, task_id)
    if task is None: raise HTTPException(404, "Task not found.")
    _active_access(db, task.case_id, current_user)
    if current_user.id != task.assigned_to_user_id and current_user.id != task.created_by_user_id: raise HTTPException(403, "Only the assignee or task creator may update this task.")
    if payload.status and payload.status not in {"PENDING", "IN_PROGRESS", "COMPLETED", "CANCELLED"}: raise HTTPException(422, "Invalid task status.")
    if payload.priority and payload.priority not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}: raise HTTPException(422, "Invalid priority.")
    for key, value in payload.model_dump(exclude_unset=True).items(): setattr(task, key, value)
    record_audit_event(db, actor_user_id=current_user.id, action="INVESTIGATION_TASK_UPDATED", object_type="investigation_task", object_id=str(task.id))
    notify_case_users(db, case_id=task.case_id, event_key=f"task-updated:{task.id}:{uuid.uuid4()}",
        kind="CASE_UPDATE", title="Investigation task updated", body=task.title,
        resource_path=f"/police/cases/{task.case_id}", actor_user_id=current_user.id)
    db.commit(); db.refresh(task)
    return task


class TaskCommentCreate(BaseModel):
    comment_text: str = Field(min_length=1, max_length=4000)


@router.get("/tasks/{task_id}/comments")
def list_task_comments(task_id: uuid.UUID, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    task = db.get(InvestigationTask, task_id)
    if task is None: raise HTTPException(404, "Task not found.")
    _active_access(db, task.case_id, current_user)
    rows = db.execute(select(InvestigationTaskComment).where(InvestigationTaskComment.task_id == task_id).order_by(InvestigationTaskComment.created_at)).scalars().all()
    authors = {row.id: row.full_name for row in db.execute(select(User).where(User.id.in_({comment.author_user_id for comment in rows}))).scalars().all()} if rows else {}
    return [{"id": row.id, "author_user_id": row.author_user_id, "author_name": authors.get(row.author_user_id, "Former user"), "comment_text": row.comment_text, "created_at": row.created_at} for row in rows]


@router.post("/tasks/{task_id}/comments", status_code=201)
def add_task_comment(task_id: uuid.UUID, payload: TaskCommentCreate, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    task = db.get(InvestigationTask, task_id)
    if task is None: raise HTTPException(404, "Task not found.")
    _active_access(db, task.case_id, current_user)
    if current_user.id not in {task.assigned_to_user_id, task.created_by_user_id}: raise HTTPException(403, "Only the assignee or task creator may comment.")
    row = InvestigationTaskComment(task_id=task_id, author_user_id=current_user.id, comment_text=payload.comment_text.strip())
    db.add(row)
    other = task.created_by_user_id if current_user.id == task.assigned_to_user_id else task.assigned_to_user_id
    db.add(UserNotification(user_id=other, case_id=task.case_id, event_key=f"task-comment:{row.id}", kind="TASK_COMMENT", title="Task comment added", body=task.title, resource_path=f"/police/cases/{task.case_id}"))
    record_audit_event(db, actor_user_id=current_user.id, action="INVESTIGATION_TASK_COMMENTED", object_type="investigation_task", object_id=str(task_id))
    db.commit(); db.refresh(row); return row


@router.get("/cases/{case_id}/checklist")
def list_checklist(case_id: uuid.UUID, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    _active_access(db, case_id, current_user)
    rows = db.execute(select(EvidenceChecklistItem).where(EvidenceChecklistItem.case_id == case_id).order_by(EvidenceChecklistItem.category)).scalars().all()
    total = len(rows)
    completed = sum(row.status in {"COLLECTED", "NOT_APPLICABLE"} for row in rows)
    return {"items": rows, "total": total, "completed": completed,
            "completion_percent": round(100 * completed / total) if total else 0,
            "missing_categories": [row.category for row in rows if row.status == "PENDING"]}


@router.put("/cases/{case_id}/checklist")
def update_checklist(case_id: uuid.UUID, payload: ChecklistPatch, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    _active_access(db, case_id, current_user)
    if payload.status not in {"PENDING", "COLLECTED", "NOT_APPLICABLE"}: raise HTTPException(422, "Invalid checklist status.")
    if payload.evidence_id:
        evidence = db.execute(select(EvidenceRecord.id).where(EvidenceRecord.id == payload.evidence_id, EvidenceRecord.case_id == case_id)).scalar_one_or_none()
        if evidence is None: raise HTTPException(422, "Evidence reference must belong to this case.")
    row = db.execute(select(EvidenceChecklistItem).where(EvidenceChecklistItem.case_id == case_id, EvidenceChecklistItem.category == payload.category)).scalar_one_or_none()
    if row is None:
        row = EvidenceChecklistItem(case_id=case_id, category=payload.category, status=payload.status, notes=payload.notes, evidence_id=payload.evidence_id, updated_by_user_id=current_user.id); db.add(row)
    else:
        row.status, row.notes, row.evidence_id, row.updated_by_user_id = payload.status, payload.notes, payload.evidence_id, current_user.id
    db.flush()
    notify_case_users(db, case_id=case_id, event_key=f"checklist:{row.id}:{row.updated_at}", kind="CASE_UPDATE", title="Evidence checklist updated", body=f"{row.category}: {row.status}", resource_path=f"/police/cases/{case_id}", actor_user_id=current_user.id)
    db.commit(); db.refresh(row); return row


@router.get("/cases/{case_id}/bookmarks")
def list_bookmarks(case_id: uuid.UUID, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    _active_access(db, case_id, current_user)
    return db.execute(select(GraphBookmark).where(GraphBookmark.case_id == case_id, GraphBookmark.user_id == current_user.id).order_by(desc(GraphBookmark.created_at))).scalars().all()


@router.post("/cases/{case_id}/bookmarks", status_code=201)
def create_bookmark(case_id: uuid.UUID, payload: BookmarkCreate, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    _active_access(db, case_id, current_user)
    if payload.item_kind not in {"ENTITY", "RELATIONSHIP"}: raise HTTPException(422, "Invalid graph item kind.")
    model = IntelEntity if payload.item_kind == "ENTITY" else IntelEntityRelationship
    exists = db.execute(select(model.id).where(model.id == payload.item_id, model.case_id == case_id)).scalar_one_or_none()
    if exists is None: raise HTTPException(404, "Graph item not found in this case.")
    row = GraphBookmark(case_id=case_id, user_id=current_user.id, item_kind=payload.item_kind, item_id=payload.item_id, note=payload.note)
    db.add(row)
    try: db.commit()
    except Exception:
        db.rollback(); raise HTTPException(409, "This graph item is already bookmarked.")
    db.refresh(row); return row


@router.delete("/bookmarks/{bookmark_id}", status_code=204)
def delete_bookmark(bookmark_id: uuid.UUID, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    row = db.execute(select(GraphBookmark).where(GraphBookmark.id == bookmark_id, GraphBookmark.user_id == current_user.id)).scalar_one_or_none()
    if row is None: raise HTTPException(404, "Bookmark not found.")
    _active_access(db, row.case_id, current_user); db.delete(row); db.commit()


@router.post("/cases/{case_id}/handovers", status_code=201)
def create_handover(case_id: uuid.UUID, payload: HandoverCreate, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    _active_access(db, case_id, current_user)
    recipient = db.execute(select(CaseAssignment.id).where(CaseAssignment.case_id == case_id, CaseAssignment.io_user_id == payload.receiver_user_id, CaseAssignment.is_active.is_(True))).scalar_one_or_none()
    if recipient is None or payload.receiver_user_id == current_user.id: raise HTTPException(422, "Receiver must be another investigator assigned to this case.")
    summary = build_case_handover_summary(db, case_id, current_user, payload.investigator_notes)
    row = CaseHandover(case_id=case_id, sender_user_id=current_user.id, receiver_user_id=payload.receiver_user_id, summary=summary)
    db.add(row); db.flush()
    db.add(UserNotification(user_id=payload.receiver_user_id, case_id=case_id, event_key=f"handover:{row.id}:created", kind="HANDOVER", title="Case handover for review", body="An investigator prepared a case handover.", resource_path=f"/police/cases/{case_id}"))
    record_audit_event(db, actor_user_id=current_user.id, action="CASE_HANDOVER_CREATED", object_type="case_handover", object_id=str(row.id))
    db.commit(); db.refresh(row); return row


@router.get("/cases/{case_id}/handovers")
def list_handovers(case_id: uuid.UUID, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    _active_access(db, case_id, current_user)
    return db.execute(select(CaseHandover).where(CaseHandover.case_id == case_id, or_(CaseHandover.sender_user_id == current_user.id, CaseHandover.receiver_user_id == current_user.id)).order_by(desc(CaseHandover.created_at))).scalars().all()


@router.post("/handovers/{handover_id}/acknowledge")
def acknowledge_handover(handover_id: uuid.UUID, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    row = db.get(CaseHandover, handover_id)
    if row is None: raise HTTPException(404, "Handover not found.")
    _active_access(db, row.case_id, current_user)
    if row.receiver_user_id != current_user.id: raise HTTPException(403, "Only the receiving investigator may acknowledge this handover.")
    if row.acknowledged_at is not None: raise HTTPException(409, "Handover has already been acknowledged.")
    row.acknowledged_at = datetime.now(timezone.utc)
    record_audit_event(db, actor_user_id=current_user.id, action="CASE_HANDOVER_ACKNOWLEDGED", object_type="case_handover", object_id=str(row.id))
    db.add(UserNotification(user_id=row.sender_user_id, case_id=row.case_id, event_key=f"handover:{row.id}:acknowledged", kind="HANDOVER", title="Case handover acknowledged", body="The receiving investigator acknowledged the case handover.", resource_path=f"/police/cases/{row.case_id}"))
    db.commit(); db.refresh(row); return row


@router.get("/handovers/{handover_id}/download")
def download_handover(handover_id: uuid.UUID, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    from io import BytesIO
    from fastapi.responses import StreamingResponse
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    row = db.get(CaseHandover, handover_id)
    if row is None: raise HTTPException(404, "Handover not found.")
    _active_access(db, row.case_id, current_user)
    if current_user.id not in {row.sender_user_id, row.receiver_user_id}: raise HTTPException(403, "Handover is restricted to its sender and receiver.")
    case = db.get(InvestigationCase, row.case_id)
    sender = db.get(User, row.sender_user_id); receiver = db.get(User, row.receiver_user_id)
    output = BytesIO()
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm, topMargin=20*mm, bottomMargin=18*mm, title=f"Case handover {case.case_number}")
    story = [Paragraph("AEGIS-CI Case Handover", styles["Title"]), Spacer(1, 8*mm), Paragraph(f"Case: {case.case_number} — {case.title}", styles["Heading2"]), Paragraph(f"Sender: {sender.full_name} | Receiver: {receiver.full_name}", styles["BodyText"]), Paragraph(f"Created: {row.created_at.isoformat()} | Acknowledged: {row.acknowledged_at.isoformat() if row.acknowledged_at else 'Pending'}", styles["BodyText"]), Spacer(1, 5*mm)]
    for paragraph in row.summary.split("\n\n"):
        story.append(Paragraph(paragraph.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>"), styles["BodyText"]))
        story.append(Spacer(1, 2*mm))
    def footer(canvas, document):
        canvas.saveState(); canvas.setFillColor(colors.HexColor("#64748b")); canvas.setFont("Helvetica", 8); canvas.drawString(18*mm, 10*mm, "Advisory investigation handover — verify sources before relying on findings"); canvas.drawRightString(192*mm, 10*mm, f"Page {document.page}"); canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    output.seek(0)
    record_audit_event(db, actor_user_id=current_user.id, action="CASE_HANDOVER_EXPORTED", object_type="case_handover", object_id=str(row.id)); db.commit()
    return StreamingResponse(output, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="handover-{case.case_number}.pdf"'})


@router.get("/search")
def universal_search(q: str = Query(min_length=2, max_length=120), current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    query = q.strip()
    if len(query) < 2:
        raise HTTPException(422, "Search query must contain at least two non-space characters.")
    pattern = f"%{query}%"
    allowed = select(CaseAssignment.case_id).where(CaseAssignment.io_user_id == current_user.id, CaseAssignment.is_active.is_(True))
    assigned_case_ids = db.execute(allowed).scalars().all()
    if not assigned_case_ids:
        return {"items": []}
    cases = db.execute(select(InvestigationCase).where(InvestigationCase.id.in_(assigned_case_ids), or_(InvestigationCase.case_number.ilike(pattern), InvestigationCase.title.ilike(pattern))).limit(20)).scalars().all()
    results = [{"kind": "case", "id": str(c.id), "title": c.case_number, "description": c.title, "path": f"/police/cases/{c.id}"} for c in cases]
    case_ids = assigned_case_ids
    if case_ids:
        for complaint in db.execute(select(Complaint).join(InvestigationCase, InvestigationCase.origin_complaint_id == Complaint.id).where(InvestigationCase.id.in_(case_ids), or_(Complaint.complainant_name.ilike(pattern), Complaint.complainant_phone.ilike(pattern), Complaint.complainant_email.ilike(pattern))).limit(25)).scalars():
            results.append({"kind": "complainant / phone", "id": str(complaint.id), "title": complaint.complainant_name, "description": complaint.complainant_phone, "path": f"/police/complaints/{complaint.id}"})
        for ev in db.execute(select(EvidenceRecord).where(EvidenceRecord.case_id.in_(case_ids), or_(EvidenceRecord.evidence_number.ilike(pattern), EvidenceRecord.original_filename.ilike(pattern), EvidenceRecord.title.ilike(pattern), EvidenceRecord.source_reference_number.ilike(pattern))).limit(30)).scalars():
            results.append({"kind": "evidence", "id": str(ev.id), "title": ev.evidence_number, "description": ev.original_filename, "path": f"/police/evidence/{ev.id}"})
        for entity in db.execute(select(IntelEntity).where(IntelEntity.case_id.in_(case_ids), or_(IntelEntity.display_name.ilike(pattern), IntelEntity.canonical_value.ilike(pattern))).limit(30)).scalars():
            results.append({"kind": "entity", "id": str(entity.id), "title": entity.display_name, "description": f"{entity.entity_type} · {entity.confidence_category} (unverified intelligence entity)", "path": f"/police/cases/{entity.case_id}/intelligence"})
        for event in db.execute(select(NormalizedEvent).where(NormalizedEvent.case_id.in_(case_ids), or_(NormalizedEvent.primary_identifier_norm.ilike(pattern), NormalizedEvent.secondary_identifier_norm.ilike(pattern), NormalizedEvent.source_record_id.ilike(pattern))).limit(30)).scalars():
            results.append({"kind": "transaction/event", "id": str(event.id), "title": event.source_record_id or str(event.id), "description": "Normalized source event identifier", "path": f"/police/evidence/{event.evidence_id}"})
        for investigator in db.execute(select(User).join(CaseAssignment, CaseAssignment.io_user_id == User.id).where(CaseAssignment.case_id.in_(case_ids), CaseAssignment.is_active.is_(True), or_(User.full_name.ilike(pattern), User.email.ilike(pattern))).limit(20)).scalars():
            investigator_cases = db.execute(select(InvestigationCase).join(CaseAssignment, CaseAssignment.case_id == InvestigationCase.id).where(CaseAssignment.io_user_id == investigator.id, CaseAssignment.is_active.is_(True), InvestigationCase.id.in_(case_ids))).scalars().all()
            for c in investigator_cases:
                results.append({"kind": "investigator", "id": str(investigator.id), "title": investigator.full_name, "description": f"Assigned investigator · {c.case_number}", "path": f"/police/cases/{c.id}"})
        for task in db.execute(select(InvestigationTask).where(InvestigationTask.case_id.in_(case_ids), or_(InvestigationTask.title.ilike(pattern), InvestigationTask.description.ilike(pattern))).limit(25)).scalars():
            results.append({"kind": "task", "id": str(task.id), "title": task.title, "description": f"{task.status} · {task.priority}", "path": f"/police/cases/{task.case_id}"})
        task_ids = db.execute(select(InvestigationTask.id).where(InvestigationTask.case_id.in_(case_ids))).scalars().all()
        if task_ids:
            for comment in db.execute(select(InvestigationTaskComment).where(InvestigationTaskComment.task_id.in_(task_ids), InvestigationTaskComment.comment_text.ilike(pattern)).limit(20)).scalars():
                task = db.get(InvestigationTask, comment.task_id)
                if task: results.append({"kind": "task comment", "id": str(comment.id), "title": f"Task comment {str(comment.id)[:8]}", "description": comment.comment_text[:160], "path": f"/police/cases/{task.case_id}"})
        for note in db.execute(select(CaseInvestigationNote).where(CaseInvestigationNote.case_id.in_(case_ids), CaseInvestigationNote.note_text.ilike(pattern)).limit(25)).scalars():
            results.append({"kind": "investigation note", "id": str(note.id), "title": f"Case note {str(note.id)[:8]}", "description": note.note_text[:160], "path": f"/police/cases/{note.case_id}"})
        for identifier in db.execute(select(IntelEntityIdentifier).where(IntelEntityIdentifier.case_id.in_(case_ids), or_(IntelEntityIdentifier.raw_value.ilike(pattern), IntelEntityIdentifier.normalized_value.ilike(pattern))).limit(30)).scalars():
            results.append({"kind": "identifier", "id": str(identifier.id), "title": identifier.normalized_value, "description": f"{identifier.identifier_type} · evidence row {identifier.source_row_number}", "path": f"/police/evidence/{identifier.source_evidence_id}"})
        for claim in db.execute(select(InvestigationClaim).where(InvestigationClaim.case_id.in_(case_ids), or_(InvestigationClaim.title.ilike(pattern), InvestigationClaim.claim_statement.ilike(pattern))).limit(25)).scalars():
            results.append({"kind": "APCI claim", "id": str(claim.id), "title": claim.title, "description": f"{claim.robustness} · investigator review record", "path": f"/police/cases/{claim.case_id}/apci"})
        for handover in db.execute(select(CaseHandover).where(CaseHandover.case_id.in_(case_ids), CaseHandover.summary.ilike(pattern)).limit(20)).scalars():
            results.append({"kind": "handover", "id": str(handover.id), "title": "Case handover", "description": handover.summary[:160], "path": f"/police/cases/{handover.case_id}"})
        for report in db.execute(select(InvestigationReport).where(InvestigationReport.case_id.in_(case_ids), InvestigationReport.report_reference.ilike(pattern)).limit(20)).scalars():
            results.append({"kind": "case report", "id": str(report.id), "title": report.report_reference, "description": report.report_type.value, "path": f"/police/cases/{report.case_id}/reports"})
    # De-duplicate the same investigator appearing on several cases only when the target URL is identical.
    unique = {(item["kind"], item["id"], item["path"]): item for item in results}
    return {"items": list(unique.values())[:100]}


@router.get("/cases/{case_id}/geo-events")
def geographic_events(case_id: uuid.UUID, start: datetime | None = None, end: datetime | None = None, current_user: User = Depends(require_io), db: Session = Depends(get_db)):
    _active_access(db, case_id, current_user)
    q = select(NormalizedEvent).where(NormalizedEvent.case_id == case_id, NormalizedEvent.latitude.is_not(None), NormalizedEvent.longitude.is_not(None))
    if start: q = q.where(NormalizedEvent.normalized_timestamp_utc >= start)
    if end: q = q.where(NormalizedEvent.normalized_timestamp_utc <= end)
    rows = db.execute(q.order_by(NormalizedEvent.normalized_timestamp_utc).limit(2000)).scalars().all()
    return {"items": [{"id": str(r.id), "latitude": float(r.latitude), "longitude": float(r.longitude), "timestamp": r.normalized_timestamp_utc, "record_type": r.record_type, "source_evidence_id": str(r.evidence_id), "source_row_number": r.source_row_number, "validation_status": r.validation_status, "location_basis": "recorded"} for r in rows]}
