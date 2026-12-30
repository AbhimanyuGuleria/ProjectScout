"""Deterministic gap analysis reports and evidence-grounded learning roadmaps."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.enums import AnalysisType, DurationBucket, GenerationStatus
from app.models.identity import StudentProfile, UserDomain, UserSkill
from app.models.personalization import AnalysisReport, GeneratedRoadmap
from app.models.projects import Project
from app.models.taxonomy import Domain, Skill
from app.schemas.planning import (
    AnalysisReportContent,
    AnalysisReportCreate,
    AnalysisReportListItem,
    AnalysisReportListResponse,
    AnalysisReportRead,
    GapItemRead,
    RoadmapContent,
    RoadmapCreate,
    RoadmapListItem,
    RoadmapListResponse,
    RoadmapMilestoneRead,
    RoadmapRead,
)
from app.schemas.projects import ComparisonEvidenceItem
from app.schemas.search import SearchProjectRead
from app.services.comparisons import build_comparison_evidence
from app.services.search import _build_project_read, _load_project_bundles

GAP_SCHEMA_VERSION = "gap-analysis-v1"
ROADMAP_SCHEMA_VERSION = "roadmap-v1"

_DIFFICULTY_RANK = {"beginner": 0, "intermediate": 1, "advanced": 2}
_DURATION_RANK = {"up_to_1_month": 0, "1_to_3_months": 1, "3_plus_months": 2}
_HARDWARE_RANK = {"none": 0, "basic": 1, "gpu": 2, "specialized": 3}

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


async def _load_user_snapshot(
    db: AsyncSession,
    user_id: UUID,
) -> tuple[StudentProfile | None, dict[UUID, str], dict[UUID, str]]:
    profile = await db.scalar(select(StudentProfile).where(StudentProfile.user_id == user_id))
    skill_rows = (
        await db.execute(
            select(UserSkill.skill_id, UserSkill.proficiency, Skill.name)
            .join(Skill, Skill.id == UserSkill.skill_id)
            .where(UserSkill.user_id == user_id)
        )
    ).all()
    domain_rows = (
        await db.execute(
            select(UserDomain.domain_id, Domain.name)
            .join(Domain, Domain.id == UserDomain.domain_id)
            .where(UserDomain.user_id == user_id)
        )
    ).all()
    skills = {skill_id: prof.value for skill_id, prof, _ in skill_rows}
    domains = {domain_id: name for domain_id, name in domain_rows}
    return profile, skills, domains


def build_gap_analysis(
    *,
    project: SearchProjectRead,
    profile: StudentProfile | None,
    user_skills: dict[UUID, str],
    user_domains: dict[UUID, str],
    report_type: AnalysisType,
) -> tuple[AnalysisReportContent, list[ComparisonEvidenceItem]]:
    """Deterministically compare a student's declared profile against stored project evidence."""
    evidence = build_comparison_evidence([project])
    base_evidence_ids = [str(project.id), *[str(src.id) for src in project.sources]]

    gaps: list[GapItemRead] = []
    evidence_gaps: list[str] = []

    if not project.sources:
        evidence_gaps.append("No verified source records are stored for this project.")

    # Skills / technologies comparison
    if project.technologies:
        for tech in project.technologies:
            if tech.id in user_skills:
                gaps.append(
                    GapItemRead(
                        kind="skill",
                        item_id=str(tech.id),
                        name=tech.name,
                        status="matched",
                        student_value=user_skills[tech.id],
                        project_value=tech.derivation_method,
                        rationale=(
                            f"Declared in your profile ({user_skills[tech.id]}) and tagged "
                            f"on this project via {tech.derivation_method}."
                        ),
                        evidence_ids=base_evidence_ids,
                    )
                )
            else:
                gaps.append(
                    GapItemRead(
                        kind="skill",
                        item_id=str(tech.id),
                        name=tech.name,
                        status="missing",
                        student_value=None,
                        project_value=tech.derivation_method,
                        rationale=(
                            "Tagged on this project, but not listed in your saved skills. "
                            "Unlisted skills are never assumed."
                        ),
                        evidence_ids=base_evidence_ids,
                    )
                )
    else:
        evidence_gaps.append("No derived technology tags are stored for this project yet.")

    # Domain interests comparison
    if project.domains:
        for domain in project.domains:
            if domain.id in user_domains:
                gaps.append(
                    GapItemRead(
                        kind="domain",
                        item_id=str(domain.id),
                        name=domain.name,
                        status="matched",
                        student_value="Interested",
                        project_value=domain.derivation_method,
                        rationale="Matches one of your saved interest domains.",
                        evidence_ids=base_evidence_ids,
                    )
                )
            else:
                gaps.append(
                    GapItemRead(
                        kind="domain",
                        item_id=str(domain.id),
                        name=domain.name,
                        status="uncertain",
                        student_value=None,
                        project_value=domain.derivation_method,
                        rationale=(
                            "Project domain is not currently in your saved interest domains."
                        ),
                        evidence_ids=base_evidence_ids,
                    )
                )
    else:
        evidence_gaps.append("No derived domain tags are stored for this project yet.")

    # Practical constraints (difficulty, duration, hardware)
    enrichment = project.enrichment

    def _compare_constraint(
        *,
        label: str,
        student_enum: str | None,
        project_enum: str | None,
        ranks: dict[str, int],
        labels: dict[str, str],
        fit_when_gte: bool,
    ) -> None:
        if project_enum is None:
            gaps.append(
                GapItemRead(
                    kind="constraint",
                    name=label,
                    status="uncertain",
                    student_value=labels.get(student_enum, student_enum) if student_enum else None,
                    project_value=None,
                    rationale=f"No heuristic {label.lower()} estimate is stored for this project.",
                    evidence_ids=[str(project.id)],
                )
            )
            evidence_gaps.append(f"Project {label.lower()} estimate is missing.")
            return
        if student_enum is None:
            gaps.append(
                GapItemRead(
                    kind="constraint",
                    name=label,
                    status="uncertain",
                    student_value=None,
                    project_value=labels.get(project_enum, project_enum),
                    rationale=(
                        f"Set your {label.lower()} preference in Academic Profile to check fit."
                    ),
                    evidence_ids=[str(project.id)],
                )
            )
            return
        s_rank = ranks[student_enum]
        p_rank = ranks[project_enum]
        is_match = s_rank >= p_rank if fit_when_gte else p_rank <= s_rank
        gaps.append(
            GapItemRead(
                kind="constraint",
                name=label,
                status="matched" if is_match else "missing",
                student_value=labels.get(student_enum, student_enum),
                project_value=labels.get(project_enum, project_enum),
                rationale=(
                    f"Your setting ({labels[student_enum]}) satisfies the estimated "
                    f"{label.lower()} ({labels[project_enum]})."
                    if is_match
                    else (
                        f"Estimated {label.lower()} ({labels[project_enum]}) exceeds your "
                        f"current setting ({labels[student_enum]})."
                    )
                ),
                evidence_ids=[str(project.id)],
            )
        )

    _compare_constraint(
        label="Difficulty",
        student_enum=(
            profile.preferred_difficulty.value if profile and profile.preferred_difficulty else None
        ),
        project_enum=(enrichment.difficulty_level.value if enrichment.difficulty_level else None),
        ranks=_DIFFICULTY_RANK,
        labels=_DIFFICULTY_LABELS,
        fit_when_gte=True,
    )
    _compare_constraint(
        label="Duration",
        student_enum=(
            profile.available_duration.value if profile and profile.available_duration else None
        ),
        project_enum=(
            enrichment.estimated_duration.value if enrichment.estimated_duration else None
        ),
        ranks=_DURATION_RANK,
        labels=_DURATION_LABELS,
        fit_when_gte=True,
    )
    _compare_constraint(
        label="Hardware",
        student_enum=(
            profile.available_hardware.value if profile and profile.available_hardware else None
        ),
        project_enum=(enrichment.hardware_level.value if enrichment.hardware_level else None),
        ranks=_HARDWARE_RANK,
        labels=_HARDWARE_LABELS,
        fit_when_gte=True,
    )

    matched_count = sum(1 for item in gaps if item.status == "matched")
    missing_count = sum(1 for item in gaps if item.status == "missing")
    uncertain_count = sum(1 for item in gaps if item.status == "uncertain")
    decided = matched_count + missing_count
    fit_score = round(matched_count / decided, 4) if decided > 0 else None

    score_phrase = (
        f"Deterministic fit ratio: {fit_score:.0%} across {decided} comparable items."
        if fit_score is not None
        else "Insufficient paired profile and project tags to compute a deterministic fit ratio."
    )
    summary = (
        f"Gap analysis ({report_type.value}) for {project.title}: "
        f"{matched_count} matched, {missing_count} missing, {uncertain_count} uncertain. "
        f"{score_phrase}"
    )

    content = AnalysisReportContent(
        fit_score=fit_score,
        matched_count=matched_count,
        missing_count=missing_count,
        uncertain_count=uncertain_count,
        summary=summary,
        gaps=gaps,
        evidence_gaps=evidence_gaps,
        ai_status="not_requested",
    )
    return content, evidence


def _weeks_label(hours: int, weekly_hours: int) -> str:
    weeks = max(1, math.ceil(hours / max(1, weekly_hours)))
    return "1 week" if weeks == 1 else f"~{weeks} weeks"


def build_learning_roadmap(
    *,
    project: SearchProjectRead,
    weekly_hours: int,
    target_duration: DurationBucket | None,
    missing_skills: list[str],
) -> tuple[RoadmapContent, list[ComparisonEvidenceItem]]:
    """Build a deterministic, evidence-grounded milestone roadmap with heuristic estimates."""
    evidence = build_comparison_evidence([project])
    base_evidence_ids = [str(project.id), *[str(src.id) for src in project.sources]]
    evidence_gaps: list[str] = []
    if not project.sources:
        evidence_gaps.append("No verified source records are stored for this project.")
    if not project.technologies:
        evidence_gaps.append("No derived technology tags are stored; prerequisites are generic.")

    milestones: list[RoadmapMilestoneRead] = []
    order = 1

    # Phase 1: Prerequisites (if missing skills exist)
    if missing_skills:
        prereq_hours = min(40, max(8, len(missing_skills) * 6))
        skill_preview = ", ".join(missing_skills[:8])
        milestones.append(
            RoadmapMilestoneRead(
                order=order,
                phase="prerequisites",
                title="Close declared skill gaps",
                estimated_hours=prereq_hours,
                estimated_weeks=_weeks_label(prereq_hours, weekly_hours),
                goals=[
                    f"Build foundational familiarity with: {skill_preview}.",
                    "Complete a small runnable smoke exercise for each unlisted skill.",
                ],
                checkpoint="Can explain and run basic examples for every missing skill listed.",
                evidence_ids=base_evidence_ids,
            )
        )
        order += 1

    # Phase 2: Source reading & environment setup
    setup_hours = 8
    milestones.append(
        RoadmapMilestoneRead(
            order=order,
            phase="foundation",
            title="Inspect verified sources and set up workspace",
            estimated_hours=setup_hours,
            estimated_weeks=_weeks_label(setup_hours, weekly_hours),
            goals=[
                f"Review stored source records and license ({project.license or 'check source'}).",
                "Reproduce baseline environment/dependencies on your available hardware.",
            ],
            checkpoint="Baseline project setup runs locally with notes citing source evidence IDs.",
            evidence_ids=base_evidence_ids,
        )
    )
    order += 1

    # Phase 3: Core implementation
    difficulty = (
        project.enrichment.difficulty_level.value if project.enrichment.difficulty_level else None
    )
    impl_hours = {"beginner": 16, "intermediate": 28, "advanced": 44}.get(difficulty or "", 24)
    milestones.append(
        RoadmapMilestoneRead(
            order=order,
            phase="implementation",
            title="Implement core project workflow",
            estimated_hours=impl_hours,
            estimated_weeks=_weeks_label(impl_hours, weekly_hours),
            goals=[
                "Build an end-to-end minimal slice aligned with the project's primary goal.",
                "Track deviations, design trade-offs, and dataset/API constraints honestly.",
            ],
            checkpoint="Core workflow runs cleanly on representative inputs without manual fixes.",
            evidence_ids=base_evidence_ids,
        )
    )
    order += 1

    # Phase 4: Validation & evaluation
    val_hours = 12
    milestones.append(
        RoadmapMilestoneRead(
            order=order,
            phase="validation",
            title="Validate outputs and document limitations",
            estimated_hours=val_hours,
            estimated_weeks=_weeks_label(val_hours, weekly_hours),
            goals=[
                "Run repeatable checks or evaluation experiments against clear metrics.",
                "Separate verified observations from heuristic estimates in your write-up.",
            ],
            checkpoint="Evaluation results and known limitations are recorded reproducibly.",
            evidence_ids=base_evidence_ids,
        )
    )
    order += 1

    # Phase 5: Wrap-up & presentation
    wrap_hours = 6
    milestones.append(
        RoadmapMilestoneRead(
            order=order,
            phase="wrap_up",
            title="Package report, attribution, and demo",
            estimated_hours=wrap_hours,
            estimated_weeks=_weeks_label(wrap_hours, weekly_hours),
            goals=[
                "Preserve full attribution and retrieval dates for every referenced source.",
                "Prepare a concise walkthrough covering problem, fit, trade-offs, and results.",
            ],
            checkpoint="Deliverable package is reproducible, attributed, and presentation-ready.",
            evidence_ids=base_evidence_ids,
        )
    )

    total_hours = sum(m.estimated_hours for m in milestones)
    total_weeks = max(1, math.ceil(total_hours / max(1, weekly_hours)))
    duration_label = f"~{total_hours} hours (~{total_weeks} weeks at {weekly_hours} hrs/week)"
    summary = (
        f"Deterministic {len(milestones)}-milestone roadmap for {project.title}: "
        f"{duration_label}. {len(missing_skills)} unlisted skill gap(s) addressed first."
    )
    content = RoadmapContent(
        summary=summary,
        weekly_hours=weekly_hours,
        target_duration=target_duration,
        total_estimated_hours=total_hours,
        estimated_duration_label=duration_label,
        missing_skills=missing_skills,
        milestones=milestones,
        evidence_gaps=evidence_gaps,
        estimation_note=(
            "All hour and week ranges are deterministic heuristic estimates, not source facts. "
            "No external course URLs are generated."
        ),
        ai_status="not_requested",
    )
    return content, evidence


async def create_analysis_report(
    db: AsyncSession,
    user_id: UUID,
    payload: AnalysisReportCreate,
) -> AnalysisReportRead:
    bundles = await _load_project_bundles(db, [payload.project_id])
    bundle = bundles.get(payload.project_id)
    if bundle is None:
        raise AppError(code="NOT_FOUND", message="Project not found.", status_code=404)

    project_read = _build_project_read(bundle)
    profile, user_skills, user_domains = await _load_user_snapshot(db, user_id)
    content, evidence = build_gap_analysis(
        project=project_read,
        profile=profile,
        user_skills=user_skills,
        user_domains=user_domains,
        report_type=payload.report_type,
    )
    if payload.include_ai_narrative:
        content.ai_status = "unavailable"
        content.ai_error = (
            "AI narrative generation is disabled on this server; deterministic analysis completed."
        )

    evidence_refs = [item.id for item in evidence]
    now = datetime.now(UTC)
    report = AnalysisReport(
        user_id=user_id,
        project_id=payload.project_id,
        report_type=payload.report_type,
        status=GenerationStatus.COMPLETED,
        parameters={"include_ai_narrative": payload.include_ai_narrative},
        content=content.model_dump(mode="json"),
        provider="deterministic",
        model="rule-engine-v1",
        prompt_version=None,
        schema_version=GAP_SCHEMA_VERSION,
        evidence_refs=evidence_refs,
        completed_at=now,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return _hydrate_report_read(report, project_read.title, evidence)


def _hydrate_report_read(
    report: AnalysisReport,
    project_title: str,
    evidence: list[ComparisonEvidenceItem],
) -> AnalysisReportRead:
    content = (
        AnalysisReportContent.model_validate(report.content)
        if isinstance(report.content, dict)
        else None
    )
    return AnalysisReportRead(
        id=report.id,
        project_id=report.project_id,
        project_title=project_title,
        report_type=report.report_type,
        status=report.status,
        content=content,
        evidence=evidence,
        evidence_refs=list(report.evidence_refs or []),
        provider=report.provider,
        model=report.model,
        prompt_version=report.prompt_version,
        schema_version=report.schema_version,
        error_code=report.error_code,
        error_message=report.error_message,
        created_at=report.created_at,
        completed_at=report.completed_at,
    )


async def list_analysis_reports(
    db: AsyncSession,
    user_id: UUID,
) -> AnalysisReportListResponse:
    rows = (
        await db.scalars(
            select(AnalysisReport)
            .where(AnalysisReport.user_id == user_id)
            .order_by(AnalysisReport.created_at.desc(), AnalysisReport.id.asc())
        )
    ).all()
    if not rows:
        return AnalysisReportListResponse(items=[], total=0)
    project_ids = list({row.project_id for row in rows})
    title_rows = (
        await db.execute(select(Project.id, Project.title).where(Project.id.in_(project_ids)))
    ).all()
    titles = {pid: title for pid, title in title_rows}

    items: list[AnalysisReportListItem] = []
    for row in rows:
        raw: dict[str, Any] = row.content if isinstance(row.content, dict) else {}
        items.append(
            AnalysisReportListItem(
                id=row.id,
                project_id=row.project_id,
                project_title=titles.get(row.project_id, "Unknown project"),
                report_type=row.report_type,
                status=row.status,
                fit_score=raw.get("fit_score"),
                matched_count=int(raw.get("matched_count", 0)),
                missing_count=int(raw.get("missing_count", 0)),
                uncertain_count=int(raw.get("uncertain_count", 0)),
                created_at=row.created_at,
            )
        )
    return AnalysisReportListResponse(items=items, total=len(items))


async def get_analysis_report(
    db: AsyncSession,
    user_id: UUID,
    report_id: UUID,
) -> AnalysisReportRead:
    report = await db.scalar(
        select(AnalysisReport).where(
            AnalysisReport.id == report_id,
            AnalysisReport.user_id == user_id,
        )
    )
    if report is None:
        raise AppError(code="NOT_FOUND", message="Analysis report not found.", status_code=404)
    bundles = await _load_project_bundles(db, [report.project_id])
    bundle = bundles.get(report.project_id)
    if bundle is None:
        return _hydrate_report_read(report, "Unknown project", [])
    project_read = _build_project_read(bundle)
    return _hydrate_report_read(
        report, project_read.title, build_comparison_evidence([project_read])
    )


async def create_roadmap(
    db: AsyncSession,
    user_id: UUID,
    payload: RoadmapCreate,
) -> RoadmapRead:
    bundles = await _load_project_bundles(db, [payload.project_id])
    bundle = bundles.get(payload.project_id)
    if bundle is None:
        raise AppError(code="NOT_FOUND", message="Project not found.", status_code=404)

    project_read = _build_project_read(bundle)
    profile, user_skills, _ = await _load_user_snapshot(db, user_id)
    weekly_hours = payload.weekly_hours or (
        profile.weekly_hours if profile and profile.weekly_hours else 10
    )
    target_duration = payload.target_duration or (profile.available_duration if profile else None)
    missing_skills = [tech.name for tech in project_read.technologies if tech.id not in user_skills]

    content, evidence = build_learning_roadmap(
        project=project_read,
        weekly_hours=weekly_hours,
        target_duration=target_duration,
        missing_skills=missing_skills,
    )
    if payload.include_ai_narrative:
        content.ai_status = "unavailable"
        content.ai_error = (
            "AI narrative generation is disabled on this server; deterministic roadmap completed."
        )

    evidence_refs = [item.id for item in evidence]
    now = datetime.now(UTC)
    roadmap = GeneratedRoadmap(
        user_id=user_id,
        project_id=payload.project_id,
        status=GenerationStatus.COMPLETED,
        input_params={
            "weekly_hours": weekly_hours,
            "target_duration": target_duration.value if target_duration else None,
        },
        content=content.model_dump(mode="json"),
        provider="deterministic",
        model="roadmap-planner-v1",
        prompt_version=None,
        schema_version=ROADMAP_SCHEMA_VERSION,
        evidence_refs=evidence_refs,
        completed_at=now,
    )
    db.add(roadmap)
    await db.commit()
    await db.refresh(roadmap)
    return _hydrate_roadmap_read(roadmap, project_read.title, evidence)


def _hydrate_roadmap_read(
    roadmap: GeneratedRoadmap,
    project_title: str,
    evidence: list[ComparisonEvidenceItem],
) -> RoadmapRead:
    content = (
        RoadmapContent.model_validate(roadmap.content)
        if isinstance(roadmap.content, dict)
        else None
    )
    params = roadmap.input_params if isinstance(roadmap.input_params, dict) else {}
    raw_duration = params.get("target_duration")
    target_duration = DurationBucket(raw_duration) if raw_duration in _DURATION_RANK else None
    weekly_hours = (
        params.get("weekly_hours") if isinstance(params.get("weekly_hours"), int) else None
    )
    return RoadmapRead(
        id=roadmap.id,
        project_id=roadmap.project_id,
        project_title=project_title,
        status=roadmap.status,
        weekly_hours=weekly_hours,
        target_duration=target_duration,
        content=content,
        evidence=evidence,
        evidence_refs=list(roadmap.evidence_refs or []),
        provider=roadmap.provider,
        model=roadmap.model,
        prompt_version=roadmap.prompt_version,
        schema_version=roadmap.schema_version,
        error_code=roadmap.error_code,
        error_message=roadmap.error_message,
        created_at=roadmap.created_at,
        completed_at=roadmap.completed_at,
    )


async def list_roadmaps(
    db: AsyncSession,
    user_id: UUID,
) -> RoadmapListResponse:
    rows = (
        await db.scalars(
            select(GeneratedRoadmap)
            .where(GeneratedRoadmap.user_id == user_id)
            .order_by(GeneratedRoadmap.created_at.desc(), GeneratedRoadmap.id.asc())
        )
    ).all()
    if not rows:
        return RoadmapListResponse(items=[], total=0)
    project_ids = list({row.project_id for row in rows})
    title_rows = (
        await db.execute(select(Project.id, Project.title).where(Project.id.in_(project_ids)))
    ).all()
    titles = {pid: title for pid, title in title_rows}

    items: list[RoadmapListItem] = []
    for row in rows:
        raw: dict[str, Any] = row.content if isinstance(row.content, dict) else {}
        milestones = raw.get("milestones")
        items.append(
            RoadmapListItem(
                id=row.id,
                project_id=row.project_id,
                project_title=titles.get(row.project_id, "Unknown project"),
                status=row.status,
                total_estimated_hours=raw.get("total_estimated_hours"),
                milestone_count=len(milestones) if isinstance(milestones, list) else 0,
                created_at=row.created_at,
            )
        )
    return RoadmapListResponse(items=items, total=len(items))


async def get_roadmap(
    db: AsyncSession,
    user_id: UUID,
    roadmap_id: UUID,
) -> RoadmapRead:
    roadmap = await db.scalar(
        select(GeneratedRoadmap).where(
            GeneratedRoadmap.id == roadmap_id,
            GeneratedRoadmap.user_id == user_id,
        )
    )
    if roadmap is None:
        raise AppError(code="NOT_FOUND", message="Roadmap not found.", status_code=404)
    bundles = await _load_project_bundles(db, [roadmap.project_id])
    bundle = bundles.get(roadmap.project_id)
    if bundle is None:
        return _hydrate_roadmap_read(roadmap, "Unknown project", [])
    project_read = _build_project_read(bundle)
    return _hydrate_roadmap_read(
        roadmap, project_read.title, build_comparison_evidence([project_read])
    )


async def delete_analysis_report(
    db: AsyncSession,
    user_id: UUID,
    report_id: UUID,
) -> None:
    report = await db.scalar(
        select(AnalysisReport).where(
            AnalysisReport.id == report_id,
            AnalysisReport.user_id == user_id,
        )
    )
    if report is None:
        raise AppError(code="NOT_FOUND", message="Analysis report not found.", status_code=404)
    await db.execute(delete(AnalysisReport).where(AnalysisReport.id == report.id))
    await db.commit()


async def delete_roadmap(
    db: AsyncSession,
    user_id: UUID,
    roadmap_id: UUID,
) -> None:
    roadmap = await db.scalar(
        select(GeneratedRoadmap).where(
            GeneratedRoadmap.id == roadmap_id,
            GeneratedRoadmap.user_id == user_id,
        )
    )
    if roadmap is None:
        raise AppError(code="NOT_FOUND", message="Roadmap not found.", status_code=404)
    await db.execute(delete(GeneratedRoadmap).where(GeneratedRoadmap.id == roadmap.id))
    await db.commit()
