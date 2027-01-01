"""Project detail, view recording, and saved-project services."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.models.personalization import ProjectView, SavedProject
from app.models.projects import Project
from app.schemas.projects import (
    ProjectDetailRead,
    ProjectImprovementRead,
    ProjectViewRead,
    SavedProjectRead,
    SavedProjectsResponse,
)
from app.services.ai import (
    IMPROVEMENT_PROMPT_VERSION,
    AiError,
    AiProvider,
    build_project_improvement_prompts,
    generate_and_validate_project_improvement,
    get_ai_provider,
)
from app.services.profile import get_profile_overview
from app.services.rate_limit import consume_rate_limits, user_rate_rule
from app.services.search import _build_project_read, _load_project_bundles

_PROJECT_VIEW_RATE_SCOPE = "project_view"
_PROJECT_IMPROVE_RATE_SCOPE = "project_improve"
_IMPROVE_CACHE_TTL_SECONDS = 24 * 60 * 60
_IMPROVE_CACHE_MAX_ENTRIES = 256
_IMPROVE_CACHE: dict[str, tuple[float, ProjectImprovementRead]] = {}
_AI_IMPROVE_DISABLED_MESSAGE = (
    "AI suggestions are not switched on for this server yet. "
    "Everything else still works without them."
)


def clear_improvement_cache() -> None:
    """Clear in-process AI suggestion cache (used in tests)."""
    _IMPROVE_CACHE.clear()


def _improvement_cache_key(
    project_id: UUID,
    context: dict[str, Any],
    provider_name: str,
    model_name: str | None,
) -> str:
    raw = json.dumps(
        {
            "project_id": str(project_id),
            "context": context,
            "provider": provider_name,
            "model": model_name,
            "prompt_version": IMPROVEMENT_PROMPT_VERSION,
        },
        sort_keys=True,
        ensure_ascii=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def _require_project(db: AsyncSession, project_id: UUID) -> Project:
    project = await db.get(Project, project_id)
    if project is None:
        raise AppError(code="NOT_FOUND", message="Project not found.", status_code=404)
    return project


async def get_project_detail(
    db: AsyncSession,
    user_id: UUID,
    project_id: UUID,
) -> ProjectDetailRead:
    """Return full project detail with provenance, tags, estimates, and user state."""
    bundles = await _load_project_bundles(db, [project_id])
    bundle = bundles.get(project_id)
    if bundle is None:
        raise AppError(code="NOT_FOUND", message="Project not found.", status_code=404)

    saved = await db.scalar(
        select(SavedProject).where(
            SavedProject.user_id == user_id,
            SavedProject.project_id == project_id,
        )
    )
    view_stats = (
        await db.execute(
            select(func.count(ProjectView.id), func.max(ProjectView.viewed_at)).where(
                ProjectView.user_id == user_id,
                ProjectView.project_id == project_id,
            )
        )
    ).one()
    view_count = int(view_stats[0] or 0)
    last_viewed_at = view_stats[1]

    evidence_ids = [str(project_id), *[str(source.id) for source in bundle.sources]]
    return ProjectDetailRead(
        project=_build_project_read(bundle),
        is_saved=saved is not None,
        saved_at=saved.created_at if saved is not None else None,
        view_count=view_count,
        last_viewed_at=last_viewed_at,
        evidence_ids=evidence_ids,
    )


def _improvement_grounding_context(
    bundle: Any,
    student_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    project = bundle.project
    context: dict[str, Any] = {
        "project": {
            "title": project.title,
            "summary": project.summary,
            "description": project.description,
            "primary_language": project.primary_language,
            "license": project.license,
            "stars_count": project.stars_count,
            "forks_count": project.forks_count,
            "technologies": [tag.name for tag in bundle.technologies],
            "domains": [tag.name for tag in bundle.domains],
            "categories": [tag.name for tag in bundle.categories],
            "estimated_difficulty": project.difficulty_level.value
            if project.difficulty_level is not None
            else None,
            "estimated_duration": project.estimated_duration.value
            if project.estimated_duration is not None
            else None,
            "hardware_level": project.hardware_level.value
            if project.hardware_level is not None
            else None,
            "listed_on": sorted({source.source.value for source in bundle.sources}),
        }
    }
    if student_profile:
        context["student_profile"] = student_profile
    return context


async def _load_student_blueprint_context(
    db: AsyncSession,
    user_id: UUID,
) -> dict[str, Any] | None:
    overview = await get_profile_overview(db, user_id)
    data: dict[str, Any] = {}
    if overview.profile is not None:
        profile = overview.profile
        if profile.study_level is not None:
            data["study_level"] = profile.study_level.value
        if profile.learning_goals:
            data["learning_goals"] = profile.learning_goals[:400]
        if profile.preferred_difficulty is not None:
            data["preferred_difficulty"] = profile.preferred_difficulty.value
        if profile.available_duration is not None:
            data["available_duration"] = profile.available_duration.value
        if profile.available_hardware is not None:
            data["available_hardware"] = profile.available_hardware.value
        if profile.weekly_hours is not None:
            data["weekly_hours"] = profile.weekly_hours
    if overview.skills:
        data["skills"] = [
            f"{item.skill.name} ({item.proficiency.value})"
            for item in overview.skills[:15]
        ]
    if overview.domains:
        data["target_domains"] = [domain.name for domain in overview.domains[:10]]
    return data or None


async def improve_project(
    db: AsyncSession,
    settings: Settings,
    user_id: UUID,
    project_id: UUID,
    *,
    provider: AiProvider | None = None,
    refresh: bool = False,
) -> ProjectImprovementRead:
    """Generate a grounded student build blueprint for a stored project."""
    bundles = await _load_project_bundles(db, [project_id])
    bundle = bundles.get(project_id)
    if bundle is None:
        raise AppError(code="NOT_FOUND", message="Project not found.", status_code=404)

    ai_provider = provider if provider is not None else get_ai_provider(settings)
    if ai_provider.name == "disabled":
        raise AppError(
            code="AI_DISABLED",
            message=_AI_IMPROVE_DISABLED_MESSAGE,
            status_code=503,
        )
    student_context = await _load_student_blueprint_context(db, user_id)
    context = _improvement_grounding_context(bundle, student_context)
    cache_key = _improvement_cache_key(project_id, context, ai_provider.name, ai_provider.model)
    if not refresh:
        cached = _IMPROVE_CACHE.get(cache_key)
        if cached is not None:
            expires_at, cached_result = cached
            if time.monotonic() < expires_at:
                return cached_result
            _IMPROVE_CACHE.pop(cache_key, None)

    if settings.rate_limit_enabled:
        await consume_rate_limits(
            db,
            [
                user_rate_rule(
                    scope=_PROJECT_IMPROVE_RATE_SCOPE,
                    user_id=user_id,
                    limit=settings.summary_rate_limit_requests,
                    window_seconds=settings.summary_rate_limit_window_seconds,
                )
            ],
        )

    system_prompt, user_prompt = build_project_improvement_prompts(
        project_context=context,
        max_context_chars=settings.ai_max_context_chars,
    )
    try:
        validated = await generate_and_validate_project_improvement(
            ai_provider,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
    except AiError as exc:
        raise AppError(
            code=exc.code,
            message=exc.message,
            status_code=exc.status_code,
        ) from exc
    result = ProjectImprovementRead(
        project_id=project_id,
        content=validated.content,
        provider=validated.provider,
        model=validated.model,
        generated_at=datetime.now(UTC),
    )
    if len(_IMPROVE_CACHE) >= _IMPROVE_CACHE_MAX_ENTRIES:
        oldest_key = min(_IMPROVE_CACHE, key=lambda key: _IMPROVE_CACHE[key][0])
        _IMPROVE_CACHE.pop(oldest_key, None)
    _IMPROVE_CACHE[cache_key] = (time.monotonic() + _IMPROVE_CACHE_TTL_SECONDS, result)
    return result


async def record_project_view(
    db: AsyncSession,
    settings: Settings,
    user_id: UUID,
    project_id: UUID,
) -> ProjectViewRead:
    """Record a project view for the authenticated user."""
    if settings.rate_limit_enabled:
        await consume_rate_limits(
            db,
            [
                user_rate_rule(
                    scope=_PROJECT_VIEW_RATE_SCOPE,
                    user_id=user_id,
                    limit=settings.project_view_rate_limit_requests,
                    window_seconds=settings.project_view_rate_limit_window_seconds,
                )
            ],
        )
    await _require_project(db, project_id)
    view = ProjectView(user_id=user_id, project_id=project_id)
    db.add(view)
    await db.flush()
    await db.refresh(view)
    await db.commit()
    return ProjectViewRead(id=view.id, project_id=view.project_id, viewed_at=view.viewed_at)


async def list_saved_projects(
    db: AsyncSession,
    user_id: UUID,
) -> SavedProjectsResponse:
    """List the authenticated user's saved projects, newest first."""
    rows = (
        await db.scalars(
            select(SavedProject)
            .where(SavedProject.user_id == user_id)
            .order_by(SavedProject.created_at.desc(), SavedProject.project_id.asc())
        )
    ).all()
    project_ids = [row.project_id for row in rows]
    bundles = await _load_project_bundles(db, project_ids)
    items: list[SavedProjectRead] = []
    for row in rows:
        bundle = bundles.get(row.project_id)
        if bundle is None:
            continue
        items.append(
            SavedProjectRead(
                project_id=row.project_id,
                created_at=row.created_at,
                project=_build_project_read(bundle),
            )
        )
    return SavedProjectsResponse(items=items, total=len(items))


async def save_project(
    db: AsyncSession,
    user_id: UUID,
    project_id: UUID,
) -> SavedProjectRead:
    """Save a project for the current user (idempotent)."""
    await _require_project(db, project_id)
    stmt = (
        pg_insert(SavedProject)
        .values(user_id=user_id, project_id=project_id)
        .on_conflict_do_nothing(index_elements=[SavedProject.user_id, SavedProject.project_id])
    )
    await db.execute(stmt)
    await db.commit()

    saved = await db.scalar(
        select(SavedProject).where(
            SavedProject.user_id == user_id,
            SavedProject.project_id == project_id,
        )
    )
    bundles = await _load_project_bundles(db, [project_id])
    assert saved is not None and project_id in bundles
    return SavedProjectRead(
        project_id=saved.project_id,
        created_at=saved.created_at,
        project=_build_project_read(bundles[project_id]),
    )


async def unsave_project(
    db: AsyncSession,
    user_id: UUID,
    project_id: UUID,
) -> None:
    """Remove a saved project for the current user (idempotent)."""
    await db.execute(
        delete(SavedProject).where(
            SavedProject.user_id == user_id,
            SavedProject.project_id == project_id,
        )
    )
    await db.commit()
