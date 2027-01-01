"""Search orchestration: validation, retrieval, ranking, persistence, and reads."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.github import classify_github_repo
from app.core.config import Settings
from app.core.errors import AppError
from app.models.enums import SourceName
from app.models.identity import StudentProfile, UserDomain, UserSkill
from app.models.personalization import SearchQuery, SearchResult
from app.models.projects import (
    Project,
    ProjectCategory,
    ProjectDomain,
    ProjectSource,
    ProjectTechnology,
)
from app.models.taxonomy import (
    AcademicBranch,
    BranchDomain,
    Category,
    Domain,
    Skill,
    SpecializationDomain,
)
from app.schemas.search import (
    ComponentScoreRead,
    DiscoveryJobRead,
    DiscoveryRequest,
    DiscoveryResponse,
    KeywordEvidenceRead,
    ProjectEnrichmentRead,
    ProjectIdeasRequest,
    ProjectIdeasResponse,
    RetrievalInfoRead,
    ScoreBreakdownRead,
    SearchFilters,
    SearchProjectRead,
    SearchRequest,
    SearchResponse,
    SearchResultRead,
    SourceFactsRead,
    SourceRead,
    TagRead,
)
from app.services.ai import (
    IDEAS_PROMPT_VERSION,
    AiError,
    AiProvider,
    build_search_ideas_prompts,
    generate_and_validate_search_ideas,
    get_ai_provider,
)
from app.services.embeddings import get_embedding_provider
from app.services.jobs import enqueue_job
from app.services.profile import get_profile_overview
from app.services.ranking import (
    KeywordMatch,
    ProfilePreferences,
    ProjectRankingEvidence,
    RankedProject,
    RetrievalInputs,
    SourceRecordFacts,
    compute_source_quality,
    keyword_coverage,
    rank_project,
)
from app.services.rate_limit import consume_rate_limits, user_rate_rule
from app.services.retrieval import RetrievalFilters, retrieve_candidates

_SEARCH_RATE_SCOPE = "search"
_DEGRADED_REASON = "EMBEDDING_UNAVAILABLE"


@dataclass(slots=True)
class _ProjectBundle:
    project: Project
    sources: list[ProjectSource]
    technologies: list[TagRead]
    domains: list[TagRead]
    categories: list[TagRead]


def _filter_error(field: str, message: str) -> dict[str, Any]:
    return {
        "location": ["body", "filters", field],
        "message": message,
        "type": "value_error",
    }


async def _validate_filters(db: AsyncSession, filters: SearchFilters) -> None:
    details: list[dict[str, Any]] = []
    if filters.branch_id is not None and await db.get(AcademicBranch, filters.branch_id) is None:
        details.append(_filter_error("branch_id", "Unknown academic branch."))
    if filters.category_id is not None and await db.get(Category, filters.category_id) is None:
        details.append(_filter_error("category_id", "Unknown project category."))
    if filters.domain_ids:
        existing_domains = set(
            (await db.scalars(select(Domain.id).where(Domain.id.in_(filters.domain_ids)))).all()
        )
        if any(domain_id not in existing_domains for domain_id in filters.domain_ids):
            details.append(
                _filter_error("domain_ids", "One or more selected domains do not exist.")
            )
    if filters.technology_ids:
        existing_skills = set(
            (await db.scalars(select(Skill.id).where(Skill.id.in_(filters.technology_ids)))).all()
        )
        if any(skill_id not in existing_skills for skill_id in filters.technology_ids):
            details.append(
                _filter_error("technology_ids", "One or more selected technologies do not exist.")
            )
    if details:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Request validation failed.",
            status_code=422,
            details=details,
        )


async def _load_project_bundles(
    db: AsyncSession,
    project_ids: list[UUID],
) -> dict[UUID, _ProjectBundle]:
    if not project_ids:
        return {}
    projects = (await db.scalars(select(Project).where(Project.id.in_(project_ids)))).all()
    sources = (
        await db.scalars(
            select(ProjectSource)
            .where(ProjectSource.project_id.in_(project_ids))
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
            .where(ProjectTechnology.project_id.in_(project_ids))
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
            .where(ProjectDomain.project_id.in_(project_ids))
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
            .where(ProjectCategory.project_id.in_(project_ids))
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
        project.id: _ProjectBundle(
            project=project,
            sources=sources_by_project.get(project.id, []),
            technologies=technologies.get(project.id, []),
            domains=domains.get(project.id, []),
            categories=categories.get(project.id, []),
        )
        for project in projects
    }


async def _load_profile_preferences(db: AsyncSession, user_id: UUID) -> ProfilePreferences:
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


def _project_document_text(bundle: _ProjectBundle) -> str:
    project = bundle.project
    return " ".join(
        part for part in (project.title, project.summary or "", project.description or "") if part
    )


def _build_ranking_evidence(
    bundle: _ProjectBundle,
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


def _build_project_read(bundle: _ProjectBundle) -> SearchProjectRead:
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


def _validated_breakdown(raw: dict[str, Any]) -> ScoreBreakdownRead:
    components = raw.get("components", {})
    return ScoreBreakdownRead(
        components={
            key: ComponentScoreRead.model_validate(value) for key, value in components.items()
        },
        active_weight_total=float(raw.get("active_weight_total", 0.0)),
        missing_evidence=list(raw.get("missing_evidence", [])),
        no_preference=list(raw.get("no_preference", [])),
        keyword=KeywordEvidenceRead.model_validate(raw.get("keyword", {})),
        source_facts=SourceFactsRead.model_validate(raw.get("source_facts", {})),
    )


_DURATION_PHRASES = {
    "up_to_1_month": "up to 1 month",
    "1_to_3_months": "1-3 months",
    "3_plus_months": "3+ months",
}
_HARDWARE_PHRASES = {
    "none": "no special hardware",
    "basic": "a regular computer",
    "gpu": "a GPU",
    "specialized": "specialized hardware",
}
_SOURCE_PHRASES = {
    SourceName.GITHUB: "GitHub",
    SourceName.ARXIV: "arXiv",
    SourceName.HUGGINGFACE: "Hugging Face",
}


def _component_positive(breakdown: ScoreBreakdownRead, key: str) -> bool:
    component = breakdown.components.get(key)
    return bool(
        component is not None
        and component.status == "scored"
        and component.score is not None
        and component.score > 0
    )


def _join_names(names: Sequence[str], *, limit: int = 2) -> str:
    selected = list(dict.fromkeys(names))[:limit]
    if len(selected) <= 1:
        return "".join(selected)
    return f"{', '.join(selected[:-1])} and {selected[-1]}"


def _build_match_reasons(
    breakdown: ScoreBreakdownRead,
    bundle: _ProjectBundle,
    preferences: ProfilePreferences,
) -> list[str]:
    """Explain in plain language why a project fits this student and search."""
    project = bundle.project
    reasons: list[str] = []

    matched_skills = [tag.name for tag in bundle.technologies if tag.id in preferences.skill_ids]
    if matched_skills and _component_positive(breakdown, "technology"):
        reasons.append(f"Uses {_join_names(matched_skills)}, which you already know")

    matched_domains = [
        tag.name for tag in bundle.domains if tag.id in preferences.interest_domain_ids
    ]
    if matched_domains and _component_positive(breakdown, "domain"):
        reasons.append(f"Related to your interest in {_join_names(matched_domains)}")

    if _component_positive(breakdown, "branch"):
        branch_domains = [
            tag.name for tag in bundle.domains if tag.id in preferences.branch_domain_ids
        ]
        if branch_domains:
            reasons.append(f"Fits your branch through {_join_names(branch_domains)}")
        else:
            reasons.append("Fits your branch and study area")

    terms = breakdown.keyword.matched_terms
    if terms and _component_positive(breakdown, "keyword"):
        reasons.append(f"Mentions {_join_names(list(terms), limit=3)} from your search")

    if _component_positive(breakdown, "difficulty") and preferences.preferred_difficulty:
        reasons.append(
            f"Matches your preferred difficulty ({preferences.preferred_difficulty.value})"
        )
    if _component_positive(breakdown, "duration") and project.estimated_duration:
        phrase = _DURATION_PHRASES.get(
            project.estimated_duration.value, project.estimated_duration.value
        )
        reasons.append(f"Fits the time you have ({phrase})")
    if _component_positive(breakdown, "hardware") and project.hardware_level:
        if project.hardware_level.value == "none":
            reasons.append("Can be built without special hardware")
        else:
            phrase = _HARDWARE_PHRASES.get(
                project.hardware_level.value, project.hardware_level.value
            )
            reasons.append(f"Works with {phrase}")
    if _component_positive(breakdown, "project_type") and bundle.categories:
        reasons.append(f"Matches the project type you prefer ({bundle.categories[0].name})")

    if _component_positive(breakdown, "semantic") and not reasons:
        reasons.append("Closely related to your search topic")
    if not reasons and bundle.sources:
        source_names = [_SOURCE_PHRASES.get(src.source, src.source.value) for src in bundle.sources]
        reasons.append(f"Available on {_join_names(source_names)}")
    if not reasons:
        reasons.append("Matches your search")
    return reasons[:4]


_NO_PROJECTS_FALLBACK_NOTICE = (
    "No buildable projects were found for this search yet — here are some related "
    "research papers, models, and learning resources you can build a project from."
)


def classify_bundle_result(
    bundle: _ProjectBundle,
) -> tuple[Literal["project", "related", "excluded"], str | None]:
    """Truthfully classify a stored bundle into buildable project, related item, or excluded."""
    source_names = {src.source for src in bundle.sources}
    if SourceName.GITHUB in source_names:
        gh_src = next(src for src in bundle.sources if src.source is SourceName.GITHUB)
        attr = gh_src.attribution or {}
        owner_login = attr.get("owner_login")
        topics = attr.get("topics")
        archived = attr.get("archived")
        kind = classify_github_repo(
            title=bundle.project.title,
            summary=bundle.project.summary,
            description=bundle.project.description,
            owner_login=owner_login if isinstance(owner_login, str) else None,
            topics=topics if isinstance(topics, list) else (),
            archived=archived if isinstance(archived, bool) else None,
            stars_count=bundle.project.stars_count,
        )
        if kind == "project":
            return ("project", None)
        if kind == "collection":
            return ("related", "Project collection")
        if kind == "learning_resource":
            return ("related", "Learning resource")
        if SourceName.ARXIV in source_names:
            return ("related", "Research paper")
        return ("excluded", None)
    if SourceName.ARXIV in source_names:
        return ("related", "Research paper")
    if SourceName.HUGGINGFACE in source_names:
        hf_src = next(src for src in bundle.sources if src.source is SourceName.HUGGINGFACE)
        resource_type = (hf_src.attribution or {}).get("resource_type")
        external_id = str(getattr(hf_src, "external_id", "") or "")
        if resource_type == "space" or external_id.startswith("space:"):
            return ("related", "Interactive Space")
        return ("related", "Model or dataset")
    return ("project", None)


def _entry_primary_source(bundle: _ProjectBundle) -> str:
    """Bucket key for source diversity (prefers multi-source/rare sources over GitHub)."""
    source_names = {src.source for src in bundle.sources}
    if SourceName.ARXIV in source_names:
        return SourceName.ARXIV.value
    if SourceName.HUGGINGFACE in source_names:
        return SourceName.HUGGINGFACE.value
    if SourceName.GITHUB in source_names:
        return SourceName.GITHUB.value
    return "other"


def balance_results_by_source(
    ranked_entries: list[tuple[float, float, str, RankedProject, _ProjectBundle]],
    *,
    limit: int,
    min_score_ratio: float = 0.55,
) -> list[tuple[float, float, str, RankedProject, _ProjectBundle]]:
    """Pick a balanced mix of sources via round-robin, then keep strictly score-sorted order.

    Only candidates whose final_score is at least ``min_score_ratio * top_score``
    are eligible for diversity seats, so irrelevant matches are never forced in.
    """
    if limit <= 0 or len(ranked_entries) <= limit:
        return ranked_entries[: max(0, limit)]

    top_score = -ranked_entries[0][0]
    min_score = top_score * min_score_ratio if top_score > 0 else 0.0

    buckets: dict[str, list[tuple[float, float, str, RankedProject, _ProjectBundle]]] = {}
    overflow: list[tuple[float, float, str, RankedProject, _ProjectBundle]] = []
    for entry in ranked_entries:
        score = -entry[0]
        if score >= min_score:
            buckets.setdefault(_entry_primary_source(entry[4]), []).append(entry)
        else:
            overflow.append(entry)

    if len(buckets) <= 1:
        return ranked_entries[:limit]

    # Visit sources in order of their strongest matching item.
    bucket_order = sorted(
        buckets.keys(),
        key=lambda key: (buckets[key][0][0], buckets[key][0][1], buckets[key][0][2]),
    )
    cursors = {key: 0 for key in bucket_order}
    selected: list[tuple[float, float, str, RankedProject, _ProjectBundle]] = []

    while len(selected) < limit:
        progressed = False
        for key in bucket_order:
            idx = cursors[key]
            items = buckets[key]
            if idx < len(items):
                selected.append(items[idx])
                cursors[key] = idx + 1
                progressed = True
                if len(selected) >= limit:
                    break
        if not progressed:
            break

    # If eligible buckets didn't fill the limit, fill remaining slots by score.
    if len(selected) < limit:
        for entry in overflow:
            selected.append(entry)
            if len(selected) >= limit:
                break

    selected.sort(key=lambda entry: (entry[0], entry[1], entry[2]))
    return selected


def _retrieval_info(embedding_model: str | None) -> RetrievalInfoRead:
    if embedding_model is not None:
        return RetrievalInfoRead(mode="hybrid", degraded_reason=None)
    return RetrievalInfoRead(mode="keyword_only", degraded_reason=_DEGRADED_REASON)


def _persisted_filters(filters: SearchFilters) -> dict[str, Any]:
    return filters.model_dump(mode="json")


_DISCOVERY_JOB_SPECS: tuple[tuple[SourceName, str, dict[str, Any]], ...] = (
    (SourceName.GITHUB, "github_search", {}),
    (SourceName.ARXIV, "arxiv_search", {}),
    (SourceName.HUGGINGFACE, "huggingface_search", {"resource": "space"}),
    (SourceName.HUGGINGFACE, "huggingface_search", {"resource": "model"}),
    (SourceName.HUGGINGFACE, "huggingface_search", {"resource": "dataset"}),
)


async def enqueue_discovery(
    db: AsyncSession,
    settings: Settings,
    user_id: UUID,
    request: DiscoveryRequest,
) -> DiscoveryResponse:
    """Queue live connector searches for a query and return the owner-scoped jobs."""
    if settings.rate_limit_enabled:
        await consume_rate_limits(
            db,
            [
                user_rate_rule(
                    scope=_SEARCH_RATE_SCOPE,
                    user_id=user_id,
                    limit=settings.search_rate_limit_requests,
                    window_seconds=settings.search_rate_limit_window_seconds,
                )
            ],
        )
    now = datetime.now(UTC)
    digest = hashlib.sha256(request.query.casefold().encode("utf-8")).hexdigest()[:16]
    bucket = now.strftime("%Y%m%d%H")
    fetch_limit = min(max(request.limit, 25), 50)
    jobs: list[DiscoveryJobRead] = []
    for source, job_type, extra in _DISCOVERY_JOB_SPECS:
        payload: dict[str, Any] = {"query": request.query, "limit": fetch_limit, **extra}
        resource_tag = str(extra.get("resource", "default"))
        key = f"discover:{source.value}:{resource_tag}:{digest}:{fetch_limit}:{bucket}"
        job, _ = await enqueue_job(
            db,
            job_type,
            payload,
            idempotency_key=key,
            priority=10,
            user_id=user_id,
            now=now,
        )
        jobs.append(
            DiscoveryJobRead(
                id=job.id,
                source=source,
                job_type=job.job_type,
                status=job.status.value,
            )
        )
    return DiscoveryResponse(query=request.query, jobs=jobs)


async def execute_search(
    db: AsyncSession,
    settings: Settings,
    user_id: UUID,
    request: SearchRequest,
) -> SearchResponse:
    """Run hybrid retrieval, rank candidates, persist the search, and return it."""
    if settings.rate_limit_enabled:
        await consume_rate_limits(
            db,
            [
                user_rate_rule(
                    scope=_SEARCH_RATE_SCOPE,
                    user_id=user_id,
                    limit=settings.search_rate_limit_requests,
                    window_seconds=settings.search_rate_limit_window_seconds,
                )
            ],
        )
    await _validate_filters(db, request.filters)

    provider = get_embedding_provider(settings)
    outcome = await retrieve_candidates(
        db,
        settings,
        provider,
        query_text=request.query,
        filters=RetrievalFilters(
            difficulty=request.filters.difficulty,
            duration=request.filters.duration,
            hardware=request.filters.hardware,
            branch_id=request.filters.branch_id,
            domain_ids=tuple(request.filters.domain_ids),
            technology_ids=tuple(request.filters.technology_ids),
            category_id=request.filters.category_id,
        ),
    )

    candidate_ids = [candidate.project_id for candidate in outcome.candidates]
    bundles = await _load_project_bundles(db, candidate_ids)
    preferences = await _load_profile_preferences(db, user_id)
    now = datetime.now(UTC)

    project_entries: list[tuple[float, float, str, RankedProject, _ProjectBundle]] = []
    related_entries: list[tuple[float, float, str, RankedProject, _ProjectBundle]] = []
    classifications: dict[UUID, tuple[Literal["project", "related"], str | None]] = {}
    for candidate in outcome.candidates:
        bundle = bundles.get(candidate.project_id)
        if bundle is None:
            continue
        kind, related_label = classify_bundle_result(bundle)
        if kind == "excluded":
            continue
        evidence = _build_ranking_evidence(
            bundle,
            now=now,
            freshness_horizon_days=settings.ranking_freshness_horizon_days,
        )
        keyword_match: KeywordMatch = keyword_coverage(
            request.query,
            _project_document_text(bundle),
        )
        ranked = rank_project(
            evidence=evidence,
            preferences=preferences,
            retrieval=RetrievalInputs(
                semantic_similarity=candidate.cosine_similarity,
                keyword_match=keyword_match,
            ),
            weights=settings.ranking_weights,
        )
        entry = (
            -ranked.final_score,
            -candidate.rrf_score,
            candidate.project_id.hex,
            ranked,
            bundle,
        )
        classifications[bundle.project.id] = (kind, related_label)
        if kind == "project":
            project_entries.append(entry)
        else:
            related_entries.append(entry)

    project_entries.sort(key=lambda entry: (entry[0], entry[1], entry[2]))
    related_entries.sort(key=lambda entry: (entry[0], entry[1], entry[2]))

    if project_entries:
        real_selected = project_entries[: request.limit]
        remaining = request.limit - len(real_selected)
        related_fill = (
            balance_results_by_source(related_entries, limit=remaining)
            if remaining > 0
            else []
        )
        selected = [*real_selected, *related_fill]
        has_exact_projects = True
        fallback_notice: str | None = None
    else:
        selected = balance_results_by_source(related_entries, limit=request.limit)
        has_exact_projects = False
        fallback_notice = _NO_PROJECTS_FALLBACK_NOTICE if selected else None

    search_query = SearchQuery(
        user_id=user_id,
        query_text=request.query,
        filters=_persisted_filters(request.filters),
        embedding_model=outcome.embedding_model,
    )
    db.add(search_query)
    await db.flush()
    await db.refresh(search_query)

    persisted: list[tuple[SearchResult, RankedProject, _ProjectBundle, ScoreBreakdownRead]] = []
    for rank_position, (_, _, _, ranked, bundle) in enumerate(selected, start=1):
        row = SearchResult(
            search_query_id=search_query.id,
            project_id=ranked.project_id,
            rank_position=rank_position,
            final_score=ranked.final_score,
            score_contributions=ranked.contributions,
            explanation=ranked.explanation,
        )
        db.add(row)
        persisted.append(
            (row, ranked, bundle, _validated_breakdown(ranked.contributions))
        )
    await db.flush()
    result_rows = [
        SearchResultRead(
            id=row.id,
            rank_position=row.rank_position,
            final_score=ranked.final_score,
            score_contributions=breakdown,
            explanation=ranked.explanation,
            match_reasons=_build_match_reasons(breakdown, bundle, preferences),
            result_kind=classifications[bundle.project.id][0],
            related_label=classifications[bundle.project.id][1],
            project=_build_project_read(bundle),
        )
        for row, ranked, bundle, breakdown in persisted
    ]
    await db.commit()

    return SearchResponse(
        query_id=search_query.id,
        query=search_query.query_text,
        filters=request.filters,
        embedding_model=outcome.embedding_model,
        retrieval=_retrieval_info(outcome.embedding_model),
        has_exact_projects=has_exact_projects,
        fallback_notice=fallback_notice,
        results=result_rows,
        created_at=search_query.created_at,
    )


_IDEAS_CACHE_TTL_SECONDS = 24 * 60 * 60
_IDEAS_CACHE_MAX_ENTRIES = 256
_IDEAS_CACHE: dict[str, tuple[float, ProjectIdeasResponse]] = {}
_IDEAS_RATE_SCOPE = "search_ideas"


async def _load_student_ideas_context(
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
            data["learning_goals"] = profile.learning_goals[:300]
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


async def generate_search_ideas(
    db: AsyncSession,
    settings: Settings,
    user_id: UUID,
    request: ProjectIdeasRequest,
    *,
    provider: AiProvider | None = None,
    refresh: bool = False,
) -> ProjectIdeasResponse:
    """Brainstorm original, tailored project ideas for a student's search query."""
    ai_provider = provider if provider is not None else get_ai_provider(settings)
    if ai_provider.name == "disabled":
        raise AppError(
            code="AI_DISABLED",
            message=(
                "AI project ideas are not switched on for this server yet. "
                "Searching real projects still works without them."
            ),
            status_code=503,
        )

    student_profile = await _load_student_ideas_context(db, user_id)
    cache_raw = json.dumps(
        {
            "query": request.query.casefold(),
            "count": request.count,
            "profile": student_profile,
            "provider": ai_provider.name,
            "model": ai_provider.model,
            "prompt_version": IDEAS_PROMPT_VERSION,
        },
        sort_keys=True,
        ensure_ascii=True,
    )
    cache_key = hashlib.sha256(cache_raw.encode("utf-8")).hexdigest()
    if not refresh:
        cached = _IDEAS_CACHE.get(cache_key)
        if cached is not None:
            expires_at, cached_response = cached
            if time.monotonic() < expires_at:
                return cached_response
            _IDEAS_CACHE.pop(cache_key, None)

    if settings.rate_limit_enabled:
        await consume_rate_limits(
            db,
            [
                user_rate_rule(
                    scope=_IDEAS_RATE_SCOPE,
                    user_id=user_id,
                    limit=max(settings.summary_rate_limit_requests, 20),
                    window_seconds=settings.summary_rate_limit_window_seconds,
                )
            ],
        )

    system_prompt, user_prompt = build_search_ideas_prompts(
        query=request.query,
        count=request.count,
        student_profile=student_profile,
        max_context_chars=settings.ai_max_context_chars,
    )
    try:
        validated = await generate_and_validate_search_ideas(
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

    response = ProjectIdeasResponse(
        query=request.query,
        ideas=validated.content.ideas,
        provider=validated.provider,
        model=validated.model,
        generated_at=datetime.now(UTC),
    )
    if len(_IDEAS_CACHE) >= _IDEAS_CACHE_MAX_ENTRIES:
        oldest_key = min(_IDEAS_CACHE, key=lambda key: _IDEAS_CACHE[key][0])
        _IDEAS_CACHE.pop(oldest_key, None)
    _IDEAS_CACHE[cache_key] = (time.monotonic() + _IDEAS_CACHE_TTL_SECONDS, response)
    return response


async def get_search(
    db: AsyncSession,
    user_id: UUID,
    query_id: UUID,
) -> SearchResponse:
    """Return a persisted, owner-scoped search result set."""
    search_query = await db.scalar(
        select(SearchQuery).where(
            SearchQuery.id == query_id,
            SearchQuery.user_id == user_id,
        )
    )
    if search_query is None:
        raise AppError(code="NOT_FOUND", message="Search not found.", status_code=404)

    result_rows = (
        await db.scalars(
            select(SearchResult)
            .where(SearchResult.search_query_id == search_query.id)
            .order_by(SearchResult.rank_position.asc())
        )
    ).all()
    project_ids = [row.project_id for row in result_rows]
    bundles = await _load_project_bundles(db, project_ids)
    preferences = await _load_profile_preferences(db, user_id)

    results: list[SearchResultRead] = []
    for row in result_rows:
        bundle = bundles.get(row.project_id)
        if bundle is None:
            continue
        kind, related_label = classify_bundle_result(bundle)
        if kind == "excluded":
            continue
        breakdown = _validated_breakdown(row.score_contributions)
        results.append(
            SearchResultRead(
                id=row.id,
                rank_position=row.rank_position,
                final_score=row.final_score,
                score_contributions=breakdown,
                explanation=row.explanation,
                match_reasons=_build_match_reasons(breakdown, bundle, preferences),
                result_kind=kind,
                related_label=related_label,
                project=_build_project_read(bundle),
            )
        )
    has_exact_projects = any(item.result_kind == "project" for item in results)
    fallback_notice = (
        _NO_PROJECTS_FALLBACK_NOTICE if (results and not has_exact_projects) else None
    )
    return SearchResponse(
        query_id=search_query.id,
        query=search_query.query_text,
        filters=SearchFilters.model_validate(search_query.filters),
        embedding_model=search_query.embedding_model,
        retrieval=_retrieval_info(search_query.embedding_model),
        has_exact_projects=has_exact_projects,
        fallback_notice=fallback_notice,
        results=results,
        created_at=search_query.created_at,
    )
