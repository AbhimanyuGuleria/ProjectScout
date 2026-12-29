"""Controlled vocabularies shared by ORM models, schemas, and services."""

from enum import StrEnum


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class AuthTokenType(StrEnum):
    EMAIL_VERIFICATION = "email_verification"
    PASSWORD_RESET = "password_reset"


class StudyLevel(StrEnum):
    UNDERGRADUATE = "undergraduate"
    POSTGRADUATE = "postgraduate"
    OTHER = "other"


class DifficultyLevel(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class DurationBucket(StrEnum):
    UP_TO_1_MONTH = "up_to_1_month"
    ONE_TO_3_MONTHS = "1_to_3_months"
    THREE_PLUS_MONTHS = "3_plus_months"


class HardwareLevel(StrEnum):
    NONE = "none"
    BASIC = "basic"
    GPU = "gpu"
    SPECIALIZED = "specialized"


class SkillProficiency(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class SourceName(StrEnum):
    GITHUB = "github"
    ARXIV = "arxiv"
    HUGGINGFACE = "huggingface"


class GenerationStatus(StrEnum):
    PENDING = "pending"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class AnalysisType(StrEnum):
    FIT = "fit"
    GAP = "gap"
    COMBINED = "combined"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
