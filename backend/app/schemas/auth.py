import uuid
from datetime import datetime
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field

from app.models.user import UserRole

SyntheticEmail = Annotated[str, Field(min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class ComplainantRegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: SyntheticEmail
    phone_number: str = Field(min_length=7, max_length=32)
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    email: SyntheticEmail
    password: str = Field(min_length=1, max_length=128)


class UserPublicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str
    role: UserRole
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime
    phone_number: str | None = None


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserPublicResponse


class AdminCreateUserRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: SyntheticEmail
    role: UserRole
    password: str = Field(min_length=10, max_length=128)


class AdminToggleUserRequest(BaseModel):
    is_active: bool
