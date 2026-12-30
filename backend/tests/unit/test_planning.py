"""Unit tests for Phase 7 deterministic gap analysis and learning roadmaps."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.models.enums import (
    AnalysisType,
    DifficultyLevel,
    DurationBucket,
    HardwareLevel,
    SourceName,
)
from app.schemas.search import ProjectEnrichmentRead, SearchProjectRead, SourceRead, TagRead
from app.services.planning import build_gap_analysis, build_learning_roadmap


def _sample_project() -> tuple[SearchProjectRead, TagRead, TagRead]:
    now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    python_tag = TagRead(
        id=uuid4(), slug="python", name="Python", derivation_method="rule", confidence=0.95
    )
    pytorch_tag = TagRead(
        id=uuid4(), slug="pytorch", name="PyTorch", derivation_method="rule", confidence=0.9
    )
    project = SearchProjectRead(
        id=uuid4(),
        title="Vision Transformer Lab",
        summary="Academic vision transformer benchmark.",
        description="Benchmark description.",
        primary_language="Python",
        license="Apache-2.0",
        stars_count=300,
        forks_count=40,
        source_created_at=now,
        source_updated_at=now,
        published_at=now,
        sources=[
            SourceRead(
                id=uuid4(),
                source=SourceName.GITHUB,
                external_id="org/vit-lab",
                source_url="https://github.com/org/vit-lab",
                source_updated_at=now,
                retrieved_at=now,
                attribution={"owner": "org"},
            )
        ],
        technologies=[python_tag, pytorch_tag],
        domains=[],
        categories=[],
        enrichment=ProjectEnrichmentRead(
            difficulty_level=DifficultyLevel.INTERMEDIATE,
            difficulty_confidence=0.8,
            estimated_duration=DurationBucket.ONE_TO_3_MONTHS,
            duration_confidence=0.75,
            hardware_level=HardwareLevel.GPU,
            hardware_confidence=0.85,
            enrichment_method="heuristic-v1",
            enriched_at=now,
        ),
    )
    return project, python_tag, pytorch_tag


def test_gap_analysis_marks_unlisted_skills_missing_and_records_evidence() -> None:
    project, python_tag, pytorch_tag = _sample_project()
    content, evidence = build_gap_analysis(
        project=project,
        profile=None,
        user_skills={python_tag.id: "advanced"},
        user_domains={},
        report_type=AnalysisType.COMBINED,
    )
    by_name = {g.name: g for g in content.gaps}
    assert by_name["Python"].status == "matched"
    assert by_name["PyTorch"].status == "missing"
    assert by_name["Difficulty"].status == "uncertain"
    assert content.matched_count == 1
    assert content.missing_count == 1
    assert content.fit_score == 0.5
    assert {e.id for e in evidence} == {str(project.id), str(project.sources[0].id)}
    assert pytorch_tag.name in by_name


def test_roadmap_is_ordered_heuristic_and_contains_no_external_urls() -> None:
    project, _, _ = _sample_project()
    content, _ = build_learning_roadmap(
        project=project,
        weekly_hours=10,
        target_duration=DurationBucket.ONE_TO_3_MONTHS,
        missing_skills=["PyTorch"],
    )
    assert [m.order for m in content.milestones] == [1, 2, 3, 4, 5]
    assert content.milestones[0].phase == "prerequisites"
    assert all(m.is_heuristic_estimate for m in content.milestones)
    assert content.total_estimated_hours == sum(m.estimated_hours for m in content.milestones)
    serialized = content.model_dump_json()
    assert "http://" not in serialized and "https://" not in serialized
