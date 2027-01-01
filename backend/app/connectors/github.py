"""GitHub REST connector: repository metadata fetching and normalization."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Literal
from urllib.parse import quote

from app.connectors.base import (
    MAX_LANGUAGE_LENGTH,
    MAX_LICENSE_LENGTH,
    MAX_TITLE_LENGTH,
    ConnectorHttpClient,
    NormalizedSourceRecord,
    as_list,
    as_mapping,
    clip_text,
    input_error,
    normalize_search_query,
    optional_text,
    parse_optional_count,
    parse_optional_datetime,
    payload_error,
    required_text,
    validate_http_url,
    validate_limit,
)
from app.models.enums import SourceName

API_BASE = "https://api.github.com"
SOURCE_HOSTS = frozenset({"github.com", "www.github.com"})

_REPOSITORY_REF_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")

_NON_PROJECT_TOPICS = frozenset(
    {
        "awesome",
        "awesome-list",
        "cheatsheet",
        "cheat-sheet",
        "course",
        "courses",
        "interview",
        "interview-prep",
        "interview-preparation",
        "interview-questions",
        "lab-programs",
        "learning",
        "learning-path",
        "learning-resources",
        "lecture-notes",
        "notes",
        "personal-portfolio",
        "portfolio",
        "profile",
        "profile-readme",
        "reading-list",
        "resources",
        "roadmap",
        "self-study",
        "study-guide",
        "tutorial",
        "tutorials",
        "workshop",
    }
)

_COLLECTION_NAME_RE = re.compile(
    r"(^|[-_./\s])(mini[-_\s]?projects?|projects|examples?|exercises?|solutions?|collections?)($)",
    re.I,
)

_COLLECTION_TEXT_RE = re.compile(
    r"\b("
    r"repository\s+(?:for|of)\s+projects?|"
    r"consists?\s+of\s+all\s+my\s+[\w\s]*projects?|"
    r"some\s+[\w\s]+\s+projects?\s+written|"
    r"collection\s+of\s+[\w\s]*projects?|"
    r"all\s+my\s+[\w\s]*projects?|"
    r"case\s+studies\s+and\s+projects"
    r")\b",
    re.I,
)

_BOOK_PUBLISHER_OWNERS = frozenset(
    {
        "packtpublishing",
        "oreillymedia",
        "manning-publications",
        "apress",
        "wiley",
        "devtown-india",
    }
)

_NON_PROJECT_NAME_RE = re.compile(
    r"(^|[-_./\s])("
    r"awesome|roadmap|roadmaps|learning[-_\s]?path|self[-_\s]?study|study[-_\s]?guide|"
    r"cheat[-_\s]?sheet|interview[-_\s]?(prep|questions)|lab[-_\s]?programs?|"
    r"workshop[-_\s]?archive|lecture[-_\s]?notes?|course[-_\s]?notes?|syllabus|"
    r"homework|assignments?|100[-_\s]?days[-_\s]?of|free[-_\s]?programming[-_\s]?books|"
    r"mini[-_\s]?projects?|portfolio|tutorials?|pgp[-_\s]?aiml|bootcamp|"
    r"resources?|course|courses|coursera|specialization|notes|book|edition|"
    r"exercises?|solutions?|notebooks?|examples?|in[-_\s]?action|handson|hands[-_\s]?on|"
    r"basics|algorithms?|from[-_\s]?scratch|implementations?|"
    r"guide|cookbook|code[-_\s]?of[-_\s]?learn"
    r")($|[-_./\s])",
    re.I,
)

_NON_PROJECT_TEXT_RE = re.compile(
    r"(?:\b("
    r"roadmap|learning\s+path|self[\s-]+study(?:ing)?|study\s+guide|"
    r"awesome\s+list|curated\s+list|list\s+of\s+(?:mostly\s+)?free|"
    r"free\s+resources?|collection\s+of\s+(?:free\s+)?resources?|"
    r"lab\s+programs?|course\s+notes?|lecture\s+notes?|notes\s+about\s+courses?|"
    r"solutions?\s+and\s+notes?|specialization\s+by|coursera|udemy|edx|pluralsight|udacity|"
    r"starter\s+files?\s+for|projects?\s+and\s+exercises?|nd\s+program|"
    r"a\s+list\s+of\s+popular|list\s+of\s+(?:popular\s+)?github\s+projects?|"
    r"source\s+code\s+for\s+the\s+book|book\s+code\s+repository|textbook|cookbook|"
    r"machine\s+learning\s+course|deep\s+learning\s+tutorial|"
    r"examples?\s+and\s+tutorials?|tutorial[\s-]+style\s+notebooks?|"
    r"python\s+examples?\s+of\s+popular|python\s+notebooks?\s+with|"
    r"python\s+code\s+for\s+common|plain\s+python\s+implementations?\s+of\s+basic|"
    r"master\s+the\s+essential\s+skills|hand[\s-]*on\s+project|"
    r"syllabus|interview\s+(?:prep|preparation|questions)|cheat\s*sheet|"
    r"personal\s+learning|contains?\s+learnings?|learnings?\s+about|"
    r"educational\s+workshops?|workshop\s+archive|"
    r"developer\s+portfolio|personal\s+portfolio|proficient\s+in|"
    r"case\s+studies\s+and\s+projects|study\s+materials?|"
    r"complete\s+guide\s+to\s+learn|step[\s-]+by[\s-]+step\s+guide\s+to\s+learn|"
    r"tutorials?"
    r")\b|\u5165\u95e8\u6559\u7a0b|\u5b9e\u6218|\u673a\u5668\u5b66\u4e60\u7b97\u6cd5)",
    re.I,
)

_GITHUB_EXCLUSION_QUALIFIERS = (
    "-roadmap",
    "-awesome",
    "-course",
    "-tutorial",
    "-book",
    "-notes",
    "-coursera",
    "-cheatsheet",
    "-bootcamp",
)

_GITHUB_QUERY_FILLER_WORDS = frozenset(
    {
        "a",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "based",
        "be",
        "beginner",
        "best",
        "build",
        "can",
        "class",
        "cool",
        "course",
        "create",
        "cse",
        "do",
        "ece",
        "engineering",
        "final",
        "find",
        "first",
        "for",
        "fourth",
        "from",
        "good",
        "great",
        "have",
        "help",
        "how",
        "i",
        "idea",
        "ideas",
        "in",
        "interesting",
        "intermediate",
        "into",
        "is",
        "it",
        "just",
        "like",
        "looking",
        "make",
        "me",
        "my",
        "need",
        "new",
        "of",
        "on",
        "or",
        "our",
        "please",
        "project",
        "projects",
        "related",
        "second",
        "sem",
        "semester",
        "show",
        "simple",
        "some",
        "something",
        "student",
        "students",
        "study",
        "subject",
        "suggest",
        "that",
        "the",
        "third",
        "this",
        "to",
        "topic",
        "topics",
        "unique",
        "uniques",
        "using",
        "want",
        "which",
        "with",
        "would",
        "year",
    }
)

_GITHUB_TERM_EXPANSIONS: dict[str, str] = {
    "ai": "artificial intelligence",
    "ml": "machine learning",
    "aiml": "machine learning",
    "dl": "deep learning",
    "nlp": "natural language processing",
    "cv": "computer vision",
    "mahine": "machine",
}


GitHubRepoKind = Literal["project", "collection", "learning_resource", "excluded"]


def classify_github_repo(
    *,
    title: str,
    summary: str | None = None,
    description: str | None = None,
    owner_login: str | None = None,
    topics: tuple[str, ...] | list[str] = (),
    archived: bool | None = None,
    stars_count: int | None = None,
) -> GitHubRepoKind:
    """Classify a GitHub repository into a buildable project vs related/excluded item."""
    if archived is True:
        return "excluded"

    repo_name = title.strip()
    owner = (owner_login or "").strip()
    if "/" in title:
        split_owner, split_repo = title.split("/", 1)
        if not owner:
            owner = split_owner.strip()
        repo_name = split_repo.strip()

    # Profile README repos (e.g. username/username) are personal bios, not projects.
    if owner and repo_name and owner.casefold() == repo_name.casefold():
        return "excluded"

    text_summary = (summary or "").strip()
    text_description = (description or "").strip()
    if not text_summary and not text_description:
        if stars_count is None or stars_count == 0:
            return "excluded"
        return "learning_resource"

    combined_text = f"{text_summary} {text_description}".strip()
    if _COLLECTION_NAME_RE.search(repo_name) or (
        combined_text and _COLLECTION_TEXT_RE.search(combined_text)
    ):
        return "collection"

    topic_set = {topic.strip().casefold() for topic in topics if isinstance(topic, str)}
    if (
        (owner and owner.casefold() in _BOOK_PUBLISHER_OWNERS)
        or _NON_PROJECT_NAME_RE.search(repo_name)
        or (topic_set & _NON_PROJECT_TOPICS)
        or (combined_text and _NON_PROJECT_TEXT_RE.search(combined_text))
    ):
        return "learning_resource"

    return "project"


def is_non_project_github_repo(
    *,
    title: str,
    summary: str | None = None,
    description: str | None = None,
    owner_login: str | None = None,
    topics: tuple[str, ...] | list[str] = (),
    archived: bool | None = None,
    stars_count: int | None = None,
) -> bool:
    """Return True when a GitHub repo looks like a roadmap, list, course, or profile README."""
    return (
        classify_github_repo(
            title=title,
            summary=summary,
            description=description,
            owner_login=owner_login,
            topics=topics,
            archived=archived,
            stars_count=stars_count,
        )
        != "project"
    )


def is_non_project_record(record: NormalizedSourceRecord) -> bool:
    """Check whether a normalized GitHub record is non-project learning/profile content."""
    if record.source is not SourceName.GITHUB:
        return False
    attribution = record.attribution or {}
    owner_login = attribution.get("owner_login")
    topics = attribution.get("topics")
    archived = attribution.get("archived")
    return is_non_project_github_repo(
        title=record.title,
        summary=record.summary,
        description=record.description,
        owner_login=owner_login if isinstance(owner_login, str) else None,
        topics=topics if isinstance(topics, list) else (),
        archived=archived if isinstance(archived, bool) else None,
        stars_count=record.stars_count,
    )


def build_github_project_query(query: str, *, min_stars: int = 15) -> str:
    """Turn conversational or noisy queries into a focused real-project GitHub search query."""
    cleaned = query.replace("/", " ").replace("-", " ")
    raw_tokens = re.findall(r"[A-Za-z0-9+#.]{2,}", cleaned.casefold())

    expanded: list[str] = []
    seen: set[str] = set()
    for token in raw_tokens:
        if token in _GITHUB_QUERY_FILLER_WORDS:
            continue
        mapped = _GITHUB_TERM_EXPANSIONS.get(token, token)
        for part in mapped.split():
            if part in _GITHUB_QUERY_FILLER_WORDS or part in seen:
                continue
            seen.add(part)
            expanded.append(part)

    # Collapse huge keyword lists so GitHub's implicit AND doesn't starve real projects.
    has_ml = "machine" in seen and "learning" in seen
    has_ai = "artificial" in seen and "intelligence" in seen
    core_parts: list[str] = []
    if has_ml and has_ai:
        core_parts.append('("machine learning" OR "artificial intelligence")')
        extra = [
            tok
            for tok in expanded
            if tok not in {"machine", "learning", "artificial", "intelligence"}
        ][:2]
        core_parts.extend(extra)
    else:
        core_parts = expanded[:4]

    if not core_parts:
        core_parts = raw_tokens[:3] or [normalize_search_query(query)]

    # GitHub Search API caps total query terms; keep exclusions compact and targeted.
    qualifiers = ["archived:false", "fork:false", *_GITHUB_EXCLUSION_QUALIFIERS]
    if min_stars > 0:
        qualifiers.append(f"stars:>={min_stars}")
    return f"{' '.join(core_parts)} {' '.join(qualifiers)}"


def normalize_repository_ref(owner: object, repo: object) -> tuple[str, str]:
    if not isinstance(owner, str) or not isinstance(repo, str):
        raise input_error("GitHub owner and repository must be strings.")
    clean_owner = owner.strip()
    clean_repo = repo.strip()
    for label, value in (("owner", clean_owner), ("repository", clean_repo)):
        if (
            not value
            or value in {".", ".."}
            or ".." in value
            or not _REPOSITORY_REF_PATTERN.fullmatch(value)
        ):
            raise input_error(f"Invalid GitHub {label}.")
    return clean_owner, clean_repo


def _request_headers(token: str | None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _parse_topics(payload: Mapping[str, Any]) -> list[str]:
    raw_topics = payload.get("topics")
    if raw_topics is None:
        return []
    if not isinstance(raw_topics, list):
        raise payload_error("Field 'topics' must be an array of strings.")
    topics: list[str] = []
    for item in raw_topics:
        if not isinstance(item, str):
            raise payload_error("Field 'topics' must contain only strings.")
        cleaned = item.strip()
        if cleaned:
            topics.append(cleaned)
    return topics


def _parse_license(payload: Mapping[str, Any]) -> str | None:
    raw_license = payload.get("license")
    if raw_license is None:
        return None
    if not isinstance(raw_license, Mapping):
        raise payload_error("Field 'license' must be an object or null.")
    spdx_id = raw_license.get("spdx_id")
    name = raw_license.get("name")
    if spdx_id is not None and not isinstance(spdx_id, str):
        raise payload_error("Field 'license.spdx_id' must be a string or null.")
    if name is not None and not isinstance(name, str):
        raise payload_error("Field 'license.name' must be a string or null.")
    chosen: str | None = None
    if isinstance(spdx_id, str) and spdx_id.strip() and spdx_id.strip().upper() != "NOASSERTION":
        chosen = spdx_id
    elif isinstance(name, str) and name.strip():
        chosen = name
    if chosen is None:
        return None
    return clip_text(" ".join(chosen.split()), MAX_LICENSE_LENGTH)


def _parse_owner_login(payload: Mapping[str, Any]) -> str | None:
    raw_owner = payload.get("owner")
    if raw_owner is None:
        return None
    if not isinstance(raw_owner, Mapping):
        raise payload_error("Field 'owner' must be an object or null.")
    login = raw_owner.get("login")
    if login is None:
        return None
    if not isinstance(login, str):
        raise payload_error("Field 'owner.login' must be a string or null.")
    cleaned = login.strip()
    return cleaned or None


def parse_repository(payload: object) -> NormalizedSourceRecord:
    data = as_mapping(payload, context="GitHub repository payload")
    repo_id = data.get("id")
    if isinstance(repo_id, bool) or not isinstance(repo_id, int) or repo_id <= 0:
        raise payload_error("GitHub repository payload is missing a positive integer 'id'.")
    full_name = required_text(data, "full_name", max_length=255)
    source_url = validate_http_url(
        data.get("html_url"),
        field_name="GitHub html_url",
        allowed_hosts=SOURCE_HOSTS,
    )
    description = optional_text(data, "description")
    language = optional_text(data, "language", max_length=MAX_LANGUAGE_LENGTH)
    license_name = _parse_license(data)
    stars_count = parse_optional_count(data, "stargazers_count")
    forks_count = parse_optional_count(data, "forks_count")
    created_at = parse_optional_datetime(data, "created_at")
    updated_at = parse_optional_datetime(data, "updated_at")
    owner_login = _parse_owner_login(data)
    default_branch = optional_text(data, "default_branch", max_length=255)
    archived = data.get("archived")
    if archived is not None and not isinstance(archived, bool):
        raise payload_error("Field 'archived' must be a boolean or null.")
    topics = _parse_topics(data)

    attribution: dict[str, Any] = {
        "provider": "GitHub REST API",
        "repository": full_name,
        "html_url": source_url,
        "owner_login": owner_login,
        "default_branch": default_branch,
        "archived": archived,
        "topics": topics,
    }
    return NormalizedSourceRecord(
        source=SourceName.GITHUB,
        external_id=str(repo_id),
        source_url=source_url,
        title=clip_text(full_name, MAX_TITLE_LENGTH),
        summary=description,
        primary_language=language,
        license=license_name,
        stars_count=stars_count,
        forks_count=forks_count,
        source_created_at=created_at,
        source_updated_at=updated_at,
        attribution=attribution,
        raw_payload=dict(data),
    )


def parse_repository_search(payload: object) -> list[NormalizedSourceRecord]:
    data = as_mapping(payload, context="GitHub search payload")
    items = as_list(data.get("items"), context="GitHub search 'items'")
    return [parse_repository(item) for item in items]


async def request_repository(
    http: ConnectorHttpClient,
    owner: str,
    repo: str,
    *,
    token: str | None = None,
) -> dict[str, Any]:
    clean_owner, clean_repo = normalize_repository_ref(owner, repo)
    url = f"{API_BASE}/repos/{quote(clean_owner, safe='')}/{quote(clean_repo, safe='')}"
    return await http.get_json(url, headers=_request_headers(token))


async def fetch_repository(
    http: ConnectorHttpClient,
    owner: str,
    repo: str,
    *,
    token: str | None = None,
) -> NormalizedSourceRecord:
    return parse_repository(await request_repository(http, owner, repo, token=token))


async def request_repository_search(
    http: ConnectorHttpClient,
    query: str,
    *,
    limit: int = 10,
    token: str | None = None,
    project_only: bool = False,
    min_stars: int = 15,
) -> dict[str, Any]:
    normalized_query = (
        build_github_project_query(query, min_stars=min_stars)
        if project_only
        else normalize_search_query(query)
    )
    clean_limit = validate_limit(limit)
    return await http.get_json(
        f"{API_BASE}/search/repositories",
        params={"q": normalized_query, "per_page": clean_limit},
        headers=_request_headers(token),
    )


async def search_repositories(
    http: ConnectorHttpClient,
    query: str,
    *,
    limit: int = 10,
    token: str | None = None,
) -> list[NormalizedSourceRecord]:
    clean_limit = validate_limit(limit)
    payload = await request_repository_search(http, query, limit=clean_limit, token=token)
    return parse_repository_search(payload)[:clean_limit]
