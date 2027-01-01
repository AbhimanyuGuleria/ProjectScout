"""Request and response models for authentication and session endpoints."""

import re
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
    model_validator,
)

from app.models.enums import UserStatus

_USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{1,28}[a-z0-9]$")


def _normalize_email(value: EmailStr) -> str:
    return str(value).strip().lower()


def _normalize_username(value: str) -> str:
    cleaned = value.strip().lower()
    if len(cleaned) < 3 or len(cleaned) > 30:
        raise ValueError("Username must be between 3 and 30 characters long.")
    if "@" in cleaned or not _USERNAME_PATTERN.fullmatch(cleaned):
        raise ValueError(
            "Username may only use letters, numbers, dots, underscores, and hyphens, "
            "and must start and end with a letter or number."
        )
    return cleaned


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
NormalizedUsername = Annotated[str, AfterValidator(_normalize_username)]
NewPassword = Annotated[SecretStr, AfterValidator(_validate_password)]
TokenInput = Annotated[str, Field(min_length=20, max_length=512)]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalizedEmail
    username: NormalizedUsername | None = None
    password: NewPassword


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: Annotated[str | None, Field(max_length=254)] = None
    email: NormalizedEmail | None = None
    password: Annotated[SecretStr, Field(max_length=128)]

    @model_validator(mode="after")
    def require_identifier_or_email(self) -> "LoginRequest":
        raw = self.identifier if self.identifier is not None else self.email
        if raw is None or not str(raw).strip():
            raise ValueError("Enter your email address or username.")
        normalized = str(raw).strip().lower()
        self.identifier = normalized
        return self


class UpdateUsernameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: NormalizedUsername


class UsernameAvailabilityRead(BaseModel):
    username: str
    available: bool
    message: str


class AuthProvidersRead(BaseModel):
    google_enabled: bool
    username_login_enabled: bool = True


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
    username: str | None = None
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
