import uuid
from typing import Callable

import jwt
from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.audit import RevokedToken
from app.models.user import User, UserRole

AUTH_COOKIE_NAME = "aegis_access_token"


def _extract_token(
    authorization: str | None = Header(default=None),
    cookie_token: str | None = Cookie(default=None, alias=AUTH_COOKIE_NAME),
) -> str | None:
    """Support explicit Bearer header (API clients/tests) and HttpOnly cookie (browser)."""
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    if cookie_token:
        return cookie_token
    return None


def get_current_user(
    token: str | None = Depends(_extract_token),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
        jti = payload["jti"]
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        )

    is_revoked = db.execute(
        select(RevokedToken.id).where(RevokedToken.jti == jti)
    ).scalar_one_or_none()
    if is_revoked is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked. Please sign in again.",
        )

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is unavailable or disabled.",
        )
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Reusable backend RBAC dependency."""
    def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        return current_user

    return _role_guard


require_complainant = require_roles(UserRole.COMPLAINANT)
require_io = require_roles(UserRole.IO)
require_admin = require_roles(UserRole.ADMIN)
require_complaint_queue_access = require_roles(UserRole.IO)


def verify_io_case_access(db: Session, case_id: uuid.UUID, user: User):
    """Verify the case exists and the IO has an active assignment to it."""
    from app.models.case import CaseAssignment, InvestigationCase

    case = db.execute(select(InvestigationCase).where(InvestigationCase.id == case_id)).scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation case not found.")

    assignment = db.execute(
        select(CaseAssignment).where(
            CaseAssignment.case_id == case_id,
            CaseAssignment.io_user_id == user.id,
            CaseAssignment.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not actively assigned to this investigation case.",
        )
    return case
