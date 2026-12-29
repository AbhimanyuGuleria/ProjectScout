"""Normalized project catalog, provenance, classification, and embedding tables."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import DifficultyLevel, DurationBucket, HardwareLevel, SourceName
from app.models.types import enum_type

_SEARCH_VECTOR_EXPRESSION = (
    "to_tsvector('english'::regconfig, "
    "coalesce(title, '') || ' ' || coalesce(summary, '') || ' ' || "
    "coalesce(description, ''))"
)


class Project(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Canonical project record.

    Source facts are refreshed from connector responses. Heuristic enrichment
    lives in the separate ``*_confidence`` / ``enrichment_*`` fields and must
    never overwrite raw source records in ``project_sources``.
    """

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("stars_count IS NULL OR stars_count >= 0", name="stars_count_non_negative"),
        CheckConstraint("forks_count IS NULL OR forks_count >= 0", name="forks_count_non_negative"),
        CheckConstraint(
            "difficulty_confidence IS NULL OR "
            "(difficulty_confidence >= 0 AND difficulty_confidence <= 1)",
            name="difficulty_confidence_range",
        ),
        CheckConstraint(
            "duration_confidence IS NULL OR "
            "(duration_confidence >= 0 AND duration_confidence <= 1)",
            name="duration_confidence_range",
        ),
        CheckConstraint(
            "hardware_confidence IS NULL OR "
            "(hardware_confidence >= 0 AND hardware_confidence <= 1)",
            name="hardware_confidence_range",
        ),
        Index("ix_projects_search_vector", "search_vector", postgresql_using="gin"),
        Index("ix_projects_source_updated_at", "source_updated_at"),
    )

    # Source facts.
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_language: Mapped[str | None] = mapped_column(String(64), nullable=True)
    license: Mapped[str | None] = mapped_column(String(120), nullable=True)
    stars_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    forks_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Heuristic enrichment (kept separate from source facts).
    difficulty_level: Mapped[DifficultyLevel | None] = mapped_column(
        enum_type(DifficultyLevel, "difficulty_level", length=16), nullable=True
    )
    difficulty_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_duration: Mapped[DurationBucket | None] = mapped_column(
        enum_type(DurationBucket, "duration_bucket", length=24), nullable=True
    )
    duration_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    hardware_level: Mapped[HardwareLevel | None] = mapped_column(
        enum_type(HardwareLevel, "hardware_level", length=16), nullable=True
    )
    hardware_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    enrichment_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    enriched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Maintained full-text search vector used from Phase 5 onward.
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(_SEARCH_VECTOR_EXPRESSION, persisted=True),
        nullable=True,
        deferred=True,
    )


class ProjectSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "project_sources"
    __table_args__ = (
        UniqueConstraint("source", "external_id"),
        CheckConstraint("source_url ~* '^https?://'", name="source_url_http"),
        Index("ix_project_sources_project_id", "project_id"),
        Index("ix_project_sources_source_url", "source_url", postgresql_using="hash"),
        Index("ix_project_sources_retrieved_at", "retrieved_at"),
    )

    project_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    source: Mapped[SourceName] = mapped_column(
        enum_type(SourceName, "source_name", length=32), nullable=False
    )
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    attribution: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    source_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ProjectEmbedding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "project_embeddings"
    __table_args__ = (
        UniqueConstraint("project_id", "model"),
        CheckConstraint("dimensions = 384", name="dimensions_384"),
        Index(
            "ix_project_embeddings_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    model: Mapped[str] = mapped_column(String(160), nullable=False)
    dimensions: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=384, server_default=text("384")
    )
    embedding: Mapped[Any] = mapped_column(Vector(384), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class ProjectTechnology(Base):
    __tablename__ = "project_technologies"
    __table_args__ = (
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="confidence_range",
        ),
        Index("ix_project_technologies_skill_id", "skill_id"),
    )

    project_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        primary_key=True,
    )
    skill_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("skills.id", ondelete="CASCADE"),
        primary_key=True,
    )
    derivation_method: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    derived_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ProjectDomain(Base):
    __tablename__ = "project_domains"
    __table_args__ = (
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="confidence_range",
        ),
        Index("ix_project_domains_domain_id", "domain_id"),
    )

    project_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        primary_key=True,
    )
    domain_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("domains.id", ondelete="CASCADE"),
        primary_key=True,
    )
    derivation_method: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    derived_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ProjectCategory(Base):
    __tablename__ = "project_categories"
    __table_args__ = (
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="confidence_range",
        ),
        Index("ix_project_categories_category_id", "category_id"),
    )

    project_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        primary_key=True,
    )
    category_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="CASCADE"),
        primary_key=True,
    )
    derivation_method: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    derived_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
