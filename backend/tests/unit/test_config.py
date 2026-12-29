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
