"""Unit tests for shared connector validation and bounded HTTP behavior."""

from __future__ import annotations

import httpx
import pytest

from app.connectors.base import (
    USER_AGENT,
    ConnectorError,
    normalize_search_query,
    validate_http_url,
    validate_limit,
)
from tests.connector_fixtures import mock_connector_http


@pytest.mark.parametrize(
    "url",
    [
        "https://api.github.com/repos/example/project",
        "http://export.arxiv.org/api/query?search_query=all:test",
        "https://huggingface.co/models/example/model",
    ],
)
def test_http_urls_are_accepted(url: str) -> None:
    assert validate_http_url(url, field_name="url") == url


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "ftp://example.com/file",
        "javascript:alert(1)",
        "data:text/plain,hello",
        "file:///etc/passwd",
        "https://user:pass@example.com/path",
        "https://example.com:8443/path",
        "https://example.com/path with space",
        "https://example.com/\nheader",
        "https:///missing-host",
        f"https://example.com/{'a' * 1000}",
    ],
)
def test_non_http_or_unsafe_urls_are_rejected(url: str) -> None:
    with pytest.raises(ConnectorError) as exc_info:
        validate_http_url(url, field_name="url")
    assert exc_info.value.code == "CONNECTOR_INVALID_URL"


def test_https_requirement_and_host_allowlist_are_enforced() -> None:
    with pytest.raises(ConnectorError, match="https"):
        validate_http_url(
            "http://api.github.com/repos/example/project",
            field_name="url",
            allowed_hosts={"api.github.com"},
            require_https=True,
        )
    with pytest.raises(ConnectorError, match="allowlisted"):
        validate_http_url(
            "https://evil.example/repos/example/project",
            field_name="url",
            allowed_hosts={"api.github.com"},
            require_https=True,
        )
    assert (
        validate_http_url(
            "https://api.github.com/repos/example/project",
            field_name="url",
            allowed_hosts={"api.github.com"},
            require_https=True,
        )
        == "https://api.github.com/repos/example/project"
    )


def test_search_query_and_limit_validation() -> None:
    assert normalize_search_query("  quantum   circuits \n") == "quantum circuits"
    with pytest.raises(ConnectorError, match="empty"):
        normalize_search_query("   ")
    with pytest.raises(ConnectorError, match="control"):
        normalize_search_query("quantum\x00circuits")
    with pytest.raises(ConnectorError, match="200"):
        normalize_search_query("x" * 201)
    assert validate_limit(10) == 10
    for invalid in (0, 51, True, "10", None):
        with pytest.raises(ConnectorError):
            validate_limit(invalid)  # type: ignore[arg-type]


async def test_http_client_gets_json_list_and_text() -> None:
    seen: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/json"):
            return httpx.Response(200, json={"ok": True})
        if request.url.path.endswith("/list"):
            return httpx.Response(200, json=[{"id": 1}, {"id": 2}])
        return httpx.Response(200, text="<feed/>")

    async with mock_connector_http(handler) as (http, sleeps):
        json_payload = await http.get_json(
            "https://api.github.com/repos/example/json",
            params={"q": "quantum"},
            headers={"Accept": "application/vnd.github+json"},
        )
        list_payload = await http.get_json_list("https://huggingface.co/api/list")
        text_payload = await http.get_text("https://export.arxiv.org/api/query")

    assert json_payload == {"ok": True}
    assert list_payload == [{"id": 1}, {"id": 2}]
    assert text_payload == "<feed/>"
    assert sleeps == []
    assert seen[0].headers["user-agent"] == USER_AGENT
    assert seen[0].headers["accept"] == "application/vnd.github+json"
    assert seen[0].url.params["q"] == "quantum"


async def test_disallowed_host_is_blocked_before_sending() -> None:
    called = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    async with mock_connector_http(handler) as (http, sleeps):
        with pytest.raises(ConnectorError) as exc_info:
            await http.get_json("https://evil.example/steal")

    assert exc_info.value.code == "CONNECTOR_INVALID_URL"
    assert called is False
    assert sleeps == []


async def test_429_rate_limit_retries_with_retry_after_then_succeeds() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "2"}, json={})
        return httpx.Response(200, json={"ok": True})

    async with mock_connector_http(handler) as (http, sleeps):
        payload = await http.get_json("https://api.github.com/repos/example/project")

    assert payload == {"ok": True}
    assert calls == 2
    assert sleeps == [2.0]


async def test_403_rate_limit_classification_and_exhaustion() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            403,
            headers={"X-RateLimit-Remaining": "0", "Retry-After": "3"},
            json={"message": "rate limited"},
        )

    async with mock_connector_http(
        handler,
        connector_http_max_retries=1,
        connector_http_max_backoff_seconds=4.0,
    ) as (http, sleeps):
        with pytest.raises(ConnectorError) as exc_info:
            await http.get_json("https://api.github.com/search/repositories")

    error = exc_info.value
    assert calls == 2
    assert sleeps == [3.0]
    assert error.code == "CONNECTOR_RATE_LIMITED"
    assert error.retryable is True
    assert error.retry_after_seconds == 3


async def test_429_retry_after_beyond_backoff_budget_is_not_slept() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, headers={"Retry-After": "100"}, json={})

    async with mock_connector_http(handler) as (http, sleeps):
        with pytest.raises(ConnectorError) as exc_info:
            await http.get_json("https://api.github.com/repos/example/project")

    assert calls == 1
    assert sleeps == []
    assert exc_info.value.code == "CONNECTOR_RATE_LIMITED"
    assert exc_info.value.retryable is True
    assert exc_info.value.retry_after_seconds == 100


async def test_server_errors_retry_with_capped_exponential_backoff() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"message": "unavailable"})

    async with mock_connector_http(handler) as (http, sleeps):
        with pytest.raises(ConnectorError) as exc_info:
            await http.get_json("https://api.github.com/repos/example/project")

    assert calls == 3
    assert sleeps == [1.0, 2.0]
    assert exc_info.value.code == "CONNECTOR_HTTP_ERROR"
    assert exc_info.value.retryable is True


async def test_server_error_can_recover_on_retry() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(500)
        return httpx.Response(200, json={"recovered": True})

    async with mock_connector_http(handler) as (http, sleeps):
        payload = await http.get_json("https://api.github.com/repos/example/project")

    assert payload == {"recovered": True}
    assert calls == 2
    assert sleeps == [1.0]


@pytest.mark.parametrize(
    ("status", "expected_code", "retryable"),
    [
        (404, "CONNECTOR_NOT_FOUND", False),
        (401, "CONNECTOR_FORBIDDEN", False),
        (400, "CONNECTOR_HTTP_ERROR", False),
    ],
)
async def test_non_retryable_http_errors_do_not_retry(
    status: int,
    expected_code: str,
    retryable: bool,
) -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status, json={"message": "error"})

    async with mock_connector_http(handler) as (http, sleeps):
        with pytest.raises(ConnectorError) as exc_info:
            await http.get_json("https://api.github.com/repos/example/project")

    assert calls == 1
    assert sleeps == []
    assert exc_info.value.code == expected_code
    assert exc_info.value.retryable is retryable


async def test_redirects_are_not_followed() -> None:
    seen_urls: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(
            302,
            headers={"Location": "https://evil.example/redirected"},
        )

    async with mock_connector_http(handler) as (http, sleeps):
        with pytest.raises(ConnectorError) as exc_info:
            await http.get_json("https://api.github.com/repos/example/project")

    assert exc_info.value.code == "CONNECTOR_REDIRECT_BLOCKED"
    assert exc_info.value.retryable is False
    assert seen_urls == ["https://api.github.com/repos/example/project"]
    assert sleeps == []


async def test_timeouts_retry_and_map_to_retryable_timeout_error() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("timed out", request=request)

    async with mock_connector_http(handler) as (http, sleeps):
        with pytest.raises(ConnectorError) as exc_info:
            await http.get_json("https://api.github.com/repos/example/project")

    assert calls == 3
    assert sleeps == [1.0, 2.0]
    assert exc_info.value.code == "CONNECTOR_TIMEOUT"
    assert exc_info.value.retryable is True


async def test_network_errors_retry_and_map_to_network_error() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("connection refused", request=request)

    async with mock_connector_http(handler) as (http, sleeps):
        with pytest.raises(ConnectorError) as exc_info:
            await http.get_json("https://api.github.com/repos/example/project")

    assert calls == 3
    assert sleeps == [1.0, 2.0]
    assert exc_info.value.code == "CONNECTOR_NETWORK_ERROR"
    assert exc_info.value.retryable is True


async def test_invalid_json_and_non_object_responses_are_rejected() -> None:
    async def invalid_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    async def list_response(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"id": 1}])

    async with mock_connector_http(invalid_json) as (http, sleeps):
        with pytest.raises(ConnectorError) as invalid_exc:
            await http.get_json("https://api.github.com/repos/example/project")
        assert invalid_exc.value.code == "CONNECTOR_INVALID_JSON"
        assert sleeps == []

    async with mock_connector_http(list_response) as (http, sleeps):
        with pytest.raises(ConnectorError) as shape_exc:
            await http.get_json("https://api.github.com/repos/example/project")
        assert shape_exc.value.code == "CONNECTOR_INVALID_PAYLOAD"
        assert sleeps == []

    async with mock_connector_http(invalid_json) as (http, sleeps):
        with pytest.raises(ConnectorError) as list_exc:
            await http.get_json_list("https://huggingface.co/api/models")
        assert list_exc.value.code == "CONNECTOR_INVALID_JSON"


async def test_oversized_responses_are_rejected() -> None:
    async def header_too_large(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-length": "2048", "content-type": "application/json"},
            content=b"",
        )

    async def body_too_large(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            content=b"{" + b" " * 2048 + b"}",
        )

    async with mock_connector_http(
        header_too_large,
        connector_http_max_response_bytes=1024,
    ) as (http, _sleeps):
        with pytest.raises(ConnectorError) as header_exc:
            await http.get_json("https://api.github.com/repos/example/project")
        assert header_exc.value.code == "CONNECTOR_RESPONSE_TOO_LARGE"

    async with mock_connector_http(
        body_too_large,
        connector_http_max_response_bytes=1024,
    ) as (http, _sleeps):
        with pytest.raises(ConnectorError) as body_exc:
            await http.get_json("https://api.github.com/repos/example/project")
        assert body_exc.value.code == "CONNECTOR_RESPONSE_TOO_LARGE"
