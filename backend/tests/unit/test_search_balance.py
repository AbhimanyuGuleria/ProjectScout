"""Unit tests for deterministic source-diversity balancing in search results."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from app.models.enums import SourceName
from app.services.search import balance_results_by_source, classify_bundle_result


def _entry(source: SourceName, score: float, rrf: float = 0.01):
    pid = uuid4()
    ranked = SimpleNamespace(final_score=score)
    bundle = SimpleNamespace(sources=[SimpleNamespace(source=source)])
    return (-score, -rrf, pid.hex, ranked, bundle)


def test_balance_mixes_all_eligible_sources_and_keeps_score_order() -> None:
    entries = [
        *[_entry(SourceName.GITHUB, 0.80 - i * 0.01) for i in range(10)],
        *[_entry(SourceName.ARXIV, 0.70 - i * 0.01) for i in range(4)],
        *[_entry(SourceName.HUGGINGFACE, 0.65 - i * 0.01) for i in range(2)],
    ]
    entries.sort(key=lambda item: (item[0], item[1], item[2]))

    selected = balance_results_by_source(entries, limit=10)
    assert len(selected) == 10

    counts = {SourceName.GITHUB: 0, SourceName.ARXIV: 0, SourceName.HUGGINGFACE: 0}
    for entry in selected:
        counts[entry[4].sources[0].source] += 1
    assert counts == {
        SourceName.GITHUB: 4,
        SourceName.ARXIV: 4,
        SourceName.HUGGINGFACE: 2,
    }

    scores = [-entry[0] for entry in selected]
    assert scores == sorted(scores, reverse=True)


def test_balance_excludes_low_relevance_sources_below_ratio() -> None:
    entries = [
        *[_entry(SourceName.GITHUB, 0.90 - i * 0.01) for i in range(6)],
        _entry(SourceName.ARXIV, 0.20),
    ]
    entries.sort(key=lambda item: (item[0], item[1], item[2]))

    selected = balance_results_by_source(entries, limit=5, min_score_ratio=0.55)
    assert len(selected) == 5
    assert all(entry[4].sources[0].source is SourceName.GITHUB for entry in selected)


def test_balance_returns_all_entries_when_under_limit() -> None:
    entries = [
        _entry(SourceName.GITHUB, 0.8),
        _entry(SourceName.ARXIV, 0.7),
    ]
    assert balance_results_by_source(entries, limit=10) == entries


def test_classify_bundle_result_distinguishes_projects_papers_and_collections() -> None:
    def _bundle(title: str, summary: str, sources: list[tuple[SourceName, dict]]):
        return SimpleNamespace(
            project=SimpleNamespace(
                title=title,
                summary=summary,
                description=None,
                stars_count=120,
            ),
            sources=[
                SimpleNamespace(source=src, attribution=attr)
                for src, attr in sources
            ],
        )

    assert classify_bundle_result(
        _bundle(
            "roboflow/supervision",
            "We write your reusable computer vision tools.",
            [(SourceName.GITHUB, {"owner_login": "roboflow", "topics": []})],
        )
    ) == ("project", None)

    assert classify_bundle_result(
        _bundle(
            "Aryan-Chharia/Computer-Vision-Projects",
            "Check out my Computer Vision Repository for projects.",
            [(SourceName.GITHUB, {"owner_login": "Aryan-Chharia", "topics": []})],
        )
    ) == ("related", "Project collection")

    assert classify_bundle_result(
        _bundle(
            "susanli2016/Machine-Learning-with-Python",
            "Python code for common Machine Learning Algorithms",
            [(SourceName.GITHUB, {"owner_login": "susanli2016", "topics": []})],
        )
    ) == ("related", "Learning resource")

    assert classify_bundle_result(
        _bundle(
            "Some Paper Title",
            "Abstract of a machine learning research paper.",
            [(SourceName.ARXIV, {})],
        )
    ) == ("related", "Research paper")

    assert classify_bundle_result(
        _bundle(
            "org/model-v1",
            "Pretrained language model weights.",
            [(SourceName.HUGGINGFACE, {})],
        )
    ) == ("related", "Model or dataset")

    assert classify_bundle_result(
        _bundle(
            "org/demo-app",
            "Interactive web demo app.",
            [(SourceName.HUGGINGFACE, {"resource_type": "space"})],
        )
    ) == ("related", "Interactive Space")

    assert classify_bundle_result(
        _bundle(
            "user/user",
            "Proficient in Python and ML.",
            [(SourceName.GITHUB, {"owner_login": "user", "topics": []})],
        )
    ) == ("excluded", None)
