"""Hugging Face Hub connector: model, dataset, and space normalization."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Literal
from urllib.parse import quote

from app.connectors.base import (
    MAX_LICENSE_LENGTH,
    MAX_TITLE_LENGTH,
    ConnectorError,
    ConnectorHttpClient,
    NormalizedSourceRecord,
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

API_BASE = "https://huggingface.co"
SOURCE_HOSTS = frozenset({"huggingface.co", "www.huggingface.co"})

ResourceType = Literal["model", "dataset", "space"]
_RESOURCE_PLURAL: dict[ResourceType, str] = {
    "model": "models",
    "dataset": "datasets",
    "space": "spaces",
}
_REPO_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")


def normalize_resource_type(value: object) -> ResourceType:
    if not isinstance(value, str):
        raise input_error("Hugging Face resource must be model, dataset, or space.")
    normalized = value.strip().lower()
    if normalized == "model":
        return "model"
    if normalized == "dataset":
        return "dataset"
    if normalized == "space":
        return "space"
    raise input_error("Hugging Face resource must be model, dataset, or space.")


def resource_plural(resource_type: object) -> str:
    return _RESOURCE_PLURAL[normalize_resource_type(resource_type)]


def normalize_repo_id(value: object) -> str:
    if not isinstance(value, str):
        raise input_error("Hugging Face repository ID must be a string.")
    repo_id = value.strip().strip("/")
    if not repo_id or len(repo_id) > 200 or "//" in repo_id:
        raise input_error("Invalid Hugging Face repository ID.")
    segments = repo_id.split("/")
    if len(segments) > 2 or any(
        not segment
        or segment in {".", ".."}
        or ".." in segment
        or not _REPO_SEGMENT.fullmatch(segment)
        for segment in segments
    ):
        raise input_error("Invalid Hugging Face repository ID.")
    return repo_id


def _request_headers(token: str | None) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _parse_license(data: Mapping[str, Any], card_data: Mapping[str, Any]) -> str | None:
    for source, key in ((data, "license"), (card_data, "license")):
        raw = source.get(key)
        if raw is None:
            continue
        if isinstance(raw, str):
            cleaned = " ".join(raw.split())
            if cleaned:
                return clip_text(cleaned, MAX_LICENSE_LENGTH)
            continue
        if isinstance(raw, list):
            values: list[str] = []
            for item in raw:
                if not isinstance(item, str):
                    raise payload_error(f"Field '{key}' must contain only strings.")
                cleaned_item = " ".join(item.split())
                if cleaned_item:
                    values.append(cleaned_item)
            if values:
                return clip_text(", ".join(values), MAX_LICENSE_LENGTH)
            continue
        raise payload_error(f"Field '{key}' must be a string or array of strings.")
    return None


def _parse_tags(data: Mapping[str, Any]) -> list[str]:
    raw_tags = data.get("tags")
    if raw_tags is None:
        return []
    if not isinstance(raw_tags, list):
        raise payload_error("Field 'tags' must be an array of strings.")
    tags: list[str] = []
    for item in raw_tags:
        if not isinstance(item, str):
            raise payload_error("Field 'tags' must contain only strings.")
        cleaned = item.strip()
        if cleaned:
            tags.append(cleaned)
    return tags


def _parse_optional_bool(data: Mapping[str, Any], key: str) -> bool | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, bool):
        raise payload_error(f"Field '{key}' must be a boolean or null.")
    return value


def _parse_summary(data: Mapping[str, Any], card_data: Mapping[str, Any]) -> str | None:
    top_description = optional_text(data, "description")
    if top_description is not None:
        return top_description
    for key in ("short_description", "description"):
        raw = card_data.get(key)
        if raw is None:
            continue
        if not isinstance(raw, str):
            raise payload_error(f"Field 'cardData.{key}' must be a string or null.")
        cleaned = raw.strip()
        if cleaned:
            return cleaned
    return None


def parse_resource(payload: object, resource_type: object) -> NormalizedSourceRecord:
    typed_resource = normalize_resource_type(resource_type)
    data = as_mapping(payload, context="Hugging Face resource payload")
    raw_repo_id = required_text(data, "id", max_length=200)
    try:
        repo_id = normalize_repo_id(raw_repo_id)
    except ConnectorError as exc:
        raise payload_error("Hugging Face payload has an invalid 'id'.") from exc
    plural = _RESOURCE_PLURAL[typed_resource]
    source_url = validate_http_url(
        f"{API_BASE}/{plural}/{quote(repo_id, safe='/')}",
        field_name="Hugging Face source_url",
        allowed_hosts=SOURCE_HOSTS,
    )

    raw_card = data.get("cardData")
    if raw_card is not None and not isinstance(raw_card, Mapping):
        raise payload_error("Field 'cardData' must be an object or null.")
    card_data: Mapping[str, Any] = raw_card if isinstance(raw_card, Mapping) else {}

    license_name = _parse_license(data, card_data)
    author = optional_text(data, "author", max_length=200)
    pipeline_tag = optional_text(data, "pipeline_tag", max_length=120)
    library_name = optional_text(data, "library_name", max_length=120)
    tags = _parse_tags(data)
    likes = parse_optional_count(data, "likes")
    downloads = parse_optional_count(data, "downloads")
    created_at = parse_optional_datetime(data, "createdAt")
    updated_at = parse_optional_datetime(data, "lastModified")
    gated = _parse_optional_bool(data, "gated")
    private = _parse_optional_bool(data, "private")

    external_id = f"{typed_resource}:{repo_id}"
    attribution: dict[str, Any] = {
        "provider": "Hugging Face Hub API",
        "resource_type": typed_resource,
        "repo_id": repo_id,
        "url": source_url,
        "author": author,
        "pipeline_tag": pipeline_tag,
        "library_name": library_name,
        "tags": tags,
        "likes": likes,
        "downloads": downloads,
        "gated": gated,
        "private": private,
    }
    return NormalizedSourceRecord(
        source=SourceName.HUGGINGFACE,
        external_id=external_id,
        source_url=source_url,
        title=clip_text(repo_id, MAX_TITLE_LENGTH),
        summary=_parse_summary(data, card_data),
        license=license_name,
        source_created_at=created_at,
        source_updated_at=updated_at,
        published_at=created_at,
        attribution=attribution,
        raw_payload=dict(data),
    )


def parse_resource_search(payload: object, resource_type: object) -> list[NormalizedSourceRecord]:
    typed_resource = normalize_resource_type(resource_type)
    if not isinstance(payload, list):
        raise payload_error("Hugging Face search response must be a JSON array.")
    return [parse_resource(item, typed_resource) for item in payload]


async def request_resource(
    http: ConnectorHttpClient,
    resource_type: object,
    repo_id: object,
    *,
    token: str | None = None,
) -> dict[str, Any]:
    typed_resource = normalize_resource_type(resource_type)
    clean_repo_id = normalize_repo_id(repo_id)
    plural = _RESOURCE_PLURAL[typed_resource]
    url = f"{API_BASE}/api/{plural}/{quote(clean_repo_id, safe='/')}"
    return await http.get_json(url, headers=_request_headers(token))


async def fetch_resource(
    http: ConnectorHttpClient,
    resource_type: object,
    repo_id: object,
    *,
    token: str | None = None,
) -> NormalizedSourceRecord:
    typed_resource = normalize_resource_type(resource_type)
    return parse_resource(
        await request_resource(http, typed_resource, repo_id, token=token),
        typed_resource,
    )


async def request_search(
    http: ConnectorHttpClient,
    resource_type: object,
    query: object,
    *,
    limit: int = 10,
    token: str | None = None,
) -> list[object]:
    typed_resource = normalize_resource_type(resource_type)
    normalized_query = normalize_search_query(query)
    clean_limit = validate_limit(limit)
    plural = _RESOURCE_PLURAL[typed_resource]
    return await http.get_json_list(
        f"{API_BASE}/api/{plural}",
        params={"search": normalized_query, "limit": clean_limit},
        headers=_request_headers(token),
    )


async def search_resources(
    http: ConnectorHttpClient,
    resource_type: object,
    query: object,
    *,
    limit: int = 10,
    token: str | None = None,
) -> list[NormalizedSourceRecord]:
    typed_resource = normalize_resource_type(resource_type)
    clean_limit = validate_limit(limit)
    payload = await request_search(
        http,
        typed_resource,
        query,
        limit=clean_limit,
        token=token,
    )
    records = parse_resource_search(payload, typed_resource)
    return records[:clean_limit]
