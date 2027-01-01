"""Identity, authentication, and student profile tables."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    AuthTokenType,
    DifficultyLevel,
    DurationBucket,
    HardwareLevel,
    SkillProficiency,
    StudyLevel,
    UserStatus,
)
from app.models.types import enum_type


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint(
            "username IS NULL OR username = lower(username)",
            name="username_lowercase",
        ),
    )

    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    username: Mapped[str | None] = mapped_column(String(30), nullable=True, unique=True)
    google_sub: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[UserStatus] = mapped_column(
        enum_type(UserStatus, "user_status", length=16),
        nullable=False,
        default=UserStatus.ACTIVE,
        server_default=text("'active'"),
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthSession(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        Index("ix_auth_sessions_user_active", "user_id", "revoked_at"),
        Index("ix_auth_sessions_expires_at", "expires_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    csrf_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthToken(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "auth_tokens"
    __table_args__ = (
        Index("ix_auth_tokens_user_type_consumed", "user_id", "token_type", "consumed_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_type: Mapped[AuthTokenType] = mapped_column(
        enum_type(AuthTokenType, "auth_token_type", length=32),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StudentProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "student_profiles"
    __table_args__ = (
        CheckConstraint(
            "weekly_hours IS NULL OR (weekly_hours >= 1 AND weekly_hours <= 80)",
            name="weekly_hours_range",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    academic_branch_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("academic_branches.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    specialization_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("specializations.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    study_level: Mapped[StudyLevel | None] = mapped_column(
        enum_type(StudyLevel, "study_level", length=16),
        nullable=True,
    )
    learning_goals: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_difficulty: Mapped[DifficultyLevel | None] = mapped_column(
        enum_type(DifficultyLevel, "difficulty_level", length=16),
        nullable=True,
    )
    available_duration: Mapped[DurationBucket | None] = mapped_column(
        enum_type(DurationBucket, "duration_bucket", length=24),
        nullable=True,
    )
    available_hardware: Mapped[HardwareLevel | None] = mapped_column(
        enum_type(HardwareLevel, "hardware_level", length=16),
        nullable=True,
    )
    preferred_category_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    weekly_hours: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)


class UserSkill(TimestampMixin, Base):
    __tablename__ = "user_skills"
    __table_args__ = (Index("ix_user_skills_skill_id", "skill_id"),)

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    skill_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("skills.id", ondelete="CASCADE"),
        primary_key=True,
    )
    proficiency: Mapped[SkillProficiency] = mapped_column(
        enum_type(SkillProficiency, "skill_proficiency", length=16),
        nullable=False,
        default=SkillProficiency.INTERMEDIATE,
        server_default=text("'intermediate'"),
    )


class UserDomain(Base):
    __tablename__ = "user_domains"
    __table_args__ = (Index("ix_user_domains_domain_id", "domain_id"),)

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    domain_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("domains.id", ondelete="CASCADE"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
