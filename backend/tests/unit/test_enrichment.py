"""Unit tests for deterministic rule-based enrichment and taxonomy tagging."""

from __future__ import annotations

from app.models.enums import DifficultyLevel, DurationBucket, HardwareLevel, SourceName
from app.services.enrichment import extract_enrichment

_VALID_SKILLS = frozenset(
    {"python", "pytorch", "hugging-face-transformers", "postgresql", "docker", "rust"}
)
_VALID_DOMAINS = frozenset(
    {
        "artificial-intelligence",
        "machine-learning",
        "computer-vision",
        "natural-language-processing",
        "databases-data-engineering",
    }
)
_VALID_CATEGORIES = frozenset({"application", "data", "research", "systems", "tooling"})


def test_github_rag_repo_extracts_skills_domains_and_estimates() -> None:
    res = extract_enrichment(
        title="alfredodeza/learn-retrieval-augmented-generation",
        summary=(
            "Beginner tutorial to learn retrieval-augmented generation with Python and PostgreSQL."
        ),
        description="Includes Docker setup and pgvector examples.",
        primary_language="Python",
        stars_count=450,
        sources=[(SourceName.GITHUB, {"topics": ["rag", "python", "tutorial"]})],
        valid_skills=_VALID_SKILLS,
        valid_domains=_VALID_DOMAINS,
        valid_categories=_VALID_CATEGORIES,
    )
    skill_slugs = {t.slug for t in res.technologies}
    domain_slugs = {t.slug for t in res.domains}
    assert {"python", "postgresql", "docker"} <= skill_slugs
    assert "natural-language-processing" in domain_slugs
    assert res.difficulty_level == DifficultyLevel.BEGINNER
    assert res.estimated_duration == DurationBucket.UP_TO_1_MONTH
    assert res.hardware_level == HardwareLevel.GPU


def test_arxiv_paper_extracts_category_domains_and_research_category() -> None:
    res = extract_enrichment(
        title="Scaling Vision Transformers for Image Classification",
        summary="We study Vision Transformer training dynamics.",
        description=None,
        primary_language=None,
        stars_count=None,
        sources=[
            (SourceName.ARXIV, {"primary_category": "cs.CV", "categories": ["cs.CV", "cs.LG"]})
        ],
        valid_skills=_VALID_SKILLS,
        valid_domains=_VALID_DOMAINS,
        valid_categories=_VALID_CATEGORIES,
    )
    assert "computer-vision" in {d.slug for d in res.domains}
    assert "machine-learning" in {d.slug for d in res.domains}
    assert "research" in {c.slug for c in res.categories}
    assert res.difficulty_level == DifficultyLevel.ADVANCED
    assert res.estimated_duration == DurationBucket.THREE_PLUS_MONTHS


def test_huggingface_dataset_tags_data_and_basic_hardware() -> None:
    res = extract_enrichment(
        title="rajpurkar/squad_v2",
        summary="Reading comprehension dataset.",
        description=None,
        primary_language=None,
        stars_count=None,
        sources=[
            (
                SourceName.HUGGINGFACE,
                {
                    "resource_type": "dataset",
                    "pipeline_tag": "question-answering",
                    "tags": ["squad"],
                },
            )
        ],
        valid_skills=_VALID_SKILLS,
        valid_domains=_VALID_DOMAINS,
        valid_categories=_VALID_CATEGORIES,
    )
    assert "data" in {c.slug for c in res.categories}
    assert "natural-language-processing" in {d.slug for d in res.domains}
    assert res.hardware_level == HardwareLevel.BASIC
