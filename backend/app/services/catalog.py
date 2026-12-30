"""Shared project bundle loading, serialization, and profile preference helpers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.identity import StudentProfile, UserDomain, UserSkill
from app.models.projects import (
    Project,
    ProjectCategory,
    ProjectDomain,
    ProjectSource,
    ProjectTechnology,
)
from app.models.taxonomy import (
    BranchDomain,
    Category,
    Domain,
    Skill,
    SpecializationDomain,
)
from app.schemas.search import (
    ProjectEnrichmentRead,
    SearchProjectRead,
    SourceRead,
    TagRead,
)
from app.services.ranking import (
    ProfilePreferences,
    ProjectRankingEvidence,
    SourceRecordFacts,
    compute_source_quality,
)


@dataclass(slots=True)
class ProjectBundle:
    project: Project
    sources: list[ProjectSource]
    technologies: list[TagRead]
    domains: list[TagRead]
    categories: list[TagRead]


async def load_project_bundles(
    db: AsyncSession,
    project_ids: Sequence[UUID],
) -> dict[UUID, ProjectBundle]:
    """Load projects with their stored sources and derived tags keyed by ID."""
    unique_ids = list(dict.fromkeys(project_ids))
    if not unique_ids:
        return {}
    projects = (await db.scalars(select(Project).where(Project.id.in_(unique_ids)))).all()
    sources = (
        await db.scalars(
            select(ProjectSource)
            .where(ProjectSource.project_id.in_(unique_ids))
            .order_by(
                ProjectSource.project_id,
                ProjectSource.source,
                ProjectSource.external_id,
            )
        )
    ).all()

    sources_by_project: dict[UUID, list[ProjectSource]] = {}
    for source in sources:
        sources_by_project.setdefault(source.project_id, []).append(source)

    technology_rows = (
        await db.execute(
            select(
                ProjectTechnology.project_id,
                Skill.id,
                Skill.slug,
                Skill.name,
                ProjectTechnology.derivation_method,
                ProjectTechnology.confidence,
            )
            .join(Skill, Skill.id == ProjectTechnology.skill_id)
            .where(ProjectTechnology.project_id.in_(unique_ids))
            .order_by(ProjectTechnology.project_id, Skill.sort_order, Skill.name)
        )
    ).all()
    domain_rows = (
        await db.execute(
            select(
                ProjectDomain.project_id,
                Domain.id,
                Domain.slug,
                Domain.name,
                ProjectDomain.derivation_method,
                ProjectDomain.confidence,
            )
            .join(Domain, Domain.id == ProjectDomain.domain_id)
            .where(ProjectDomain.project_id.in_(unique_ids))
            .order_by(ProjectDomain.project_id, Domain.sort_order, Domain.name)
        )
    ).all()
    category_rows = (
        await db.execute(
            select(
                ProjectCategory.project_id,
                Category.id,
                Category.slug,
                Category.name,
                ProjectCategory.derivation_method,
                ProjectCategory.confidence,
            )
            .join(Category, Category.id == ProjectCategory.category_id)
            .where(ProjectCategory.project_id.in_(unique_ids))
            .order_by(ProjectCategory.project_id, Category.sort_order, Category.name)
        )
    ).all()

    def _group_tags(rows: Sequence[Any]) -> dict[UUID, list[TagRead]]:
        grouped: dict[UUID, list[TagRead]] = {}
        for project_id, tag_id, slug, name, derivation_method, confidence in rows:
            grouped.setdefault(project_id, []).append(
                TagRead(
                    id=tag_id,
                    slug=slug,
                    name=name,
                    derivation_method=derivation_method,
                    confidence=confidence,
                )
            )
        return grouped

    technologies = _group_tags(technology_rows)
    domains = _group_tags(domain_rows)
    categories = _group_tags(category_rows)

    return {
        project.id: ProjectBundle(
            project=project,
            sources=sources_by_project.get(project.id, []),
            technologies=technologies.get(project.id, []),
            domains=domains.get(project.id, []),
            categories=categories.get(project.id, []),
        )
        for project in projects
    }


async def load_profile_preferences(db: AsyncSession, user_id: UUID) -> ProfilePreferences:
    profile = await db.scalar(select(StudentProfile).where(StudentProfile.user_id == user_id))
    skill_ids = frozenset(
        (await db.scalars(select(UserSkill.skill_id).where(UserSkill.user_id == user_id))).all()
    )
    interest_domain_ids = frozenset(
        (await db.scalars(select(UserDomain.domain_id).where(UserDomain.user_id == user_id))).all()
    )
    branch_domain_ids: set[UUID] = set()
    if profile is not None and profile.academic_branch_id is not None:
        branch_domain_ids.update(
            (
                await db.scalars(
                    select(BranchDomain.domain_id).where(
                        BranchDomain.branch_id == profile.academic_branch_id
                    )
                )
            ).all()
        )
    if profile is not None and profile.specialization_id is not None:
        branch_domain_ids.update(
            (
                await db.scalars(
                    select(SpecializationDomain.domain_id).where(
                        SpecializationDomain.specialization_id == profile.specialization_id
                    )
                )
            ).all()
        )
    has_branch = profile is not None and (
        profile.academic_branch_id is not None or profile.specialization_id is not None
    )
    return ProfilePreferences(
        branch_domain_ids=frozenset(branch_domain_ids),
        has_branch=has_branch,
        interest_domain_ids=interest_domain_ids,
        skill_ids=skill_ids,
        preferred_difficulty=profile.preferred_difficulty if profile is not None else None,
        available_duration=profile.available_duration if profile is not None else None,
        available_hardware=profile.available_hardware if profile is not None else None,
        preferred_category_id=profile.preferred_category_id if profile is not None else None,
    )


def project_document_text(bundle: ProjectBundle) -> str:
    project = bundle.project
    return " ".join(
        part for part in (project.title, project.summary or "", project.description or "") if part
    )


def build_ranking_evidence(
    bundle: ProjectBundle,
    *,
    now: datetime,
    freshness_horizon_days: int,
) -> ProjectRankingEvidence:
    project = bundle.project
    source_facts = compute_source_quality(
        [
            SourceRecordFacts(
                source=source.source.value,
                has_url=bool(source.source_url),
                has_attribution=bool(source.attribution),
                retrieved_at=source.retrieved_at,
                source_updated_at=source.source_updated_at,
                source_created_at=source.source_created_at,
            )
            for source in bundle.sources
        ],
        project_source_updated_at=project.source_updated_at,
        project_published_at=project.published_at,
        now=now,
        freshness_horizon_days=freshness_horizon_days,
    )
    return ProjectRankingEvidence(
        project_id=project.id,
        domain_ids=frozenset(tag.id for tag in bundle.domains),
        technology_ids=frozenset(tag.id for tag in bundle.technologies),
        category_ids=frozenset(tag.id for tag in bundle.categories),
        difficulty_level=project.difficulty_level,
        estimated_duration=project.estimated_duration,
        hardware_level=project.hardware_level,
        source_facts=source_facts,
    )


def build_project_read(bundle: ProjectBundle) -> SearchProjectRead:
    project = bundle.project
    return SearchProjectRead(
        id=project.id,
        title=project.title,
        summary=project.summary,
        description=project.description,
        primary_language=project.primary_language,
        license=project.license,
        stars_count=project.stars_count,
        forks_count=project.forks_count,
        source_created_at=project.source_created_at,
        source_updated_at=project.source_updated_at,
        published_at=project.published_at,
        sources=[
            SourceRead(
                id=source.id,
                source=source.source,
                external_id=source.external_id,
                source_url=source.source_url,
                source_updated_at=source.source_updated_at,
                retrieved_at=source.retrieved_at,
                attribution=source.attribution,
            )
            for source in bundle.sources
        ],
        technologies=bundle.technologies,
        domains=bundle.domains,
        categories=bundle.categories,
        enrichment=ProjectEnrichmentRead(
            difficulty_level=project.difficulty_level,
            difficulty_confidence=project.difficulty_confidence,
            estimated_duration=project.estimated_duration,
            duration_confidence=project.duration_confidence,
            hardware_level=project.hardware_level,
            hardware_confidence=project.hardware_confidence,
            enrichment_method=project.enrichment_method,
            enriched_at=project.enriched_at,
        ),
    )
