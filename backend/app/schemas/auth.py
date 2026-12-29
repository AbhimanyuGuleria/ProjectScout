"""Request and response models for authentication and session endpoints."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
)

from app.models.enums import UserStatus


def _normalize_email(value: EmailStr) -> str:
    return str(value).strip().lower()


def _validate_password(value: SecretStr) -> SecretStr:
    raw = value.get_secret_value()
    if len(raw) < 12:
        raise ValueError("Password must be at least 12 characters long.")
    if len(raw) > 128:
        raise ValueError("Password must be at most 128 characters long.")
    if not raw.strip():
        raise ValueError("Password must not be only whitespace.")
    return value


NormalizedEmail = Annotated[EmailStr, AfterValidator(_normalize_email)]
NewPassword = Annotated[SecretStr, AfterValidator(_validate_password)]
TokenInput = Annotated[str, Field(min_length=20, max_length=512)]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalizedEmail
    password: NewPassword


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalizedEmail
    password: Annotated[SecretStr, Field(max_length=128)]


class VerifyEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: TokenInput


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalizedEmail


class PasswordResetConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: TokenInput
    new_password: NewPassword


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    status: UserStatus
    email_verified_at: datetime | None
    created_at: datetime


class SessionInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    absolute_expires_at: datetime


class SessionResponse(BaseModel):
    user: UserRead
    session: SessionInfo


class MessageResponse(BaseModel):
    message: str


class VerifyEmailResponse(BaseModel):
    status: Literal["verified"] = "verified"
    verified_at: datetime


class PasswordResetResponse(BaseModel):
    status: Literal["password_reset"] = "password_reset"
