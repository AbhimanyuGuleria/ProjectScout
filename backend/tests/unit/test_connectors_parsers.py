"""Offline parser, normalization, and request-shape tests for all source connectors."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from app.connectors import arxiv, github, huggingface
from app.connectors.base import ConnectorError
from app.models.enums import SourceName
from tests.connector_fixtures import (
    fixture_json,
    fixture_response,
    fixture_text,
    mock_connector_http,
)


def test_github_repository_fixture_is_normalized_with_provenance() -> None:
    raw = fixture_json("github_repository.json")
    record = github.parse_repository(raw)

    assert record.source is SourceName.GITHUB
    assert record.external_id == "123456"
    assert record.source_url == "https://github.com/example-org/quantum-notes"
    assert record.title == "example-org/quantum-notes"
    assert record.summary == "A reproducible toolkit for quantum circuit experiments."
    assert record.primary_language == "Python"
    assert record.license == "MIT"
    assert record.stars_count == 420
    assert record.forks_count == 35
    assert record.source_created_at == datetime(2024, 1, 15, 10, 0, tzinfo=UTC)
    assert record.source_updated_at == datetime(2026, 1, 20, 12, 30, tzinfo=UTC)
    assert record.attribution["provider"] == "GitHub REST API"
    assert record.attribution["owner_login"] == "example-org"
    assert record.attribution["topics"] == ["quantum", "education"]
    assert record.raw_payload == raw


def test_github_search_fixture_and_empty_results() -> None:
    records = github.parse_repository_search(fixture_json("github_search.json"))
    assert len(records) == 1
    assert records[0].external_id == "123456"
    assert github.parse_repository_search({"items": []}) == []
    assert (
        github.parse_repository(
            {"id": 5, "full_name": "a/b", "html_url": "http://github.com/a/b"}
        ).source_url
        == "http://github.com/a/b"
    )


def test_github_alternate_license_falls_back_to_name() -> None:
    payload = fixture_json("github_repository.json")
    payload["license"] = {"spdx_id": "NOASSERTION", "name": "Custom License"}
    assert github.parse_repository(payload).license == "Custom License"
    payload["license"] = None
    assert github.parse_repository(payload).license is None
    payload["license"] = {"spdx_id": "NOASSERTION", "name": ""}
    assert github.parse_repository(payload).license is None


@pytest.mark.parametrize(
    ("owner", "repo"),
    [
        ("", "repo"),
        ("owner", ""),
        ("..", "repo"),
        ("owner/name", "repo"),
        ("owner", "bad name"),
        ("-owner", "repo"),
        ("owner", "repo?tab=readme"),
        (123, "repo"),
    ],
)
def test_github_repository_refs_reject_unsafe_values(owner: object, repo: object) -> None:
    with pytest.raises(ConnectorError) as exc_info:
        github.normalize_repository_ref(owner, repo)
    assert exc_info.value.code == "CONNECTOR_INVALID_INPUT"


def test_github_repository_refs_accept_common_repository_names() -> None:
    assert github.normalize_repository_ref(" example-org ", " quantum_notes.js ") == (
        "example-org",
        "quantum_notes.js",
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", None),
        ("id", True),
        ("id", -1),
        ("id", "123456"),
        ("full_name", ""),
        ("html_url", "ftp://github.com/example-org/quantum-notes"),
        ("html_url", "https://evil.example/example-org/quantum-notes"),
        ("html_url", None),
        ("stargazers_count", -1),
        ("stargazers_count", "420"),
        ("stargazers_count", True),
        ("forks_count", -5),
        ("updated_at", "not-a-timestamp"),
        ("topics", "quantum"),
        ("topics", ["quantum", 3]),
        ("license", "MIT"),
        ("archived", "false"),
        ("description", 42),
        ("owner", "example-org"),
    ],
)
def test_github_malformed_payloads_are_rejected(field: str, value: object) -> None:
    payload: dict[str, Any] = fixture_json("github_repository.json")
    if value is None and field in {"id", "html_url"}:
        payload.pop(field)
    else:
        payload[field] = value
    with pytest.raises(ConnectorError):
        github.parse_repository(payload)


def test_github_malformed_search_payload_shape_is_rejected() -> None:
    with pytest.raises(ConnectorError) as exc_info:
        github.parse_repository_search([])
    assert exc_info.value.code == "CONNECTOR_INVALID_PAYLOAD"
    with pytest.raises(ConnectorError) as exc_info:
        github.parse_repository_search({"items": "not-a-list"})
    assert exc_info.value.code == "CONNECTOR_INVALID_PAYLOAD"
    with pytest.raises(ConnectorError):
        github.parse_repository({"id": 1})


async def test_github_requests_use_allowlisted_api_and_optional_token() -> None:
    seen: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/search/repositories":
            return fixture_response("github_search.json")
        return fixture_response("github_repository.json")

    async with mock_connector_http(handler) as (http, sleeps):
        record = await github.fetch_repository(
            http,
            "example-org",
            "quantum-notes",
            token="gh_test_token",
        )
        results = await github.search_repositories(http, "quantum   notes", limit=1)

    assert record.external_id == "123456"
    assert len(results) == 1
    assert seen[0].url == "https://api.github.com/repos/example-org/quantum-notes"
    assert seen[0].headers["authorization"] == "Bearer gh_test_token"
    assert seen[0].headers["accept"] == "application/vnd.github+json"
    assert seen[0].headers["x-github-api-version"] == "2022-11-28"
    assert seen[1].url.path == "/search/repositories"
    assert seen[1].url.params["q"] == "quantum notes"
    assert seen[1].url.params["per_page"] == "1"
    assert sleeps == []


def test_github_project_query_strips_conversational_filler_and_adds_quality_qualifiers() -> None:
    q = github.build_github_project_query(
        "i am a cse third year student i want to make a uniques AI/ML project "
        "for my mahine learning subject"
    )
    assert '("machine learning" OR "artificial intelligence")' in q
    assert "archived:false" in q
    assert "fork:false" in q
    assert "stars:>=15" in q
    assert "student" not in q
    assert "uniques" not in q
    assert "mahine" not in q
    assert "subject" not in q


@pytest.mark.parametrize(
    ("title", "summary", "owner", "topics", "archived", "stars", "expected"),
    [
        (
            "markredito/selfstudy-roadmap-ml-ai",
            "A beginner's roadmap to self studying Machine Learning and AI",
            "markredito",
            [],
            False,
            260,
            True,
        ),
        (
            "Qu3tzal/ai-ml-learning-path",
            "A list of (mostly free) ressources to learn Artificial Intelligence.",
            "Qu3tzal",
            [],
            False,
            22,
            True,
        ),
        (
            "revanpadhye/revanpadhye",
            "Proficient in Java, AIML, Python, SQL",
            "revanpadhye",
            [],
            False,
            0,
            True,
        ),
        (
            "AshishVajpayee/VTU-AIML-Lab-Programs",
            "AI and ML lab programs VTU 18 Scheme",
            "AshishVajpayee",
            [],
            False,
            65,
            True,
        ),
        (
            "sindresorhus/awesome-python",
            "An opinionated list of awesome Python frameworks",
            "sindresorhus",
            ["awesome-list"],
            False,
            100000,
            True,
        ),
        (
            "CherryBoy16/Portfolio-16",
            "A modern and fully responsive developer portfolio built with HTML, CSS.",
            "CherryBoy16",
            [],
            False,
            0,
            True,
        ),
        (
            "greyhatguy007/Machine-Learning-Specialization-Coursera",
            "Contains Solutions and Notes for the Machine Learning Specialization By Stanford",
            "greyhatguy007",
            [],
            False,
            8233,
            True,
        ),
        (
            "instillai/machine-learning-course",
            "Machine Learning Course with Python",
            "instillai",
            [],
            False,
            7039,
            True,
        ),
        (
            "rasbt/python-machine-learning-book-3rd-edition",
            "The Python Machine Learning (3rd edition) book code repository",
            "rasbt",
            [],
            False,
            5069,
            True,
        ),
        (
            "MLNLP-World/DeepLearning-MuLi-Notes",
            "Notes about courses Dive into Deep Learning by Mu Li",
            "MLNLP-World",
            [],
            False,
            3882,
            True,
        ),
        (
            "EpistasisLab/tpot",
            "A Python Automated Machine Learning tool that optimizes ML pipelines.",
            "EpistasisLab",
            ["automl", "machine-learning"],
            False,
            10058,
            False,
        ),
        (
            "Lekhana7671/Plant-Disease-Prediction",
            "Web app that identifies plant diseases through uploaded leaf images.",
            "Lekhana7671",
            ["deep-learning"],
            False,
            12,
            False,
        ),
        (
            "org/old-tool",
            "An archived CLI utility.",
            "org",
            [],
            True,
            50,
            True,
        ),
    ],
)
def test_github_non_project_classifier_filters_roadmaps_and_keeps_real_projects(
    title: str,
    summary: str,
    owner: str,
    topics: list[str],
    archived: bool,
    stars: int,
    expected: bool,
) -> None:
    assert (
        github.is_non_project_github_repo(
            title=title,
            summary=summary,
            owner_login=owner,
            topics=topics,
            archived=archived,
            stars_count=stars,
        )
        is expected
    )


def test_arxiv_feed_fixture_is_normalized_with_provenance() -> None:
    records = arxiv.parse_feed(fixture_text("arxiv_feed.xml"))

    assert len(records) == 2
    first = records[0]
    assert first.source is SourceName.ARXIV
    assert first.external_id == "1706.03762"
    assert first.source_url == "http://arxiv.org/abs/1706.03762v7"
    assert first.title == "Attention Is All You Need"
    assert first.summary is not None
    assert "\n" not in first.summary
    assert first.summary.startswith("The dominant sequence transduction models")
    assert first.published_at == datetime(2017, 6, 12, 17, 57, 34, tzinfo=UTC)
    assert first.source_created_at == first.published_at
    assert first.source_updated_at == datetime(2023, 8, 2, 0, 0, tzinfo=UTC)
    assert first.attribution["authors"] == ["Ashish Vaswani", "Noam Shazeer"]
    assert first.attribution["primary_category"] == "cs.CL"
    assert first.attribution["categories"] == ["cs.CL", "cs.LG"]
    assert first.attribution["pdf_url"] == "http://arxiv.org/pdf/1706.03762v7"
    assert first.attribution["comment"] == "15 pages, 5 figures"
    assert first.raw_payload["arxiv_id"] == "1706.03762v7"
    assert first.raw_payload["base_id"] == "1706.03762"

    second = records[1]
    assert second.external_id == "2401.01234"
    assert second.attribution["journal_ref"] == "Example Journal of ML Education 2 (2024)"
    assert arxiv.parse_feed(fixture_text("arxiv_empty.xml")) == []


def test_arxiv_normalize_paper_ids_deduplicates_and_validates() -> None:
    assert arxiv.normalize_paper_ids(
        ["1706.03762v7", "1706.03762v7", "hep-th/9901001", "math.GT/0309136v2"]
    ) == ["1706.03762v7", "hep-th/9901001", "math.GT/0309136v2"]
    for invalid in (["../1706.03762"], ["1706.03762?x=1"], [], "1706.03762", [123]):
        with pytest.raises(ConnectorError) as exc_info:
            arxiv.normalize_paper_ids(invalid)
        assert exc_info.value.code == "CONNECTOR_INVALID_INPUT"
    with pytest.raises(ConnectorError):
        arxiv.normalize_paper_ids([f"1706.{index:05d}" for index in range(51)])


def test_arxiv_malformed_xml_and_invalid_entries_are_rejected() -> None:
    with pytest.raises(ConnectorError) as exc_info:
        arxiv.parse_feed("<feed><entry>")
    assert exc_info.value.code == "CONNECTOR_INVALID_XML"
    with pytest.raises(ConnectorError) as exc_info:
        arxiv.parse_feed("")
    assert exc_info.value.code == "CONNECTOR_INVALID_PAYLOAD"
    with pytest.raises(ConnectorError) as exc_info:
        arxiv.parse_feed("<not-a-feed/>")
    assert exc_info.value.code == "CONNECTOR_INVALID_PAYLOAD"

    feed = fixture_text("arxiv_feed.xml")
    unsafe_id = feed.replace(
        "http://arxiv.org/abs/1706.03762v7",
        "javascript:alert(1)",
        1,
    )
    with pytest.raises(ConnectorError) as exc_info:
        arxiv.parse_feed(unsafe_id)
    assert exc_info.value.code == "CONNECTOR_INVALID_URL"

    missing_title = feed.replace("<title>Attention Is All\n      You Need</title>", "", 1)
    with pytest.raises(ConnectorError) as exc_info:
        arxiv.parse_feed(missing_title)
    assert exc_info.value.code == "CONNECTOR_INVALID_PAYLOAD"

    bad_id = feed.replace("http://arxiv.org/abs/1706.03762v7", "http://arxiv.org/abs/not-an-id", 1)
    with pytest.raises(ConnectorError) as exc_info:
        arxiv.parse_feed(bad_id)
    assert exc_info.value.code == "CONNECTOR_INVALID_PAYLOAD"


async def test_arxiv_requests_use_allowed_host_and_query_parameters() -> None:
    seen: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return fixture_response("arxiv_feed.xml")

    async with mock_connector_http(handler) as (http, sleeps):
        fetched = await arxiv.fetch_papers(http, ["1706.03762v7"])
        searched = await arxiv.search_papers(http, "transformers", limit=1)

    assert len(fetched) == 2
    assert len(searched) == 1
    assert seen[0].url.host == "export.arxiv.org"
    assert seen[0].url.path == "/api/query"
    assert seen[0].url.params["id_list"] == "1706.03762v7"
    assert seen[0].url.params["max_results"] == "1"
    assert seen[0].headers["accept"] == "application/atom+xml"
    assert seen[1].url.params["search_query"] == "all:transformers"
    assert seen[1].url.params["start"] == "0"
    assert seen[1].url.params["max_results"] == "1"
    assert seen[1].url.params["sortBy"] == "relevance"
    assert seen[1].url.params["sortOrder"] == "descending"
    assert sleeps == []


def test_huggingface_model_fixture_is_normalized_with_provenance() -> None:
    raw = fixture_json("huggingface_model.json")
    record = huggingface.parse_resource(raw, "model")

    assert record.source is SourceName.HUGGINGFACE
    assert record.external_id == "model:example-lab/tiny-classifier"
    assert record.source_url == "https://huggingface.co/models/example-lab/tiny-classifier"
    assert record.title == "example-lab/tiny-classifier"
    assert record.summary == "A compact text classifier for classroom experiments."
    assert record.license == "apache-2.0"
    assert record.published_at == datetime(2024, 3, 1, 9, 0, tzinfo=UTC)
    assert record.source_created_at == record.published_at
    assert record.source_updated_at == datetime(2026, 2, 10, 8, 15, tzinfo=UTC)
    assert record.attribution["provider"] == "Hugging Face Hub API"
    assert record.attribution["resource_type"] == "model"
    assert record.attribution["downloads"] == 12000
    assert record.attribution["likes"] == 84
    assert record.attribution["pipeline_tag"] == "text-classification"
    assert record.raw_payload == raw


def test_huggingface_resource_types_have_distinct_urls_and_external_ids() -> None:
    payload = fixture_json("huggingface_model.json")
    dataset = huggingface.parse_resource(payload, "dataset")
    space = huggingface.parse_resource(payload, "space")
    assert dataset.external_id == "dataset:example-lab/tiny-classifier"
    assert dataset.source_url == "https://huggingface.co/datasets/example-lab/tiny-classifier"
    assert space.external_id == "space:example-lab/tiny-classifier"
    assert space.source_url == "https://huggingface.co/spaces/example-lab/tiny-classifier"
    assert huggingface.normalize_repo_id("bert-base-uncased") == "bert-base-uncased"
    assert huggingface.normalize_repo_id(" example-lab/tiny-classifier ") == (
        "example-lab/tiny-classifier"
    )
    for invalid in ("", "a/b/c", "../x", "org/..", "org/name?x", "http://x/y", 42):
        with pytest.raises(ConnectorError) as exc_info:
            huggingface.normalize_repo_id(invalid)
        assert exc_info.value.code == "CONNECTOR_INVALID_INPUT"
    with pytest.raises(ConnectorError) as exc_info:
        huggingface.normalize_resource_type("widget")
    assert exc_info.value.code == "CONNECTOR_INVALID_INPUT"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", None),
        ("id", ""),
        ("id", "org/../escape"),
        ("id", "a/b/c"),
        ("cardData", "not-an-object"),
        ("tags", "transformers"),
        ("tags", ["transformers", 1]),
        ("likes", -1),
        ("likes", True),
        ("private", "false"),
        ("createdAt", "not-a-date"),
        ("description", 5),
        ("cardData", {"license": 123}),
        ("cardData", {"short_description": 5}),
    ],
)
def test_huggingface_malformed_payloads_are_rejected(field: str, value: object) -> None:
    payload: dict[str, Any] = fixture_json("huggingface_model.json")
    if value is None:
        payload.pop(field)
    else:
        payload[field] = value
    with pytest.raises(ConnectorError):
        huggingface.parse_resource(payload, "model")


def test_huggingface_accepts_license_lists_and_multiple_search_items() -> None:
    payload = fixture_json("huggingface_model.json")
    payload["cardData"] = {"license": ["mit", "apache-2.0"]}
    assert huggingface.parse_resource(payload, "model").license == "mit, apache-2.0"
    assert (
        len(huggingface.parse_resource_search(fixture_json("huggingface_search.json"), "model"))
        == 1
    )
    assert huggingface.parse_resource_search([], "model") == []
    with pytest.raises(ConnectorError) as exc_info:
        huggingface.parse_resource_search({"items": []}, "model")
    assert exc_info.value.code == "CONNECTOR_INVALID_PAYLOAD"


async def test_huggingface_requests_use_api_hosts_search_params_and_token() -> None:
    seen: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/tiny-classifier"):
            return fixture_response("huggingface_model.json")
        return fixture_response("huggingface_search.json")

    async with mock_connector_http(handler) as (http, sleeps):
        record = await huggingface.fetch_resource(
            http,
            "model",
            "example-lab/tiny-classifier",
            token="hf_test_token",
        )
        results = await huggingface.search_resources(
            http,
            "model",
            "tiny   classifier",
            limit=2,
            token="hf_test_token",
        )

    assert record.external_id == "model:example-lab/tiny-classifier"
    assert len(results) == 1
    assert seen[0].url == "https://huggingface.co/api/models/example-lab/tiny-classifier"
    assert seen[0].headers["authorization"] == "Bearer hf_test_token"
    assert seen[1].url.path == "/api/models"
    assert seen[1].url.params["search"] == "tiny classifier"
    assert seen[1].url.params["limit"] == "2"
    assert sleeps == []
