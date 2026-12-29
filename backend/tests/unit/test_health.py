import re
from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from app.api.v1.endpoints import health as health_endpoints
from app.db.session import DatabaseReadiness

ReadinessStub = Callable[[AsyncEngine | None], Awaitable[DatabaseReadiness]]


def _readiness_stub(result: DatabaseReadiness) -> ReadinessStub:
    async def _check(engine: AsyncEngine | None = None) -> DatabaseReadiness:
        return result

    return _check


@pytest.mark.parametrize("path", ["/health", "/api/v1/health"])
async def test_health_endpoints_return_service_metadata(client: AsyncClient, path: str) -> None:
    response = await client.get(path)

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "ProjectScout API",
        "version": "0.1.0",
        "environment": "test",
    }
    assert response.headers["x-request-id"]


async def test_valid_request_id_is_echoed(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health", headers={"X-Request-ID": "client-req-123"})

    assert response.headers["x-request-id"] == "client-req-123"


async def test_invalid_request_id_is_replaced(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health", headers={"X-Request-ID": "bad id!!"})

    generated = response.headers["x-request-id"]
    assert generated != "bad id!!"
    assert re.fullmatch(r"[0-9a-f]{32}", generated)


@pytest.mark.parametrize("path", ["/ready", "/api/v1/ready"])
async def test_ready_returns_200_when_database_and_pgvector_are_available(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
) -> None:
    monkeypatch.setattr(
        health_endpoints,
        "check_database_ready",
        _readiness_stub(DatabaseReadiness(database=True, pgvector=True, pgvector_version="0.8.0")),
    )

    response = await client.get(path)

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok", "pgvector": "ok"},
        "pgvector_version": "0.8.0",
        "detail": None,
    }


async def test_ready_returns_503_when_pgvector_is_missing(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        health_endpoints,
        "check_database_ready",
        _readiness_stub(DatabaseReadiness(database=True, pgvector=False, error="pgvector_missing")),
    )

    response = await client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"database": "ok", "pgvector": "unavailable"},
        "pgvector_version": None,
        "detail": "pgvector_missing",
    }


async def test_ready_returns_503_when_database_is_unavailable(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        health_endpoints,
        "check_database_ready",
        _readiness_stub(
            DatabaseReadiness(
                database=False,
                pgvector=False,
                error="database_unavailable",
            )
        ),
    )

    response = await client.get("/api/v1/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"] == {"database": "unavailable", "pgvector": "unavailable"}
    assert body["detail"] == "database_unavailable"


async def test_unknown_route_uses_error_envelope(client: AsyncClient) -> None:
    response = await client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["message"] == "Not Found"
    assert body["error"]["request_id"] == response.headers["x-request-id"]


async def test_cors_preflight_allows_configured_origin(client: AsyncClient) -> None:
    response = await client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "X-Request-ID",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers["access-control-allow-credentials"] == "true"


async def test_cors_preflight_rejects_unconfigured_origin(client: AsyncClient) -> None:
    response = await client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


async def test_openapi_lists_versioned_system_endpoints(client: AsyncClient) -> None:
    response = await client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/health" in paths
    assert "/api/v1/ready" in paths
    assert "/health" not in paths
    assert "/ready" not in paths


async def test_unhandled_errors_are_sanitized(app: FastAPI) -> None:
    async def boom() -> None:
        raise RuntimeError("secret internal details")

    app.add_api_route("/boom", boom, methods=["GET"])
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/boom", headers={"X-Request-ID": "boom-trace-1"})

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["error"]["message"] == "An unexpected error occurred."
    assert body["error"]["request_id"] == "boom-trace-1"
    assert "secret internal details" not in response.text
    assert response.headers["x-request-id"] == "boom-trace-1"
