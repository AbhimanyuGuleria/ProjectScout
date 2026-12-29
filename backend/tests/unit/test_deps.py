import pytest
from fastapi import Request

from app.api.deps import enforce_allowed_origin, get_client_ip
from app.core.errors import AppError
from tests.conftest import build_test_settings


def _request(
    *,
    headers: dict[str, str] | None = None,
    client: tuple[str, int] | None = ("203.0.113.9", 12345),
    server: tuple[str, int] = ("api.test", 80),
) -> Request:
    raw_headers: list[tuple[bytes, bytes]] = [
        (key.lower().encode("latin-1"), value.encode("latin-1"))
        for key, value in (headers or {}).items()
    ]
    scope: dict[str, object] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/v1/auth/login",
        "raw_path": b"/api/v1/auth/login",
        "query_string": b"",
        "root_path": "",
        "headers": raw_headers,
        "client": client,
        "server": server,
    }
    return Request(scope)  # type: ignore[arg-type]


def test_client_ip_ignores_forwarded_header_without_trusted_proxies() -> None:
    settings = build_test_settings(trusted_proxy_hops=0)
    request = _request(headers={"x-forwarded-for": "198.51.100.7"})

    assert get_client_ip(request, settings) == "203.0.113.9"


def test_client_ip_uses_configured_trusted_hops() -> None:
    one_hop = build_test_settings(trusted_proxy_hops=1)
    two_hops = build_test_settings(trusted_proxy_hops=2)

    single = _request(headers={"x-forwarded-for": "198.51.100.7"})
    chain = _request(headers={"x-forwarded-for": "198.51.100.7, 10.0.0.4"})
    spoofed_prefix = _request(headers={"x-forwarded-for": "1.2.3.4, 198.51.100.7"})
    ipv6 = _request(headers={"x-forwarded-for": "2001:0db8:0:0::1"})

    assert get_client_ip(single, one_hop) == "198.51.100.7"
    assert get_client_ip(spoofed_prefix, one_hop) == "198.51.100.7"
    assert get_client_ip(chain, one_hop) == "10.0.0.4"
    assert get_client_ip(chain, two_hops) == "198.51.100.7"
    assert get_client_ip(ipv6, one_hop) == "2001:db8::1"


def test_client_ip_falls_back_to_peer_for_short_or_invalid_headers() -> None:
    two_hops = build_test_settings(trusted_proxy_hops=2)
    one_hop = build_test_settings(trusted_proxy_hops=1)

    short = _request(headers={"x-forwarded-for": "198.51.100.7"})
    invalid = _request(headers={"x-forwarded-for": "not-an-ip"})
    missing = _request(client=None)

    assert get_client_ip(short, two_hops) == "203.0.113.9"
    assert get_client_ip(invalid, one_hop) == "203.0.113.9"
    assert get_client_ip(missing, one_hop) == "unknown"


async def test_enforce_allowed_origin_accepts_allowlisted_and_same_origin() -> None:
    settings = build_test_settings(cors_origins=["http://localhost:3000"])

    await enforce_allowed_origin(_request(), settings)
    await enforce_allowed_origin(_request(headers={"origin": "http://localhost:3000"}), settings)
    await enforce_allowed_origin(_request(headers={"origin": "http://api.test"}), settings)


@pytest.mark.parametrize(
    "headers",
    [
        {"origin": "https://evil.example"},
        {"origin": "http://localhost:3000", "sec-fetch-site": "cross-site"},
        {"sec-fetch-site": "cross-site"},
    ],
)
async def test_enforce_allowed_origin_rejects_untrusted_requests(
    headers: dict[str, str],
) -> None:
    settings = build_test_settings(cors_origins=["http://localhost:3000"])

    with pytest.raises(AppError) as exc_info:
        await enforce_allowed_origin(_request(headers=headers), settings)

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "FORBIDDEN"
