"""GitHub REST connector: repository metadata fetching and normalization."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any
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
) -> dict[str, Any]:
    normalized_query = normalize_search_query(query)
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
