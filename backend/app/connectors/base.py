"""Shared connector contracts, validation helpers, and bounded HTTP transport."""

from __future__ import annotations

import asyncio
import email.utils
import json
import math
import time
from collections.abc import Awaitable, Callable, Collection, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Self
from urllib.parse import urlsplit

import httpx

from app.core.config import Settings
from app.models.enums import SourceName

USER_AGENT = "ProjectScout/0.1 (academic project discovery)"
ALLOWED_API_HOSTS: frozenset[str] = frozenset(
    {"api.github.com", "export.arxiv.org", "huggingface.co"}
)
RETRYABLE_SERVER_STATUS_CODES: frozenset[int] = frozenset({500, 502, 503, 504})
MAX_TITLE_LENGTH = 300
MAX_EXTERNAL_ID_LENGTH = 255
MAX_SOURCE_URL_LENGTH = 1000
MAX_LANGUAGE_LENGTH = 64
MAX_LICENSE_LENGTH = 120

SleepFunc = Callable[[float], Awaitable[None]]


class ConnectorError(Exception):
    """Expected connector failure with a stable code and retry classification."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


def input_error(message: str) -> ConnectorError:
    return ConnectorError("CONNECTOR_INVALID_INPUT", message)


def payload_error(message: str) -> ConnectorError:
    return ConnectorError("CONNECTOR_INVALID_PAYLOAD", message)


def url_error(message: str) -> ConnectorError:
    return ConnectorError("CONNECTOR_INVALID_URL", message)


def as_mapping(value: object, *, context: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise payload_error(f"{context} must be a JSON object.")
    return value


def as_list(value: object, *, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise payload_error(f"{context} must be a JSON array.")
    return value


def clean_text(value: str, *, collapse: bool = False) -> str:
    if collapse:
        return " ".join(value.split())
    return value.strip()


def clip_text(text: str, max_length: int) -> str:
    if len(text) <= max_length:
        return text
    return text[:max_length].rstrip()


def optional_text(
    payload: Mapping[str, Any],
    key: str,
    *,
    max_length: int | None = None,
    collapse: bool = False,
) -> str | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise payload_error(f"Field '{key}' must be a string.")
    text = clean_text(value, collapse=collapse)
    if not text:
        return None
    if max_length is not None:
        text = clip_text(text, max_length)
    return text


def required_text(
    payload: Mapping[str, Any],
    key: str,
    *,
    max_length: int | None = None,
    collapse: bool = False,
) -> str:
    text = optional_text(payload, key, max_length=max_length, collapse=collapse)
    if text is None:
        raise payload_error(f"Field '{key}' is required and must be non-empty.")
    return text


def parse_optional_count(payload: Mapping[str, Any], key: str) -> int | None:
    value = payload.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise payload_error(f"Field '{key}' must be a non-negative integer.")
    if value < 0:
        raise payload_error(f"Field '{key}' must be a non-negative integer.")
    return value


def parse_datetime_value(value: object, *, context: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise payload_error(f"{context} must be an ISO-8601 timestamp.")
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise payload_error(f"{context} must be an ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def parse_optional_datetime(payload: Mapping[str, Any], key: str) -> datetime | None:
    value = payload.get(key)
    if value is None:
        return None
    return parse_datetime_value(value, context=f"Field '{key}'")


def validate_http_url(
    value: object,
    *,
    field_name: str,
    allowed_hosts: Collection[str] | None = None,
    max_length: int = MAX_SOURCE_URL_LENGTH,
    require_https: bool = False,
) -> str:
    if not isinstance(value, str):
        raise url_error(f"{field_name} must be a URL string.")
    candidate = value.strip()
    if not candidate or len(candidate) > max_length:
        raise url_error(f"{field_name} is empty or exceeds {max_length} characters.")
    if any(char.isspace() or ord(char) < 32 for char in candidate):
        raise url_error(f"{field_name} contains invalid characters.")
    try:
        parts = urlsplit(candidate)
        port = parts.port
    except ValueError as exc:
        raise url_error(f"{field_name} is not a valid URL.") from exc
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"}:
        raise url_error(f"{field_name} must use http or https.")
    if require_https and scheme != "https":
        raise url_error(f"{field_name} must use https.")
    if parts.username is not None or parts.password is not None:
        raise url_error(f"{field_name} must not include credentials.")
    host = (parts.hostname or "").lower()
    if not host:
        raise url_error(f"{field_name} is missing a host.")
    if port is not None and port not in {80, 443}:
        raise url_error(f"{field_name} uses a disallowed port.")
    if allowed_hosts is not None:
        allowed = {allowed_host.lower() for allowed_host in allowed_hosts}
        if host not in allowed:
            raise url_error(f"{field_name} host is not allowlisted.")
    return candidate


def normalize_search_query(value: object, *, max_length: int = 200) -> str:
    if not isinstance(value, str):
        raise input_error("Search query must be a string.")
    normalized = " ".join(value.split())
    if any(ord(char) < 32 or ord(char) == 127 for char in normalized):
        raise input_error("Search query contains invalid control characters.")
    if not normalized:
        raise input_error("Search query must not be empty.")
    if len(normalized) > max_length:
        raise input_error(f"Search query must be at most {max_length} characters.")
    return normalized


def validate_limit(value: object, *, max_limit: int = 50) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise input_error(f"limit must be an integer between 1 and {max_limit}.")
    if value < 1 or value > max_limit:
        raise input_error(f"limit must be an integer between 1 and {max_limit}.")
    return value


@dataclass(frozen=True, slots=True)
class NormalizedSourceRecord:
    """Validated source record ready for provenance-preserving ingestion."""

    source: SourceName
    external_id: str
    source_url: str
    title: str
    summary: str | None = None
    description: str | None = None
    primary_language: str | None = None
    license: str | None = None
    stars_count: int | None = None
    forks_count: int | None = None
    source_created_at: datetime | None = None
    source_updated_at: datetime | None = None
    published_at: datetime | None = None
    attribution: dict[str, Any] = field(default_factory=dict)
    raw_payload: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.source, SourceName):
            raise payload_error("Source must be a known SourceName value.")
        if not isinstance(self.external_id, str) or not self.external_id.strip():
            raise payload_error("external_id must be a non-empty string.")
        if len(self.external_id) > MAX_EXTERNAL_ID_LENGTH:
            raise payload_error("external_id exceeds the maximum length.")
        validate_http_url(self.source_url, field_name="source_url")
        if not isinstance(self.title, str) or not self.title.strip():
            raise payload_error("title must be a non-empty string.")
        if len(self.title) > MAX_TITLE_LENGTH:
            raise payload_error("title exceeds the maximum length.")
        for field_name in ("summary", "description", "primary_language", "license"):
            text_value = getattr(self, field_name)
            if text_value is not None and not isinstance(text_value, str):
                raise payload_error(f"{field_name} must be a string or null.")
        if self.primary_language is not None and len(self.primary_language) > MAX_LANGUAGE_LENGTH:
            raise payload_error("primary_language exceeds the maximum length.")
        if self.license is not None and len(self.license) > MAX_LICENSE_LENGTH:
            raise payload_error("license exceeds the maximum length.")
        for field_name in ("stars_count", "forks_count"):
            count = getattr(self, field_name)
            if count is None:
                continue
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise payload_error(f"{field_name} must be a non-negative integer or null.")
        for field_name in ("source_created_at", "source_updated_at", "published_at"):
            timestamp = getattr(self, field_name)
            if timestamp is None:
                continue
            if not isinstance(timestamp, datetime) or timestamp.tzinfo is None:
                raise payload_error(f"{field_name} must be a timezone-aware datetime or null.")
        for field_name in ("attribution", "raw_payload"):
            mapping = getattr(self, field_name)
            if not isinstance(mapping, dict):
                raise payload_error(f"{field_name} must be a JSON object.")
            try:
                json.dumps(mapping, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise payload_error(f"{field_name} must be JSON-serializable.") from exc


def _parse_retry_after(value: str | None) -> int | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if text.isdigit():
        return max(0, int(text))
    try:
        parsed = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return max(0, math.ceil((parsed - datetime.now(UTC)).total_seconds()))


def _classify_rate_limit(response: httpx.Response) -> tuple[bool, int | None]:
    retry_after = _parse_retry_after(response.headers.get("retry-after"))
    reset_seconds: int | None = None
    reset_header = response.headers.get("x-ratelimit-reset")
    if reset_header is not None and reset_header.strip().isdigit():
        reset_seconds = max(1, int(reset_header) - int(time.time()))
    remaining = response.headers.get("x-ratelimit-remaining")
    if response.status_code == 429:
        return True, retry_after if retry_after is not None else reset_seconds
    if response.status_code == 403 and (
        remaining == "0" or retry_after is not None or reset_seconds is not None
    ):
        return True, retry_after if retry_after is not None else reset_seconds
    return False, None


class ConnectorHttpClient:
    """Timeout-, retry-, and size-bounded HTTP client restricted to source API hosts."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        timeout_seconds: float,
        max_retries: int,
        backoff_base_seconds: float,
        max_backoff_seconds: float,
        max_response_bytes: int,
        sleep: SleepFunc = asyncio.sleep,
    ) -> None:
        self._client = client
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._backoff_base_seconds = backoff_base_seconds
        self._max_backoff_seconds = max_backoff_seconds
        self._max_response_bytes = max_response_bytes
        self._sleep = sleep

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        client: httpx.AsyncClient | None = None,
        sleep: SleepFunc = asyncio.sleep,
    ) -> Self:
        if client is None:
            client = httpx.AsyncClient(
                timeout=httpx.Timeout(settings.connector_http_timeout_seconds),
                follow_redirects=False,
                headers={"User-Agent": USER_AGENT},
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            )
        return cls(
            client,
            timeout_seconds=settings.connector_http_timeout_seconds,
            max_retries=settings.connector_http_max_retries,
            backoff_base_seconds=settings.connector_http_backoff_base_seconds,
            max_backoff_seconds=settings.connector_http_max_backoff_seconds,
            max_response_bytes=settings.connector_http_max_response_bytes,
            sleep=sleep,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    def _backoff_delay(self, attempt: int) -> float:
        delay = self._backoff_base_seconds * (2**attempt)
        return min(delay, self._max_backoff_seconds)

    def _retry_delay(self, attempt: int, retry_after: int | None) -> float:
        delay = max(self._backoff_delay(attempt), float(retry_after or 0))
        return max(0.0, min(delay, self._max_backoff_seconds))

    def _check_size(self, response: httpx.Response) -> None:
        content_length = response.headers.get("content-length")
        if (
            content_length is not None
            and content_length.strip().isdigit()
            and int(content_length) > self._max_response_bytes
        ):
            raise ConnectorError(
                "CONNECTOR_RESPONSE_TOO_LARGE",
                "Source API response exceeded the configured size limit.",
            )
        if len(response.content) > self._max_response_bytes:
            raise ConnectorError(
                "CONNECTOR_RESPONSE_TOO_LARGE",
                "Source API response exceeded the configured size limit.",
            )

    async def _request(
        self,
        url: str,
        *,
        params: Mapping[str, str | int] | None,
        headers: Mapping[str, str] | None,
    ) -> httpx.Response:
        safe_url = validate_http_url(
            url,
            field_name="request URL",
            allowed_hosts=ALLOWED_API_HOSTS,
            max_length=2048,
            require_https=True,
        )
        request_headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
        if headers is not None:
            request_headers.update(headers)
        timeout = httpx.Timeout(self._timeout_seconds)
        attempts = 1 + self._max_retries
        for attempt in range(attempts):
            try:
                response = await self._client.get(
                    safe_url,
                    params=params,
                    headers=request_headers,
                    timeout=timeout,
                    follow_redirects=False,
                )
            except httpx.TimeoutException:
                if attempt + 1 < attempts:
                    await self._sleep(self._backoff_delay(attempt))
                    continue
                raise ConnectorError(
                    "CONNECTOR_TIMEOUT",
                    "Source API request timed out.",
                    retryable=True,
                ) from None
            except httpx.HTTPError:
                if attempt + 1 < attempts:
                    await self._sleep(self._backoff_delay(attempt))
                    continue
                raise ConnectorError(
                    "CONNECTOR_NETWORK_ERROR",
                    "Source API request failed.",
                    retryable=True,
                ) from None

            status = response.status_code
            if 200 <= status < 300:
                self._check_size(response)
                return response
            if 300 <= status < 400:
                raise ConnectorError(
                    "CONNECTOR_REDIRECT_BLOCKED",
                    "Source API redirects are not followed.",
                )

            rate_limited, retry_after = _classify_rate_limit(response)
            if rate_limited:
                error = ConnectorError(
                    "CONNECTOR_RATE_LIMITED",
                    f"Source API rate limit exceeded (HTTP {status}).",
                    retryable=True,
                    retry_after_seconds=retry_after,
                )
                within_wait_budget = retry_after is None or retry_after <= self._max_backoff_seconds
                if attempt + 1 < attempts and within_wait_budget:
                    await self._sleep(self._retry_delay(attempt, retry_after))
                    continue
                raise error

            if status in RETRYABLE_SERVER_STATUS_CODES:
                retry_after = _parse_retry_after(response.headers.get("retry-after"))
                if attempt + 1 < attempts:
                    await self._sleep(self._retry_delay(attempt, retry_after))
                    continue
                raise ConnectorError(
                    "CONNECTOR_HTTP_ERROR",
                    f"Source API returned HTTP {status} after retries.",
                    retryable=True,
                    retry_after_seconds=retry_after,
                )
            if status == 404:
                raise ConnectorError(
                    "CONNECTOR_NOT_FOUND",
                    "Source record was not found.",
                )
            if status in {401, 403}:
                raise ConnectorError(
                    "CONNECTOR_FORBIDDEN",
                    f"Source API denied access (HTTP {status}).",
                )
            if 400 <= status < 500:
                raise ConnectorError(
                    "CONNECTOR_HTTP_ERROR",
                    f"Source API rejected the request (HTTP {status}).",
                )
            raise ConnectorError(
                "CONNECTOR_HTTP_ERROR",
                f"Source API returned HTTP {status}.",
            )
        raise ConnectorError(
            "CONNECTOR_NETWORK_ERROR",
            "Source API request failed.",
            retryable=True,
        )

    async def _get_json_value(
        self,
        url: str,
        *,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> object:
        response = await self._request(url, params=params, headers=headers)
        try:
            return response.json()
        except ValueError as exc:
            raise ConnectorError(
                "CONNECTOR_INVALID_JSON",
                "Source API returned invalid JSON.",
            ) from exc

    async def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        data = await self._get_json_value(url, params=params, headers=headers)
        mapping = as_mapping(data, context="Source API response")
        return dict(mapping)

    async def get_json_list(
        self,
        url: str,
        *,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> list[object]:
        data = await self._get_json_value(url, params=params, headers=headers)
        return as_list(data, context="Source API response")

    async def get_text(
        self,
        url: str,
        *,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> str:
        response = await self._request(url, params=params, headers=headers)
        return response.text
