from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.config import settings
from app.core.permissions import AUTH_COOKIE_NAME, _extract_token, get_current_user
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.db.session import get_db
from app.models.audit import RevokedToken
from app.models.user import ComplainantProfile, User, UserRole
from app.schemas.auth import (
    AuthTokenResponse,
    ComplainantRegisterRequest,
    LoginRequest,
    UserPublicResponse,
)
from app.schemas.common import MessageResponse

router = APIRouter(prefix="/auth", tags=["authentication"])


def _to_user_public(user: User) -> UserPublicResponse:
    phone = user.complainant_profile.phone_number if user.complainant_profile else None
    return UserPublicResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        phone_number=phone,
    )


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        secure=settings.auth_cookie_secure,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )


def _authenticate_user(
    db: Session,
    payload: LoginRequest,
    *,
    allowed_roles: set[UserRole] | None = None,
) -> User:
    email = payload.email.lower().strip()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    now = datetime.now(timezone.utc)

    if user is None:
        record_audit_event(
            db,
            actor_user_id=None,
            action="AUTH_LOGIN_FAILED_UNKNOWN",
            object_type="user",
            object_id=email,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled. Contact an administrator.",
        )

    if user.locked_until and user.locked_until > now:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account temporarily locked due to repeated failed login attempts.",
        )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.LOGIN_MAX_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
            user.failed_login_attempts = 0
        record_audit_event(
            db,
            actor_user_id=user.id,
            action="AUTH_LOGIN_FAILED",
            object_type="user",
            object_id=str(user.id),
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if allowed_roles is not None and user.role not in allowed_roles:
        record_audit_event(
            db,
            actor_user_id=user.id,
            action="AUTH_PORTAL_ROLE_MISMATCH",
            object_type="user",
            object_id=str(user.id),
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account cannot sign in through this portal.",
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="AUTH_LOGIN_SUCCESS",
        object_type="user",
        object_id=str(user.id),
    )
    db.commit()
    db.refresh(user)
    return user


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_complainant(
    payload: ComplainantRegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Public registration for COMPLAINANT role only."""
    email = payload.email.lower().strip()
    existing = db.execute(select(User.id).where(User.email == email)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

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
        role=UserRole.COMPLAINANT,
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()

    profile = ComplainantProfile(
        user_id=user.id,
        phone_number=payload.phone_number.strip(),
    )
    db.add(profile)
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="COMPLAINANT_REGISTERED",
        object_type="user",
        object_id=str(user.id),
    )
    db.commit()
    db.refresh(user)

    token, _, expires_at = create_access_token(user.id, user.role.value)
    _set_auth_cookie(response, token)
    return AuthTokenResponse(
        access_token=token,
        expires_at=expires_at,
        user=_to_user_public(user),
    )


@router.post("/login", response_model=AuthTokenResponse)
def login_any(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user = _authenticate_user(db, payload)
    token, _, expires_at = create_access_token(user.id, user.role.value)
    _set_auth_cookie(response, token)
    return AuthTokenResponse(
        access_token=token,
        expires_at=expires_at,
        user=_to_user_public(user),
    )


@router.post("/complainant/login", response_model=AuthTokenResponse)
def login_complainant(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user = _authenticate_user(db, payload, allowed_roles={UserRole.COMPLAINANT})
    token, _, expires_at = create_access_token(user.id, user.role.value)
    _set_auth_cookie(response, token)
    return AuthTokenResponse(
        access_token=token,
        expires_at=expires_at,
        user=_to_user_public(user),
    )


@router.post("/police/login", response_model=AuthTokenResponse)
def login_police(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user = _authenticate_user(db, payload, allowed_roles={UserRole.IO, UserRole.ADMIN})
    token, _, expires_at = create_access_token(user.id, user.role.value)
    _set_auth_cookie(response, token)
    return AuthTokenResponse(
        access_token=token,
        expires_at=expires_at,
        user=_to_user_public(user),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    token: str | None = Depends(_extract_token),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if token:
        try:
            payload = decode_access_token(token)
            jti = payload["jti"]
            exp_ts = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
            already = db.execute(
                select(RevokedToken.id).where(RevokedToken.jti == jti)
            ).scalar_one_or_none()
            if already is None:
                db.add(RevokedToken(jti=jti, user_id=current_user.id, expires_at=exp_ts))
        except (jwt.PyJWTError, KeyError, ValueError):
            pass

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="AUTH_LOGOUT",
        object_type="user",
        object_id=str(current_user.id),
    )
    db.commit()
    response.delete_cookie(
        key=AUTH_COOKIE_NAME,
        path="/",
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )
    return MessageResponse(message="Signed out successfully.")


@router.get("/me", response_model=UserPublicResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return _to_user_public(current_user)
