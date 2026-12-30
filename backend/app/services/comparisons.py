"""Deterministic project comparisons and optional grounded AI summaries."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.models.personalization import ComparisonProject, ProjectComparison
from app.models.projects import Project
from app.schemas.projects import (
    ComparisonCellValue,
    ComparisonCreate,
    ComparisonDetailRead,
    ComparisonEvidenceItem,
    ComparisonListItem,
    ComparisonListResponse,
    ComparisonMatrixRow,
    ComparisonSummaryContent,
    ComparisonSummaryRead,
)
from app.schemas.search import SearchProjectRead
from app.services.ai import (
    AiError,
    AiProvider,
    build_comparison_prompts,
    get_ai_provider,
    validate_comparison_summary,
)
from app.services.rate_limit import consume_rate_limits, user_rate_rule
from app.services.search import _build_project_read, _load_project_bundles

_COMPARISON_RATE_SCOPE = "comparison"
_SUMMARY_RATE_SCOPE = "comparison_summary"

_DIFFICULTY_LABELS = {
    "beginner": "Beginner",
    "intermediate": "Intermediate",
    "advanced": "Advanced",
}
_DURATION_LABELS = {
    "up_to_1_month": "Up to 1 month",
    "1_to_3_months": "1-3 months",
    "3_plus_months": "3+ months",
}
_HARDWARE_LABELS = {
    "none": "No special hardware",
    "basic": "Basic laptop/desktop",
    "gpu": "GPU recommended",
    "specialized": "Specialized hardware",
}
_SOURCE_LABELS = {
    "github": "GitHub",
    "arxiv": "arXiv",
    "huggingface": "Hugging Face",
}


def _format_date(value: datetime | None) -> str:
    if value is None:
        return "Not reported"
    return value.date().isoformat()


def _format_int(value: int | None) -> str:
    if value is None:
        return "Not reported"
    return f"{value:,}"


def build_comparison_matrix(projects: list[SearchProjectRead]) -> list[ComparisonMatrixRow]:
    """Build a deterministic comparison matrix separating facts, tags, and estimates."""

    def _source_names(project: SearchProjectRead) -> ComparisonCellValue:
        if not project.sources:
            return ComparisonCellValue(project_id=project.id, display="No sources", missing=True)
        labels = [
            (
                f"{_SOURCE_LABELS.get(src.source.value, src.source.value)}"
                f" ({src.retrieved_at.date().isoformat()})"
            )
            for src in project.sources
        ]
        return ComparisonCellValue(
            project_id=project.id,
            display=", ".join(labels),
            items=labels,
            missing=False,
        )

    def _text_cell(project_id: UUID, value: str | None) -> ComparisonCellValue:
        if not value:
            return ComparisonCellValue(project_id=project_id, display="Not reported", missing=True)
        return ComparisonCellValue(project_id=project_id, display=value, missing=False)

    def _number_cell(project_id: UUID, value: int | None) -> ComparisonCellValue:
        if value is None:
            return ComparisonCellValue(project_id=project_id, display="Not reported", missing=True)
        return ComparisonCellValue(project_id=project_id, display=_format_int(value), missing=False)

    def _tag_cell(project_id: UUID, names: list[str], empty_label: str) -> ComparisonCellValue:
        if not names:
            return ComparisonCellValue(project_id=project_id, display=empty_label, missing=True)
        return ComparisonCellValue(
            project_id=project_id,
            display=", ".join(names),
            items=names,
            missing=False,
        )

    def _enum_estimate_cell(
        project_id: UUID,
        raw_value: str | None,
        labels: dict[str, str],
        confidence: float | None,
    ) -> ComparisonCellValue:
        if not raw_value:
            return ComparisonCellValue(
                project_id=project_id,
                display="Not estimated",
                missing=True,
                confidence=None,
            )
        return ComparisonCellValue(
            project_id=project_id,
            display=labels.get(raw_value, raw_value),
            missing=False,
            confidence=confidence,
        )

    return [
        ComparisonMatrixRow(
            key="sources",
            label="Verified sources",
            category="source_fact",
            values=[_source_names(p) for p in projects],
        ),
        ComparisonMatrixRow(
            key="primary_language",
            label="Primary language",
            category="source_fact",
            values=[_text_cell(p.id, p.primary_language) for p in projects],
        ),
        ComparisonMatrixRow(
            key="license",
            label="License",
            category="source_fact",
            values=[_text_cell(p.id, p.license) for p in projects],
        ),
        ComparisonMatrixRow(
            key="stars_count",
            label="Stars",
            category="source_fact",
            values=[_number_cell(p.id, p.stars_count) for p in projects],
        ),
        ComparisonMatrixRow(
            key="forks_count",
            label="Forks",
            category="source_fact",
            values=[_number_cell(p.id, p.forks_count) for p in projects],
        ),
        ComparisonMatrixRow(
            key="source_updated_at",
            label="Source updated",
            category="source_fact",
            values=[
                ComparisonCellValue(
                    project_id=p.id,
                    display=_format_date(p.source_updated_at or p.published_at),
                    missing=(p.source_updated_at is None and p.published_at is None),
                )
                for p in projects
            ],
        ),
        ComparisonMatrixRow(
            key="technologies",
            label="Derived technologies",
            category="derived_tag",
            values=[
                _tag_cell(p.id, [t.name for t in p.technologies], "None tagged") for p in projects
            ],
        ),
        ComparisonMatrixRow(
            key="domains",
            label="Derived domains",
            category="derived_tag",
            values=[_tag_cell(p.id, [t.name for t in p.domains], "None tagged") for p in projects],
        ),
        ComparisonMatrixRow(
            key="categories",
            label="Derived categories",
            category="derived_tag",
            values=[
                _tag_cell(p.id, [t.name for t in p.categories], "None tagged") for p in projects
            ],
        ),
        ComparisonMatrixRow(
            key="difficulty_level",
            label="Estimated difficulty",
            category="heuristic_estimate",
            values=[
                _enum_estimate_cell(
                    p.id,
                    p.enrichment.difficulty_level.value if p.enrichment.difficulty_level else None,
                    _DIFFICULTY_LABELS,
                    p.enrichment.difficulty_confidence,
                )
                for p in projects
            ],
        ),
        ComparisonMatrixRow(
            key="estimated_duration",
            label="Estimated duration",
            category="heuristic_estimate",
            values=[
                _enum_estimate_cell(
                    p.id,
                    p.enrichment.estimated_duration.value
                    if p.enrichment.estimated_duration
                    else None,
                    _DURATION_LABELS,
                    p.enrichment.duration_confidence,
                )
                for p in projects
            ],
        ),
        ComparisonMatrixRow(
            key="hardware_level",
            label="Estimated hardware",
            category="heuristic_estimate",
            values=[
                _enum_estimate_cell(
                    p.id,
                    p.enrichment.hardware_level.value if p.enrichment.hardware_level else None,
                    _HARDWARE_LABELS,
                    p.enrichment.hardware_confidence,
                )
                for p in projects
            ],
        ),
        ComparisonMatrixRow(
            key="enrichment_method",
            label="Estimation method",
            category="heuristic_estimate",
            values=[_text_cell(p.id, p.enrichment.enrichment_method) for p in projects],
        ),
    ]


def build_comparison_evidence(projects: list[SearchProjectRead]) -> list[ComparisonEvidenceItem]:
    """Build the authoritative evidence registry resolved from PostgreSQL rows."""
    evidence: list[ComparisonEvidenceItem] = []
    for project in projects:
        evidence.append(
            ComparisonEvidenceItem(
                id=str(project.id),
                kind="project",
                project_id=project.id,
                label=project.title,
            )
        )
        for source in project.sources:
            evidence.append(
                ComparisonEvidenceItem(
                    id=str(source.id),
                    kind="source",
                    project_id=project.id,
                    label=(
                        f"{_SOURCE_LABELS.get(source.source.value, source.source.value)}: "
                        f"{source.external_id}"
                    ),
                    source=source.source,
                    source_url=source.source_url,
                    retrieved_at=source.retrieved_at,
                )
            )
    return evidence


def _parse_stored_summary(parameters: dict[str, Any] | None) -> ComparisonSummaryRead:
    if not isinstance(parameters, dict):
        return ComparisonSummaryRead()
    raw = parameters.get("summary")
    if not isinstance(raw, dict):
        return ComparisonSummaryRead()
    status = raw.get("status")
    if status not in {"completed", "failed"}:
        return ComparisonSummaryRead()

    content: ComparisonSummaryContent | None = None
    if status == "completed" and isinstance(raw.get("content"), dict):
        try:
            content = ComparisonSummaryContent.model_validate(raw["content"])
        except ValidationError:
            return ComparisonSummaryRead(
                status="failed",
                error_code="AI_INVALID_OUTPUT",
                error_message="Stored AI summary failed schema validation and was hidden.",
            )

    generated_at: datetime | None = None
    if isinstance(raw.get("generated_at"), str):
        try:
            generated_at = datetime.fromisoformat(raw["generated_at"])
        except ValueError:
            generated_at = None

    return ComparisonSummaryRead(
        status=status,
        content=content,
        provider=raw.get("provider") if isinstance(raw.get("provider"), str) else None,
        model=raw.get("model") if isinstance(raw.get("model"), str) else None,
        prompt_version=(
            raw.get("prompt_version") if isinstance(raw.get("prompt_version"), str) else None
        ),
        schema_version=(
            raw.get("schema_version") if isinstance(raw.get("schema_version"), str) else None
        ),
        evidence_refs=[str(item) for item in raw.get("evidence_refs", []) if isinstance(item, str)],
        error_code=raw.get("error_code") if isinstance(raw.get("error_code"), str) else None,
        error_message=(
            raw.get("error_message") if isinstance(raw.get("error_message"), str) else None
        ),
        generated_at=generated_at,
    )


def _build_ai_context(
    projects: list[SearchProjectRead],
    evidence: list[ComparisonEvidenceItem],
) -> dict[str, Any]:
    return {
        "projects": [
            {
                "project_id": str(project.id),
                "title": project.title,
                "summary": (project.summary or "")[:600],
                "source_facts": {
                    "primary_language": project.primary_language,
                    "license": project.license,
                    "stars_count": project.stars_count,
                    "forks_count": project.forks_count,
                    "source_updated_at": (
                        project.source_updated_at.isoformat() if project.source_updated_at else None
                    ),
                    "published_at": (
                        project.published_at.isoformat() if project.published_at else None
                    ),
                    "sources": [
                        {
                            "evidence_id": str(source.id),
                            "source": source.source.value,
                            "external_id": source.external_id,
                            "retrieved_at": source.retrieved_at.isoformat(),
                        }
                        for source in project.sources
                    ],
                },
                "derived_tags": {
                    "technologies": [t.name for t in project.technologies],
                    "domains": [t.name for t in project.domains],
                    "categories": [t.name for t in project.categories],
                },
                "heuristic_estimates": {
                    "difficulty_level": (
                        project.enrichment.difficulty_level.value
                        if project.enrichment.difficulty_level
                        else None
                    ),
                    "estimated_duration": (
                        project.enrichment.estimated_duration.value
                        if project.enrichment.estimated_duration
                        else None
                    ),
                    "hardware_level": (
                        project.enrichment.hardware_level.value
                        if project.enrichment.hardware_level
                        else None
                    ),
                    "enrichment_method": project.enrichment.enrichment_method,
                },
            }
            for project in projects
        ],
        "allowed_evidence_ids": [item.id for item in evidence],
    }


async def _hydrate_comparison(
    db: AsyncSession,
    comparison: ProjectComparison,
) -> ComparisonDetailRead:
    links = (
        await db.scalars(
            select(ComparisonProject)
            .where(ComparisonProject.comparison_id == comparison.id)
            .order_by(ComparisonProject.position.asc())
        )
    ).all()
    project_ids = [link.project_id for link in links]
    bundles = await _load_project_bundles(db, project_ids)
    projects = [_build_project_read(bundles[pid]) for pid in project_ids if pid in bundles]
    matrix = build_comparison_matrix(projects)
    evidence = build_comparison_evidence(projects)
    return ComparisonDetailRead(
        id=comparison.id,
        title=comparison.title,
        projects=projects,
        matrix=matrix,
        evidence=evidence,
        summary=_parse_stored_summary(comparison.parameters),
        created_at=comparison.created_at,
        updated_at=comparison.updated_at,
    )


async def _require_owned_comparison(
    db: AsyncSession,
    user_id: UUID,
    comparison_id: UUID,
) -> ProjectComparison:
    comparison = await db.scalar(
        select(ProjectComparison).where(
            ProjectComparison.id == comparison_id,
            ProjectComparison.user_id == user_id,
        )
    )
    if comparison is None:
        raise AppError(code="NOT_FOUND", message="Comparison not found.", status_code=404)
    return comparison


async def create_comparison(
    db: AsyncSession,
    settings: Settings,
    user_id: UUID,
    payload: ComparisonCreate,
) -> ComparisonDetailRead:
    """Create a deterministic comparison for 2-4 existing unique projects."""
    if settings.rate_limit_enabled:
        await consume_rate_limits(
            db,
            [
                user_rate_rule(
                    scope=_COMPARISON_RATE_SCOPE,
                    user_id=user_id,
                    limit=settings.comparison_rate_limit_requests,
                    window_seconds=settings.comparison_rate_limit_window_seconds,
                )
            ],
        )

    existing_ids = set(
        (await db.scalars(select(Project.id).where(Project.id.in_(payload.project_ids)))).all()
    )
    if any(pid not in existing_ids for pid in payload.project_ids):
        raise AppError(
            code="VALIDATION_ERROR",
            message="Request validation failed.",
            status_code=422,
            details=[
                {
                    "location": ["body", "project_ids"],
                    "message": "One or more selected projects do not exist.",
                    "type": "value_error",
                }
            ],
        )

    comparison = ProjectComparison(user_id=user_id, title=payload.title, parameters={})
    db.add(comparison)
    await db.flush()
    await db.refresh(comparison)
    for position, project_id in enumerate(payload.project_ids):
        db.add(
            ComparisonProject(
                comparison_id=comparison.id,
                project_id=project_id,
                position=position,
            )
        )
    await db.commit()
    return await _hydrate_comparison(db, comparison)


async def list_comparisons(
    db: AsyncSession,
    user_id: UUID,
) -> ComparisonListResponse:
    """List comparisons owned by the current user, newest first."""
    comparisons = (
        await db.scalars(
            select(ProjectComparison)
            .where(ProjectComparison.user_id == user_id)
            .order_by(ProjectComparison.created_at.desc(), ProjectComparison.id.asc())
        )
    ).all()
    if not comparisons:
        return ComparisonListResponse(items=[], total=0)

    comparison_ids = [item.id for item in comparisons]
    links = (
        await db.scalars(
            select(ComparisonProject)
            .where(ComparisonProject.comparison_id.in_(comparison_ids))
            .order_by(ComparisonProject.comparison_id, ComparisonProject.position.asc())
        )
    ).all()
    all_project_ids = list({link.project_id for link in links})
    titles_by_id: dict[UUID, str] = {}
    if all_project_ids:
        rows = (
            await db.execute(
                select(Project.id, Project.title).where(Project.id.in_(all_project_ids))
            )
        ).all()
        titles_by_id = {project_id: title for project_id, title in rows}

    links_by_comp: dict[UUID, list[UUID]] = {}
    for link in links:
        links_by_comp.setdefault(link.comparison_id, []).append(link.project_id)

    items: list[ComparisonListItem] = []
    for comparison in comparisons:
        project_ids = links_by_comp.get(comparison.id, [])
        summary = _parse_stored_summary(comparison.parameters)
        items.append(
            ComparisonListItem(
                id=comparison.id,
                title=comparison.title,
                project_ids=project_ids,
                project_titles=[titles_by_id.get(pid, "Unknown project") for pid in project_ids],
                summary_status=summary.status,
                created_at=comparison.created_at,
                updated_at=comparison.updated_at,
            )
        )
    return ComparisonListResponse(items=items, total=len(items))


async def get_comparison(
    db: AsyncSession,
    user_id: UUID,
    comparison_id: UUID,
) -> ComparisonDetailRead:
    comparison = await _require_owned_comparison(db, user_id, comparison_id)
    return await _hydrate_comparison(db, comparison)


async def delete_comparison(
    db: AsyncSession,
    user_id: UUID,
    comparison_id: UUID,
) -> None:
    comparison = await _require_owned_comparison(db, user_id, comparison_id)
    await db.execute(delete(ProjectComparison).where(ProjectComparison.id == comparison.id))
    await db.commit()


async def generate_comparison_summary(
    db: AsyncSession,
    settings: Settings,
    user_id: UUID,
    comparison_id: UUID,
    *,
    provider: AiProvider | None = None,
) -> ComparisonDetailRead:
    """Request an optional AI comparison narrative grounded strictly in stored evidence."""
    comparison = await _require_owned_comparison(db, user_id, comparison_id)
    ai_provider = provider if provider is not None else get_ai_provider(settings)

    if ai_provider.name == "disabled":
        raise AppError(
            code="AI_DISABLED",
            message=(
                "AI narrative generation is disabled on this server. "
                "The deterministic comparison matrix remains available."
            ),
            status_code=503,
        )

    if settings.rate_limit_enabled:
        await consume_rate_limits(
            db,
            [
                user_rate_rule(
                    scope=_SUMMARY_RATE_SCOPE,
                    user_id=user_id,
                    limit=settings.summary_rate_limit_requests,
                    window_seconds=settings.summary_rate_limit_window_seconds,
                )
            ],
        )

    detail = await _hydrate_comparison(db, comparison)
    allowed_project_ids = frozenset(project.id for project in detail.projects)
    allowed_evidence_ids = frozenset(UUID(item.id) for item in detail.evidence)
    system_prompt, user_prompt = build_comparison_prompts(
        comparison_context=_build_ai_context(detail.projects, detail.evidence),
        max_context_chars=settings.ai_max_context_chars,
    )

    now = datetime.now(UTC)
    params = dict(comparison.parameters or {})
    try:
        output = await ai_provider.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        validated = validate_comparison_summary(
            output,
            allowed_project_ids=allowed_project_ids,
            allowed_evidence_ids=allowed_evidence_ids,
        )
    except AiError as exc:
        params["summary"] = {
            "status": "failed",
            "provider": exc.provider,
            "model": exc.model,
            "error_code": exc.code,
            "error_message": exc.message,
            "generated_at": now.isoformat(),
        }
        comparison.parameters = params
        await db.commit()
        raise AppError(
            code=exc.code,
            message=exc.message,
            status_code=exc.status_code,
        ) from exc

    params["summary"] = {
        "status": "completed",
        "content": validated.content.model_dump(mode="json"),
        "provider": validated.provider,
        "model": validated.model,
        "prompt_version": validated.prompt_version,
        "schema_version": validated.schema_version,
        "evidence_refs": validated.evidence_refs,
        "generated_at": now.isoformat(),
    }
    comparison.parameters = params
    await db.commit()
    await db.refresh(comparison)
    return await _hydrate_comparison(db, comparison)
