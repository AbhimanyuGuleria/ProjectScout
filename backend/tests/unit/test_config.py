import pytest
from pydantic import ValidationError

from tests.conftest import build_test_settings


@pytest.mark.parametrize(
    ("raw_url", "expected"),
    [
        (
            "postgresql://user:pass@localhost:5432/db",
            "postgresql+asyncpg://user:pass@localhost:5432/db",
        ),
        (
            "postgres://user:pass@localhost:5432/db",
            "postgresql+asyncpg://user:pass@localhost:5432/db",
        ),
        (
            "postgresql+asyncpg://user:pass@localhost:5432/db",
            "postgresql+asyncpg://user:pass@localhost:5432/db",
        ),
    ],
)
def test_database_url_is_normalized_for_asyncpg(raw_url: str, expected: str) -> None:
    settings = build_test_settings(database_url=raw_url)
    assert settings.database_url == expected


@pytest.mark.parametrize("raw_url", ["sqlite:///local.db", "mysql://user:pass@localhost/db"])
def test_non_postgres_database_url_is_rejected(raw_url: str) -> None:
    with pytest.raises(ValidationError):
        build_test_settings(database_url=raw_url)


def test_cors_origins_accept_comma_separated_string() -> None:
    settings = build_test_settings(cors_origins="http://localhost:3000, http://127.0.0.1:3000")
    assert settings.cors_origins == ["http://localhost:3000", "http://127.0.0.1:3000"]


def test_cors_origins_accept_json_array_string() -> None:
    settings = build_test_settings(cors_origins='["https://example.com"]')
    assert settings.cors_origins == ["https://example.com"]


def test_cors_origins_reject_malformed_json_array() -> None:
    with pytest.raises(ValidationError):
        build_test_settings(cors_origins='["https://example.com"')


def test_log_level_is_normalized_and_validated() -> None:
    assert build_test_settings(log_level="debug").log_level == "DEBUG"
    with pytest.raises(ValidationError):
        build_test_settings(log_level="verbose")


def test_invalid_environment_is_rejected() -> None:
    with pytest.raises(ValidationError):
        build_test_settings(app_env="staging")


def test_environment_variables_are_loaded(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings

    monkeypatch.setenv("DATABASE_URL", "postgres://envuser:envpass@db:5432/envdb")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com")
    monkeypatch.setenv("APP_ENV", "production")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.database_url == "postgresql+asyncpg://envuser:envpass@db:5432/envdb"
    assert settings.cors_origins == ["https://app.example.com"]
    assert settings.app_env == "production"


def test_auth_security_defaults() -> None:
    settings = build_test_settings()

    assert settings.cookie_secure is True
    assert settings.session_idle_ttl_seconds == 7 * 24 * 60 * 60
    assert settings.session_absolute_ttl_seconds == 30 * 24 * 60 * 60
    assert settings.auth_dev_log_tokens is False
    assert settings.trusted_proxy_hops == 0
    assert settings.rate_limit_enabled is True


def test_idle_ttl_cannot_exceed_absolute_ttl() -> None:
    with pytest.raises(ValidationError, match="SESSION_IDLE_TTL_SECONDS"):
        build_test_settings(session_idle_ttl_seconds=7200, session_absolute_ttl_seconds=3600)


def test_dev_token_logging_is_refused_in_production() -> None:
    with pytest.raises(ValidationError, match="AUTH_DEV_LOG_TOKENS"):
        build_test_settings(app_env="production", auth_dev_log_tokens=True)
    assert build_test_settings(app_env="test", auth_dev_log_tokens=True).auth_dev_log_tokens is True


def test_insecure_cookies_are_refused_in_production() -> None:
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        build_test_settings(app_env="production", cookie_secure=False)
    assert build_test_settings(app_env="test", cookie_secure=False).cookie_secure is False
    assert build_test_settings(app_env="production").cookie_secure is True


@pytest.mark.parametrize("hops", [-1, 6])
def test_trusted_proxy_hops_is_bounded(hops: int) -> None:
    with pytest.raises(ValidationError):
        build_test_settings(trusted_proxy_hops=hops)


def test_rate_limit_limits_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        build_test_settings(login_rate_limit_account=0)
    with pytest.raises(ValidationError):
        build_test_settings(auth_rate_limit_window_seconds=0)
