"""Idempotent notifications for real case workflow events."""

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.case import CaseAssignment
from app.models.user import User, UserRole
from app.models.workflow import UserNotification


def notify_case_users(
    db: Session,
    *,
    case_id: uuid.UUID,
    event_key: str,
    kind: str,
    title: str,
    body: str,
    resource_path: str,
    actor_user_id: uuid.UUID | None = None,
    include_admins: bool = False,
) -> None:
    """Notify assigned investigators (and optionally admins), once per event/user."""
    recipients = set(
        db.execute(
            select(CaseAssignment.io_user_id).where(
                CaseAssignment.case_id == case_id,
                CaseAssignment.is_active.is_(True),
            )
        ).scalars().all()
    )
    if include_admins:
        recipients.update(
            db.execute(select(User.id).where(User.role == UserRole.ADMIN, User.is_active.is_(True))).scalars().all()
        )
    recipients.discard(actor_user_id)
    if not recipients:
        return
    rows = [
        {
            "id": uuid.uuid4(), "user_id": user_id, "case_id": case_id,
            "event_key": f"{event_key}:{user_id}", "kind": kind, "title": title,
            "body": body[:4000], "resource_path": resource_path,
        }
        for user_id in recipients
    ]
    # PostgreSQL uniqueness handles concurrent requests without duplicate events.
    db.execute(insert(UserNotification).values(rows).on_conflict_do_nothing(index_elements=["event_key"]))
