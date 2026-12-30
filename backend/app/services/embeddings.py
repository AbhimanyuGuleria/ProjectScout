"""Local embedding providers, deterministic project documents, and backfill."""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import math
import re
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, Protocol, cast
from uuid import UUID

import structlog
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.projects import (
    Project,
    ProjectCategory,
    ProjectDomain,
    ProjectEmbedding,
    ProjectTechnology,
)
from app.models.taxonomy import Category, Domain, Skill

logger = structlog.get_logger(__name__)

EMBEDDING_DIMENSIONS = 384
BGE_MODEL_ID = "BAAI/bge-small-en-v1.5"
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
DOCUMENT_COMPOSITION_VERSION = "doc-v1"
QUERY_CONFIG_VERSION = "query-v1"
HASHING_MODEL_ID = "projectscout/hashing-embedding-v1"
HASHING_CONFIG_VERSION = "hash-v1"
EMBEDDING_CONFIG_MAX_LENGTH = 160

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class EmbeddingError(Exception):
    """Expected embedding failure with a stable code and retry classification."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class EmbeddingProvider(Protocol):
    """Synchronous text embedding interface used by retrieval and workers."""

    @property
    def model_id(self) -> str: ...

    @property
    def config_key(self) -> str: ...

    @property
    def config_version(self) -> str: ...

    @property
    def dimensions(self) -> int: ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def normalize_vector(values: Sequence[object], *, context: str) -> list[float]:
    """Validate a 384-dimensional finite vector and L2-normalize it."""
    if len(values) != EMBEDDING_DIMENSIONS:
        raise EmbeddingError(
            "EMBEDDING_INVALID_VECTOR",
            f"{context} returned {len(values)} dimensions; expected {EMBEDDING_DIMENSIONS}.",
        )
    vector: list[float] = []
    for raw_value in values:
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
            raise EmbeddingError(
                "EMBEDDING_INVALID_VECTOR",
                f"{context} returned a non-numeric embedding value.",
            )
        value = float(raw_value)
        if not math.isfinite(value):
            raise EmbeddingError(
                "EMBEDDING_INVALID_VECTOR",
                f"{context} returned a non-finite embedding value.",
            )
        vector.append(value)
    norm = math.sqrt(sum(value * value for value in vector))
    if norm <= 1e-12:
        raise EmbeddingError(
            "EMBEDDING_INVALID_VECTOR",
            f"{context} returned a zero-length embedding vector.",
        )
    return [round(value / norm, 8) for value in vector]


def _normalize_vectors(
    raw_vectors: Sequence[Sequence[object]],
    *,
    context: str,
) -> list[list[float]]:
    return [normalize_vector(vector, context=context) for vector in raw_vectors]


class BgeSmallEmbeddingProvider:
    """Local SentenceTransformers provider for ``BAAI/bge-small-en-v1.5``."""

    def __init__(
        self,
        *,
        model_id: str = BGE_MODEL_ID,
        revision: str = "main",
        device: str = "cpu",
        batch_size: int = 32,
    ) -> None:
        self._model_id = model_id
        self._revision = revision
        self._device = device
        self._batch_size = batch_size
        self._model: Any | None = None
        self._lock = threading.Lock()

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def config_version(self) -> str:
        return f"{DOCUMENT_COMPOSITION_VERSION}+{QUERY_CONFIG_VERSION}"

    @property
    def config_key(self) -> str:
        return f"{self._model_id}@{self._revision}#{self.config_version}"

    @property
    def dimensions(self) -> int:
        return EMBEDDING_DIMENSIONS

    def _load_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                module = importlib.import_module("sentence_transformers")
            except ImportError as exc:
                raise EmbeddingError(
                    "EMBEDDING_DEPENDENCY_MISSING",
                    "The local embedding runtime is not installed; "
                    "keyword-only retrieval remains available.",
                ) from exc
            try:
                model_class = cast(Any, module).SentenceTransformer
                self._model = model_class(
                    self._model_id,
                    revision=self._revision,
                    device=self._device,
                    trust_remote_code=False,
                )
            except Exception as exc:  # pragma: no cover - runtime-specific failure path
                logger.warning(
                    "embedding.model_load_failed",
                    model=self._model_id,
                    error_type=type(exc).__name__,
                )
                raise EmbeddingError(
                    "EMBEDDING_MODEL_LOAD_FAILED",
                    "The local embedding model could not be loaded; "
                    "keyword-only retrieval remains available.",
                    retryable=True,
                ) from exc
        return self._model

    def _encode(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load_model()
        try:
            raw = model.encode(
                list(texts),
                batch_size=self._batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        except Exception as exc:  # pragma: no cover - runtime-specific failure path
            logger.warning(
                "embedding.encode_failed",
                model=self._model_id,
                error_type=type(exc).__name__,
            )
            raise EmbeddingError(
                "EMBEDDING_ENCODE_FAILED",
                "The local embedding model failed to encode text; "
                "keyword-only retrieval remains available.",
                retryable=True,
            ) from exc
        if isinstance(raw, list):
            matrix: Sequence[Sequence[object]] = [list(row) for row in raw]
        else:
            matrix = [list(row) for row in raw.tolist()]
        return _normalize_vectors(matrix, context="Embedding model")

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._encode(texts)

    def embed_query(self, text: str) -> list[float]:
        vectors = self._encode([f"{BGE_QUERY_PREFIX}{text}"])
        return vectors[0]


class HashingEmbeddingProvider:
    """Deterministic offline provider for tests and non-production development."""

    def __init__(self) -> None:
        self._model_id = HASHING_MODEL_ID

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def config_version(self) -> str:
        return HASHING_CONFIG_VERSION

    @property
    def config_key(self) -> str:
        return self._model_id

    @property
    def dimensions(self) -> int:
        return EMBEDDING_DIMENSIONS

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        tokens = _TOKEN_RE.findall(text.casefold())
        if not tokens:
            tokens = [text.casefold() or "empty"]
        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % EMBEDDING_DIMENSIONS
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign
        return normalize_vector(vector, context="Hashing embedding provider")

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "hashing":
        return HashingEmbeddingProvider()
    return BgeSmallEmbeddingProvider(
        model_id=settings.embedding_model,
        revision=settings.embedding_model_revision,
        device=settings.embedding_device,
        batch_size=settings.embedding_batch_size,
    )


_PROVIDER_CACHE: dict[tuple[str, str, str, str, int], EmbeddingProvider] = {}
_PROVIDER_CACHE_LOCK = threading.Lock()


def get_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Return a cached provider for worker/CLI callers so models load once."""
    key = (
        settings.embedding_provider,
        settings.embedding_model,
        settings.embedding_model_revision,
        settings.embedding_device,
        settings.embedding_batch_size,
    )
    with _PROVIDER_CACHE_LOCK:
        provider = _PROVIDER_CACHE.get(key)
        if provider is None:
            provider = build_embedding_provider(settings)
            _PROVIDER_CACHE[key] = provider
        return provider


def clear_embedding_provider_cache() -> None:
    with _PROVIDER_CACHE_LOCK:
        _PROVIDER_CACHE.clear()


@dataclass(frozen=True, slots=True)
class ProjectDocument:
    text: str
    content_hash: str


def compose_project_document(
    *,
    title: str,
    summary: str | None,
    description: str | None,
    primary_language: str | None,
    technologies: Sequence[str],
    domains: Sequence[str],
    categories: Sequence[str],
    max_chars: int,
) -> ProjectDocument:
    """Compose a deterministic, labelled document from facts and derived tags."""
    sections: list[str] = [f"Title: {title.strip()}"]
    if summary and summary.strip():
        sections.append(f"Summary: {summary.strip()}")
    if description and description.strip():
        sections.append(f"Description: {description.strip()}")
    if primary_language and primary_language.strip():
        sections.append(f"Primary language: {primary_language.strip()}")
    for label, values in (
        ("Technologies", technologies),
        ("Domains", domains),
        ("Project types", categories),
    ):
        cleaned = sorted({value.strip() for value in values if value.strip()}, key=str.casefold)
        if cleaned:
            sections.append(f"{label}: {', '.join(cleaned)}")
    text = "\n".join(sections)
    if len(text) > max_chars:
        text = text[:max_chars].rstrip()
    return ProjectDocument(
        text=text,
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )


@dataclass(frozen=True, slots=True)
class ProjectEmbeddingOutcome:
    project_id: UUID
    model: str
    status: Literal["embedded", "skipped"]

    def as_dict(self) -> dict[str, Any]:
        return {
            "project_id": str(self.project_id),
            "model": self.model,
            "status": self.status,
        }


@dataclass(frozen=True, slots=True)
class EmbeddingBackfillSummary:
    model: str
    examined: int
    embedded: int
    skipped: int
    embedded_project_ids: tuple[UUID, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "examined": self.examined,
            "embedded": self.embedded,
            "skipped": self.skipped,
            "embedded_project_ids": [str(project_id) for project_id in self.embedded_project_ids],
        }


async def _load_tag_labels(
    db: AsyncSession,
    project_ids: Sequence[UUID],
) -> tuple[dict[UUID, list[str]], dict[UUID, list[str]], dict[UUID, list[str]]]:
    if not project_ids:
        return {}, {}, {}
    technology_rows = (
        await db.execute(
            select(ProjectTechnology.project_id, Skill.name)
            .join(Skill, Skill.id == ProjectTechnology.skill_id)
            .where(ProjectTechnology.project_id.in_(project_ids))
            .order_by(ProjectTechnology.project_id, Skill.sort_order, Skill.name)
        )
    ).all()
    domain_rows = (
        await db.execute(
            select(ProjectDomain.project_id, Domain.name)
            .join(Domain, Domain.id == ProjectDomain.domain_id)
            .where(ProjectDomain.project_id.in_(project_ids))
            .order_by(ProjectDomain.project_id, Domain.sort_order, Domain.name)
        )
    ).all()
    category_rows = (
        await db.execute(
            select(ProjectCategory.project_id, Category.name)
            .join(Category, Category.id == ProjectCategory.category_id)
            .where(ProjectCategory.project_id.in_(project_ids))
            .order_by(ProjectCategory.project_id, Category.sort_order, Category.name)
        )
    ).all()

    def _group(rows: Sequence[Any]) -> dict[UUID, list[str]]:
        grouped: dict[UUID, list[str]] = {}
        for project_id, name in rows:
            grouped.setdefault(project_id, []).append(str(name))
        return grouped

    return _group(technology_rows), _group(domain_rows), _group(category_rows)


async def _document_for_project(
    project: Project,
    *,
    technologies: Sequence[str],
    domains: Sequence[str],
    categories: Sequence[str],
    max_chars: int,
) -> ProjectDocument:
    return compose_project_document(
        title=project.title,
        summary=project.summary,
        description=project.description,
        primary_language=project.primary_language,
        technologies=technologies,
        domains=domains,
        categories=categories,
        max_chars=max_chars,
    )


async def _upsert_embedding(
    db: AsyncSession,
    *,
    project_id: UUID,
    model: str,
    vector: Sequence[float],
    content_hash: str,
) -> None:
    statement = (
        pg_insert(ProjectEmbedding)
        .values(
            project_id=project_id,
            model=model,
            dimensions=EMBEDDING_DIMENSIONS,
            embedding=list(vector),
            content_hash=content_hash,
        )
        .on_conflict_do_update(
            constraint="uq_project_embeddings_project_id_model",
            set_={
                "dimensions": EMBEDDING_DIMENSIONS,
                "embedding": list(vector),
                "content_hash": content_hash,
                "updated_at": func.now(),
            },
        )
    )
    await db.execute(statement)


async def embed_project(
    db: AsyncSession,
    settings: Settings,
    provider: EmbeddingProvider,
    project_id: UUID,
    *,
    force: bool = False,
) -> ProjectEmbeddingOutcome:
    """Embed one project when missing or when its deterministic content changed."""
    project = await db.get(Project, project_id)
    if project is None:
        raise EmbeddingError("PROJECT_NOT_FOUND", "Project not found.")
    technologies, domains, categories = await _load_tag_labels(db, [project_id])
    document = await _document_for_project(
        project,
        technologies=technologies.get(project_id, []),
        domains=domains.get(project_id, []),
        categories=categories.get(project_id, []),
        max_chars=settings.embedding_max_document_chars,
    )
    existing = (
        await db.execute(
            select(ProjectEmbedding).where(
                ProjectEmbedding.project_id == project_id,
                ProjectEmbedding.model == provider.config_key,
            )
        )
    ).scalar_one_or_none()
    if existing is not None and existing.content_hash == document.content_hash and not force:
        return ProjectEmbeddingOutcome(
            project_id=project_id,
            model=provider.config_key,
            status="skipped",
        )

    vectors = await asyncio.to_thread(provider.embed_documents, [document.text])
    if len(vectors) != 1:
        raise EmbeddingError(
            "EMBEDDING_INVALID_RESPONSE",
            "Embedding provider returned an unexpected number of vectors.",
        )
    vector = normalize_vector(vectors[0], context="Embedding provider")
    await _upsert_embedding(
        db,
        project_id=project_id,
        model=provider.config_key,
        vector=vector,
        content_hash=document.content_hash,
    )
    await db.commit()
    return ProjectEmbeddingOutcome(
        project_id=project_id,
        model=provider.config_key,
        status="embedded",
    )


async def backfill_project_embeddings(
    db: AsyncSession,
    settings: Settings,
    provider: EmbeddingProvider,
    *,
    project_ids: Sequence[UUID] | None = None,
    limit: int = 100,
    force: bool = False,
) -> EmbeddingBackfillSummary:
    """Embed up to ``limit`` missing or stale project documents."""
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    if project_ids is not None:
        requested_ids = list(dict.fromkeys(project_ids))
        if not requested_ids:
            return EmbeddingBackfillSummary(
                model=provider.config_key,
                examined=0,
                embedded=0,
                skipped=0,
                embedded_project_ids=(),
            )
        projects = {
            project.id: project
            for project in (
                await db.scalars(select(Project).where(Project.id.in_(requested_ids)))
            ).all()
        }
        missing = [project_id for project_id in requested_ids if project_id not in projects]
        if missing:
            raise EmbeddingError(
                "PROJECT_NOT_FOUND", "One or more requested projects do not exist."
            )
        ordered_projects = [projects[project_id] for project_id in requested_ids]
    else:
        ordered_projects = list(
            (
                await db.scalars(
                    select(Project).order_by(Project.created_at.asc(), Project.id.asc())
                )
            ).all()
        )
    all_ids = [project.id for project in ordered_projects]
    technologies, domains, categories = await _load_tag_labels(db, all_ids)
    existing_hashes = dict(
        (
            await db.execute(
                select(ProjectEmbedding.project_id, ProjectEmbedding.content_hash).where(
                    ProjectEmbedding.model == provider.config_key,
                    ProjectEmbedding.project_id.in_(all_ids),
                )
            )
        ).all()
    )

    selected: list[tuple[Project, ProjectDocument]] = []
    skipped = 0
    for project in ordered_projects:
        document = await _document_for_project(
            project,
            technologies=technologies.get(project.id, []),
            domains=domains.get(project.id, []),
            categories=categories.get(project.id, []),
            max_chars=settings.embedding_max_document_chars,
        )
        if not force and existing_hashes.get(project.id) == document.content_hash:
            skipped += 1
            continue
        if len(selected) < limit:
            selected.append((project, document))
        elif project_ids is not None:
            break

    if not selected:
        return EmbeddingBackfillSummary(
            model=provider.config_key,
            examined=len(ordered_projects),
            embedded=0,
            skipped=skipped,
            embedded_project_ids=(),
        )

    vectors = await asyncio.to_thread(
        provider.embed_documents,
        [document.text for _, document in selected],
    )
    if len(vectors) != len(selected):
        raise EmbeddingError(
            "EMBEDDING_INVALID_RESPONSE",
            "Embedding provider returned an unexpected number of vectors.",
        )
    normalized = [normalize_vector(vector, context="Embedding provider") for vector in vectors]
    now = datetime.now(UTC)
    for (project, document), vector in zip(selected, normalized, strict=True):
        await _upsert_embedding(
            db,
            project_id=project.id,
            model=provider.config_key,
            vector=vector,
            content_hash=document.content_hash,
        )
    await db.commit()
    logger.info(
        "embeddings.backfill_completed",
        model=provider.config_key,
        examined=len(ordered_projects),
        embedded=len(selected),
        skipped=skipped,
        at=now.isoformat(),
    )
    return EmbeddingBackfillSummary(
        model=provider.config_key,
        examined=len(ordered_projects),
        embedded=len(selected),
        skipped=skipped,
        embedded_project_ids=tuple(project.id for project, _ in selected),
    )
