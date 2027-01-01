import pytest
from pydantic import ValidationError

from tests.conftest import build_test_settings

PRODUCTION_EMAIL = {
    "email_provider": "smtp",
    "smtp_host": "smtp.example.test",
}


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
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")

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
        build_test_settings(
            app_env="production", auth_dev_log_tokens=True, **PRODUCTION_EMAIL
        )
    assert build_test_settings(app_env="test", auth_dev_log_tokens=True).auth_dev_log_tokens is True


def test_insecure_cookies_are_refused_in_production() -> None:
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        build_test_settings(app_env="production", cookie_secure=False, **PRODUCTION_EMAIL)
    assert build_test_settings(app_env="test", cookie_secure=False).cookie_secure is False
    assert (
        build_test_settings(
            app_env="production",
            embedding_provider="sentence_transformers",
            **PRODUCTION_EMAIL,
        ).cookie_secure
        is True
    )


def test_email_delivery_must_be_configured_in_production() -> None:
    with pytest.raises(ValidationError, match="EMAIL_PROVIDER"):
        build_test_settings(app_env="production")
    with pytest.raises(ValidationError, match="EMAIL_PROVIDER"):
        build_test_settings(app_env="production", email_provider="noop")
    with pytest.raises(ValidationError, match="SMTP_HOST"):
        build_test_settings(app_env="production", email_provider="smtp")
    configured = build_test_settings(
        app_env="production",
        embedding_provider="sentence_transformers",
        **PRODUCTION_EMAIL,
    )
    assert configured.email_provider == "smtp"
    assert configured.smtp_host == "smtp.example.test"
    with pytest.raises(ValidationError, match="SMTP_HOST"):
        build_test_settings(email_provider="smtp")


@pytest.mark.parametrize("hops", [-1, 6])
def test_trusted_proxy_hops_is_bounded(hops: int) -> None:
    with pytest.raises(ValidationError):
        build_test_settings(trusted_proxy_hops=hops)


def test_rate_limit_limits_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        build_test_settings(login_rate_limit_account=0)
    with pytest.raises(ValidationError):
        build_test_settings(auth_rate_limit_window_seconds=0)


def test_connector_and_worker_defaults_are_bounded() -> None:
    settings = build_test_settings()

    assert settings.connector_cache_enabled is True
    assert settings.connector_cache_ttl_seconds == 3600
    assert settings.connector_http_timeout_seconds == 10.0
    assert settings.connector_http_max_retries == 1
    assert settings.connector_rate_limit_enabled is True
    assert settings.github_rate_limit_requests == 60
    assert settings.arxiv_rate_limit_requests == 1
    assert settings.arxiv_rate_limit_window_seconds == 3
    assert settings.huggingface_rate_limit_requests == 60
    assert settings.worker_lease_seconds == 120
    assert settings.worker_poll_interval_seconds == 0.5
    assert settings.github_token is None
    assert settings.huggingface_token is None


def test_optional_source_tokens_are_secret_and_blank_values_are_dropped() -> None:
    settings = build_test_settings(github_token="  ghp_example  ", huggingface_token="   ")
    assert settings.github_token is not None
    assert settings.github_token.get_secret_value() == "ghp_example"
    assert "ghp_example" not in repr(settings)
    assert settings.huggingface_token is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"connector_http_max_backoff_seconds": 1.0, "connector_http_backoff_base_seconds": 2.0},
        {"worker_retry_max_backoff_seconds": 10, "worker_retry_backoff_seconds": 30},
        {"connector_http_timeout_seconds": 0},
        {"connector_http_max_retries": 11},
        {"connector_http_max_response_bytes": 10},
        {"worker_poll_interval_seconds": 0},
        {"worker_lease_seconds": 5},
        {"worker_retry_backoff_seconds": -1},
    ],
)
def test_invalid_connector_and_worker_settings_are_rejected(
    overrides: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        build_test_settings(**overrides)


def test_ranking_weights_defaults_and_partial_overrides() -> None:
    from app.core.config import DEFAULT_RANKING_WEIGHTS, RANKING_COMPONENT_KEYS

    settings = build_test_settings()
    assert settings.ranking_weights == DEFAULT_RANKING_WEIGHTS
    assert list(settings.ranking_weights) == list(RANKING_COMPONENT_KEYS)
    assert sum(settings.ranking_weights.values()) == pytest.approx(1.0)

    partial = build_test_settings(ranking_weights={"semantic": 0.30, "keyword": 0.06})
    assert partial.ranking_weights["semantic"] == pytest.approx(0.30)
    assert partial.ranking_weights["keyword"] == pytest.approx(0.06)
    assert partial.ranking_weights["technology"] == pytest.approx(
        DEFAULT_RANKING_WEIGHTS["technology"]
    )
    assert sum(partial.ranking_weights.values()) == pytest.approx(1.0)

    as_json = build_test_settings(ranking_weights='{"branch": 0.10, "domain": 0.14}')
    assert as_json.ranking_weights["branch"] == pytest.approx(0.10)
    assert as_json.ranking_weights["domain"] == pytest.approx(0.14)
    assert sum(as_json.ranking_weights.values()) == pytest.approx(1.0)

    blank = build_test_settings(ranking_weights="   ")
    assert blank.ranking_weights == DEFAULT_RANKING_WEIGHTS
    empty = build_test_settings(ranking_weights={})
    assert empty.ranking_weights == DEFAULT_RANKING_WEIGHTS


@pytest.mark.parametrize(
    "overrides",
    [
        {"ranking_weights": {"unknown": 0.1}},
        {"ranking_weights": {"semantic": 0.5}},
        {"ranking_weights": {"semantic": -0.1}},
        {"ranking_weights": {"semantic": 1.5}},
        {"ranking_weights": {"semantic": "0.28"}},
        {"ranking_weights": {"semantic": True}},
        {"ranking_weights": "[0.1, 0.2]"},
        {"ranking_weights": "{not json"},
        {"ranking_weights": "0.5"},
        {"ranking_weights": []},
    ],
)
def test_invalid_ranking_weights_are_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        build_test_settings(**overrides)


def test_retrieval_and_embedding_defaults_and_bounds() -> None:
    settings = build_test_settings(embedding_provider="sentence_transformers")
    assert settings.embedding_provider == "sentence_transformers"
    assert settings.embedding_model == "BAAI/bge-small-en-v1.5"
    assert settings.embedding_model_revision == "main"
    assert settings.embedding_device == "cpu"
    assert settings.embedding_batch_size == 32
    assert settings.embedding_max_document_chars == 6000
    assert settings.search_vector_candidates == 100
    assert settings.search_keyword_candidates == 100
    assert settings.search_candidate_pool_limit == 150
    assert settings.search_rrf_k == 60
    assert settings.search_rate_limit_requests == 30
    assert settings.search_rate_limit_window_seconds == 60
    assert settings.ranking_freshness_horizon_days == 730

    for overrides in (
        {"embedding_provider": "remote"},
        {"embedding_batch_size": 0},
        {"embedding_batch_size": 257},
        {"embedding_max_document_chars": 499},
        {"embedding_max_document_chars": 20001},
        {"search_vector_candidates": 0},
        {"search_vector_candidates": 201},
        {"search_keyword_candidates": 0},
        {"search_candidate_pool_limit": 201},
        {"search_rrf_k": 0},
        {"search_rrf_k": 1001},
        {"search_rate_limit_requests": 0},
        {"search_rate_limit_window_seconds": 0},
        {"ranking_freshness_horizon_days": 0},
        {"ranking_freshness_horizon_days": 3651},
    ):
        with pytest.raises(ValidationError):
            build_test_settings(**overrides)


def test_hashing_embeddings_are_refused_in_production() -> None:
    with pytest.raises(ValidationError, match="EMBEDDING_PROVIDER"):
        build_test_settings(
            app_env="production", embedding_provider="hashing", **PRODUCTION_EMAIL
        )
    assert (
        build_test_settings(app_env="test", embedding_provider="hashing").embedding_provider
        == "hashing"
    )
    production = build_test_settings(
        app_env="production",
        embedding_provider="sentence_transformers",
        **PRODUCTION_EMAIL,
    )
    assert production.embedding_provider == "sentence_transformers"
