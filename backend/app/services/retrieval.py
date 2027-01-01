"""Hybrid pgvector + PostgreSQL full-text retrieval with Reciprocal Rank Fusion."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import ColumnElement, exists, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.enums import DifficultyLevel, DurationBucket, HardwareLevel
from app.models.projects import (
    Project,
    ProjectCategory,
    ProjectDomain,
    ProjectEmbedding,
    ProjectTechnology,
)
from app.models.taxonomy import BranchDomain
from app.services.embeddings import EmbeddingError, EmbeddingProvider, normalize_vector

logger = structlog.get_logger(__name__)

# Constant SQL fragments (never user input) avoid binding a regconfig parameter.
_ENGLISH_REGCONFIG: Any = literal_column("'english'::regconfig")


@dataclass(frozen=True, slots=True)
class RetrievalFilters:
    difficulty: DifficultyLevel | None = None
    duration: DurationBucket | None = None
    hardware: HardwareLevel | None = None
    branch_id: UUID | None = None
    domain_ids: tuple[UUID, ...] = ()
    technology_ids: tuple[UUID, ...] = ()
    category_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class FusedCandidate:
    project_id: UUID
    rrf_score: float
    vector_rank: int | None
    keyword_rank: int | None
    cosine_similarity: float | None
    keyword_relevance: float | None


@dataclass(frozen=True, slots=True)
class RetrievalOutcome:
    candidates: tuple[FusedCandidate, ...]
    embedding_model: str | None
    degraded_reason: str | None

    @property
    def hybrid(self) -> bool:
        return self.embedding_model is not None


def reciprocal_rank_fusion(
    vector_ids: Sequence[UUID],
    keyword_ids: Sequence[UUID],
    *,
    k: int,
    vector_similarities: Mapping[UUID, float] | None = None,
    keyword_relevances: Mapping[UUID, float] | None = None,
    limit: int | None = None,
) -> list[FusedCandidate]:
    """Fuse ranked ID lists with ``sum(1 / (k + rank))`` and deterministic ties."""
    if k < 1:
        raise ValueError("RRF k must be positive")
    vector_ranks: dict[UUID, int] = {}
    for index, project_id in enumerate(vector_ids, start=1):
        vector_ranks.setdefault(project_id, index)
    keyword_ranks: dict[UUID, int] = {}
    for index, project_id in enumerate(keyword_ids, start=1):
        keyword_ranks.setdefault(project_id, index)

    fused: list[FusedCandidate] = []
    for project_id in dict.fromkeys([*vector_ranks, *keyword_ranks]):
        vector_rank = vector_ranks.get(project_id)
        keyword_rank = keyword_ranks.get(project_id)
        score = 0.0
        if vector_rank is not None:
            score += 1.0 / (k + vector_rank)
        if keyword_rank is not None:
            score += 1.0 / (k + keyword_rank)
        fused.append(
            FusedCandidate(
                project_id=project_id,
                rrf_score=round(score, 12),
                vector_rank=vector_rank,
                keyword_rank=keyword_rank,
                cosine_similarity=(
                    vector_similarities.get(project_id) if vector_similarities is not None else None
                ),
                keyword_relevance=(
                    keyword_relevances.get(project_id) if keyword_relevances is not None else None
                ),
            )
        )

    def _sort_key(candidate: FusedCandidate) -> tuple[float, int, str]:
        ranks = [
            rank for rank in (candidate.vector_rank, candidate.keyword_rank) if rank is not None
        ]
        return (-candidate.rrf_score, min(ranks), candidate.project_id.hex)

    fused.sort(key=_sort_key)
    if limit is not None:
        return fused[:limit]
    return fused


def _hard_filter_conditions(filters: RetrievalFilters) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if filters.difficulty is not None:
        conditions.append(Project.difficulty_level == filters.difficulty)
    if filters.duration is not None:
        conditions.append(Project.estimated_duration == filters.duration)
    if filters.hardware is not None:
        conditions.append(Project.hardware_level == filters.hardware)
    if filters.category_id is not None:
        conditions.append(
            exists(
                select(ProjectCategory.project_id).where(
                    ProjectCategory.project_id == Project.id,
                    ProjectCategory.category_id == filters.category_id,
                )
            )
        )
    if filters.domain_ids:
        conditions.append(
            exists(
                select(ProjectDomain.project_id).where(
                    ProjectDomain.project_id == Project.id,
                    ProjectDomain.domain_id.in_(filters.domain_ids),
                )
            )
        )
    if filters.technology_ids:
        conditions.append(
            exists(
                select(ProjectTechnology.project_id).where(
                    ProjectTechnology.project_id == Project.id,
                    ProjectTechnology.skill_id.in_(filters.technology_ids),
                )
            )
        )
    if filters.branch_id is not None:
        conditions.append(
            exists(
                select(ProjectDomain.project_id)
                .join(BranchDomain, BranchDomain.domain_id == ProjectDomain.domain_id)
                .where(
                    ProjectDomain.project_id == Project.id,
                    BranchDomain.branch_id == filters.branch_id,
                )
            )
        )
    return conditions


_FTS_STOPWORDS = frozenset(
    {
        "a", "am", "an", "and", "are", "as", "at", "based", "be", "build", "can",
        "cse", "do", "ece", "find", "for", "from", "good", "help", "how", "i",
        "idea", "ideas", "in", "into", "is", "it", "just", "like", "looking",
        "make", "me", "my", "need", "new", "of", "on", "or", "our", "please",
        "project", "projects", "related", "show", "some", "something", "student",
        "students", "subject", "suggest", "that", "the", "third", "this", "to",
        "unique", "uniques", "using", "want", "what", "which", "with", "would",
        "year",
    }
)


def _broad_or_tsquery_text(query_text: str) -> str | None:
    """Safely build an OR tsquery string from alphanumeric content tokens."""
    tokens = [
        tok
        for tok in re.findall(r"[a-z0-9]{2,}", query_text.casefold())
        if tok not in _FTS_STOPWORDS
    ]
    unique = list(dict.fromkeys(tokens))[:12]
    if len(unique) < 2:
        return None
    return " | ".join(unique)


async def _keyword_candidates(
    db: AsyncSession,
    *,
    query_text: str,
    conditions: Sequence[ColumnElement[bool]],
    limit: int,
) -> tuple[list[UUID], dict[UUID, float]]:
    tsquery = func.websearch_to_tsquery(_ENGLISH_REGCONFIG, query_text)
    rank_expression = func.ts_rank_cd(Project.search_vector, tsquery)
    statement = (
        select(Project.id, rank_expression.label("rank"))
        .where(Project.search_vector.op("@@")(tsquery))
        .where(*conditions)
        .order_by(rank_expression.desc(), Project.id.asc())
        .limit(limit)
    )
    rows = (await db.execute(statement)).all()
    ids: list[UUID] = []
    relevances: dict[UUID, float] = {}
    for project_id, rank_value in rows:
        parsed_id = project_id if isinstance(project_id, UUID) else UUID(str(project_id))
        ids.append(parsed_id)
        relevances[parsed_id] = float(rank_value)

    # Broaden multi-term / conversational queries with OR matching when strict
    # websearch_to_tsquery (implicit AND) returns too few candidates.
    if len(ids) < min(limit, 20):
        or_expr = _broad_or_tsquery_text(query_text)
        if or_expr is not None:
            or_tsquery = func.to_tsquery(_ENGLISH_REGCONFIG, or_expr)
            or_rank = func.ts_rank_cd(Project.search_vector, or_tsquery)
            or_stmt = (
                select(Project.id, or_rank.label("rank"))
                .where(Project.search_vector.op("@@")(or_tsquery))
                .where(*conditions)
                .order_by(or_rank.desc(), Project.id.asc())
                .limit(limit)
            )
            seen = set(ids)
            for project_id, rank_value in (await db.execute(or_stmt)).all():
                parsed_id = project_id if isinstance(project_id, UUID) else UUID(str(project_id))
                if parsed_id in seen:
                    continue
                seen.add(parsed_id)
                ids.append(parsed_id)
                relevances[parsed_id] = float(rank_value) * 0.8
                if len(ids) >= limit:
                    break
    return ids, relevances


async def _vector_candidates(
    db: AsyncSession,
    *,
    query_vector: Sequence[float],
    model: str,
    conditions: Sequence[ColumnElement[bool]],
    limit: int,
) -> tuple[list[UUID], dict[UUID, float]]:
    distance_expression = ProjectEmbedding.embedding.cosine_distance(list(query_vector))
    statement = (
        select(Project.id, distance_expression.label("distance"))
        .join(ProjectEmbedding, ProjectEmbedding.project_id == Project.id)
        .where(ProjectEmbedding.model == model)
        .where(*conditions)
        .order_by(distance_expression.asc(), Project.id.asc())
        .limit(limit)
    )
    rows = (await db.execute(statement)).all()
    ids: list[UUID] = []
    similarities: dict[UUID, float] = {}
    for project_id, distance in rows:
        parsed_id = project_id if isinstance(project_id, UUID) else UUID(str(project_id))
        ids.append(parsed_id)
        similarities[parsed_id] = 1.0 - float(distance)
    return ids, similarities


async def _candidate_similarities(
    db: AsyncSession,
    *,
    project_ids: Sequence[UUID],
    query_vector: Sequence[float],
    model: str,
) -> dict[UUID, float]:
    if not project_ids:
        return {}
    similarity_expression: Any = 1.0 - ProjectEmbedding.embedding.cosine_distance(
        list(query_vector)
    )
    rows = (
        await db.execute(
            select(ProjectEmbedding.project_id, similarity_expression.label("similarity")).where(
                ProjectEmbedding.model == model,
                ProjectEmbedding.project_id.in_(project_ids),
            )
        )
    ).all()
    similarities: dict[UUID, float] = {}
    for project_id, similarity in rows:
        parsed_id = project_id if isinstance(project_id, UUID) else UUID(str(project_id))
        similarities[parsed_id] = float(similarity)
    return similarities


async def retrieve_candidates(
    db: AsyncSession,
    settings: Settings,
    provider: EmbeddingProvider,
    *,
    query_text: str,
    filters: RetrievalFilters,
) -> RetrievalOutcome:
    """Retrieve top candidates from both retrievers and fuse them with RRF.

    Embedding failures degrade truthfully to keyword-only retrieval instead of
    failing the request or fabricating semantic scores.
    """
    query_vector: list[float] | None = None
    degraded_reason: str | None = None
    try:
        raw_vector = await asyncio.to_thread(provider.embed_query, query_text)
        query_vector = normalize_vector(raw_vector, context="Query embedding")
    except Exception as exc:  # Provider failures degrade honestly to keyword-only.
        degraded_reason = exc.code if isinstance(exc, EmbeddingError) else "EMBEDDING_UNAVAILABLE"
        logger.warning(
            "retrieval.query_embedding_unavailable",
            error_code=degraded_reason,
            error_type=type(exc).__name__,
        )

    conditions = _hard_filter_conditions(filters)
    keyword_ids, keyword_relevances = await _keyword_candidates(
        db,
        query_text=query_text,
        conditions=conditions,
        limit=settings.search_keyword_candidates,
    )

    vector_ids: list[UUID] = []
    vector_similarities: dict[UUID, float] = {}
    if query_vector is not None:
        vector_ids, vector_similarities = await _vector_candidates(
            db,
            query_vector=query_vector,
            model=provider.config_key,
            conditions=conditions,
            limit=settings.search_vector_candidates,
        )

    fused = reciprocal_rank_fusion(
        vector_ids,
        keyword_ids,
        k=settings.search_rrf_k,
        vector_similarities=vector_similarities,
        keyword_relevances=keyword_relevances,
        limit=settings.search_candidate_pool_limit,
    )

    # Score every pooled candidate (including keyword-only ones) against the
    # same query embedding so the semantic component reflects stored evidence.
    if query_vector is not None and fused:
        similarities = await _candidate_similarities(
            db,
            project_ids=[candidate.project_id for candidate in fused],
            query_vector=query_vector,
            model=provider.config_key,
        )
        fused = [
            replace(
                candidate,
                cosine_similarity=similarities.get(candidate.project_id),
            )
            for candidate in fused
        ]

    return RetrievalOutcome(
        candidates=tuple(fused),
        embedding_model=provider.config_key if query_vector is not None else None,
        degraded_reason=degraded_reason,
    )
