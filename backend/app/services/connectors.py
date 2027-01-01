"""Connector orchestration: cache, rate limits, normalization, and ingestion."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors import arxiv, github, huggingface
from app.connectors.base import (
    ConnectorError,
    ConnectorHttpClient,
    NormalizedSourceRecord,
    normalize_search_query,
    payload_error,
    validate_limit,
)
from app.core.config import Settings
from app.core.errors import AppError
from app.models.enums import SourceName
from app.models.operations import ConnectorCache
from app.models.projects import Project, ProjectSource
from app.services.rate_limit import RateLimitRule, consume_rate_limits

_SOURCE_FACT_FIELDS = (
    "title",
    "summary",
    "description",
    "primary_language",
    "license",
    "stars_count",
    "forks_count",
    "source_created_at",
    "source_updated_at",
    "published_at",
)


@dataclass(frozen=True, slots=True)
class ParsedCachedPayload[T]:
    parsed: T
    fetched_at: datetime
    from_cache: bool


@dataclass(frozen=True, slots=True)
class IngestedSource:
    project_id: UUID
    project_source_id: UUID
    source: SourceName
    external_id: str
    source_url: str
    created: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "project_id": str(self.project_id),
            "project_source_id": str(self.project_source_id),
            "source": self.source.value,
            "external_id": self.external_id,
            "source_url": self.source_url,
            "created": self.created,
        }


@dataclass(frozen=True, slots=True)
class ConnectorOutcome:
    source: SourceName
    resource: str
    params: dict[str, Any]
    retrieved_at: datetime
    from_cache: bool
    records: tuple[IngestedSource, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source.value,
            "resource": self.resource,
            "params": self.params,
            "retrieved_at": self.retrieved_at.astimezone(UTC).isoformat(),
            "from_cache": self.from_cache,
            "count": len(self.records),
            "records": [record.as_dict() for record in self.records],
        }


def canonical_params_hash(params: Mapping[str, Any]) -> str:
    canonical = json.dumps(
        dict(params),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _secret_value(secret: SecretStr | None) -> str | None:
    if secret is None:
        return None
    return secret.get_secret_value()


def _rate_limit_policy(settings: Settings, source: SourceName) -> tuple[int, int]:
    if source is SourceName.GITHUB:
        return settings.github_rate_limit_requests, settings.github_rate_limit_window_seconds
    if source is SourceName.ARXIV:
        return settings.arxiv_rate_limit_requests, settings.arxiv_rate_limit_window_seconds
    return (
        settings.huggingface_rate_limit_requests,
        settings.huggingface_rate_limit_window_seconds,
    )


async def _enforce_connector_rate_limit(
    db: AsyncSession,
    settings: Settings,
    source: SourceName,
    *,
    now: datetime,
) -> None:
    if not settings.connector_rate_limit_enabled:
        return
    limit, window_seconds = _rate_limit_policy(settings, source)
    rule = RateLimitRule(
        bucket_key=f"connector:{source.value}",
        limit=limit,
        window_seconds=window_seconds,
    )
    try:
        await consume_rate_limits(db, [rule], now=now)
    except AppError as exc:
        if exc.code != "RATE_LIMITED":
            raise
        retry_after: int | None = None
        if isinstance(exc.details, Mapping):
            raw_retry_after = exc.details.get("retry_after_seconds")
            if isinstance(raw_retry_after, int):
                retry_after = raw_retry_after
        raise ConnectorError(
            "CONNECTOR_RATE_LIMITED",
            "Source connector rate limit exceeded. Please try again later.",
            retryable=True,
            retry_after_seconds=retry_after,
        ) from exc


async def _read_cache(
    db: AsyncSession,
    *,
    connector: str,
    resource: str,
    params_hash: str,
    now: datetime,
) -> ConnectorCache | None:
    statement = select(ConnectorCache).where(
        ConnectorCache.connector == connector,
        ConnectorCache.resource == resource,
        ConnectorCache.params_hash == params_hash,
        ConnectorCache.expires_at > now,
    )
    return (await db.execute(statement)).scalar_one_or_none()


async def _write_cache(
    db: AsyncSession,
    *,
    connector: str,
    resource: str,
    params_hash: str,
    params: Mapping[str, Any],
    payload: dict[str, Any],
    fetched_at: datetime,
    expires_at: datetime,
) -> None:
    statement = (
        pg_insert(ConnectorCache)
        .values(
            connector=connector,
            resource=resource,
            params_hash=params_hash,
            params=dict(params),
            payload=payload,
            fetched_at=fetched_at,
            expires_at=expires_at,
            created_at=fetched_at,
            updated_at=fetched_at,
        )
        .on_conflict_do_update(
            index_elements=[
                ConnectorCache.connector,
                ConnectorCache.resource,
                ConnectorCache.params_hash,
            ],
            set_={
                "params": dict(params),
                "payload": payload,
                "fetched_at": fetched_at,
                "expires_at": expires_at,
                "updated_at": fetched_at,
            },
        )
    )
    await db.execute(statement)
    await db.commit()


async def _discard_cache_row(db: AsyncSession, cached: ConnectorCache) -> None:
    await db.execute(delete(ConnectorCache).where(ConnectorCache.id == cached.id))
    await db.commit()


async def get_or_fetch_parsed[T](
    db: AsyncSession,
    settings: Settings,
    *,
    source: SourceName,
    resource: str,
    params: Mapping[str, Any],
    fetcher: Callable[[], Awaitable[dict[str, Any]]],
    parser: Callable[[dict[str, Any]], T],
    now: datetime | None = None,
) -> ParsedCachedPayload[T]:
    """Parse a cached source payload or fetch, validate, cache, and return it."""
    check_time = now or datetime.now(UTC)
    digest = canonical_params_hash(params)
    if settings.connector_cache_enabled:
        cached = await _read_cache(
            db,
            connector=source.value,
            resource=resource,
            params_hash=digest,
            now=check_time,
        )
        if cached is not None:
            if isinstance(cached.payload, dict):
                try:
                    parsed_cached = parser(dict(cached.payload))
                except ConnectorError:
                    await _discard_cache_row(db, cached)
                else:
                    return ParsedCachedPayload(
                        parsed=parsed_cached,
                        fetched_at=cached.fetched_at,
                        from_cache=True,
                    )
            else:
                await _discard_cache_row(db, cached)

    await _enforce_connector_rate_limit(db, settings, source, now=check_time)
    payload = await fetcher()
    parsed_payload = parser(payload)
    fetched_at = now or datetime.now(UTC)
    if settings.connector_cache_enabled:
        await _write_cache(
            db,
            connector=source.value,
            resource=resource,
            params_hash=digest,
            params=params,
            payload=payload,
            fetched_at=fetched_at,
            expires_at=fetched_at + timedelta(seconds=settings.connector_cache_ttl_seconds),
        )
    return ParsedCachedPayload(
        parsed=parsed_payload,
        fetched_at=fetched_at,
        from_cache=False,
    )


_TITLE_NOISE_RE = re.compile(r"[^a-z0-9]+")
_FUZZY_TITLE_MIN_CHARS = 8
_FUZZY_TITLE_THRESHOLD = 0.92


@dataclass(slots=True)
class _TitleIndexEntry:
    project_id: UUID
    variants: tuple[str, ...]
    sources: set[SourceName]
    urls: set[str]


def _normalize_url(value: str) -> str:
    raw = value.strip()
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return raw.casefold().rstrip("/")
    host = (parsed.hostname or "").casefold()
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.rstrip("/")
    if not path:
        path = "/"
    return f"{parsed.scheme.casefold()}://{host}{path}"


def _title_variants(title: str) -> tuple[str, ...]:
    normalized = _TITLE_NOISE_RE.sub(" ", title.casefold()).strip()
    variants = [normalized] if normalized else []
    if "/" in title:
        tail = _TITLE_NOISE_RE.sub(" ", title.rsplit("/", 1)[-1].casefold()).strip()
        if tail and tail not in variants:
            variants.append(tail)
    return tuple(variants)


async def _load_title_index(db: AsyncSession) -> list[_TitleIndexEntry]:
    rows = (
        await db.execute(
            select(
                Project.id,
                Project.title,
                ProjectSource.source,
                ProjectSource.source_url,
            ).outerjoin(ProjectSource, ProjectSource.project_id == Project.id)
        )
    ).all()
    entries: dict[UUID, _TitleIndexEntry] = {}
    for project_id, title, source, source_url in rows:
        entry = entries.get(project_id)
        if entry is None:
            entry = _TitleIndexEntry(
                project_id=project_id,
                variants=_title_variants(title),
                sources=set(),
                urls=set(),
            )
            entries[project_id] = entry
        if source is not None:
            entry.sources.add(source)
        if source_url:
            entry.urls.add(_normalize_url(source_url))
    return list(entries.values())


def _titles_match(left: tuple[str, ...], right: tuple[str, ...]) -> bool:
    for a in left:
        for b in right:
            if not a or not b:
                continue
            if a == b and len(a) >= 4:
                return True
            if min(len(a), len(b)) < _FUZZY_TITLE_MIN_CHARS:
                continue
            if SequenceMatcher(None, a, b).ratio() >= _FUZZY_TITLE_THRESHOLD:
                return True
    return False


def _remember_title(
    title_index: list[_TitleIndexEntry],
    *,
    project_id: UUID,
    title: str,
    source: SourceName,
    source_url: str | None = None,
) -> None:
    for entry in title_index:
        if entry.project_id == project_id:
            entry.sources.add(source)
            extra = tuple(v for v in _title_variants(title) if v not in entry.variants)
            if extra:
                entry.variants = entry.variants + extra
            if source_url:
                entry.urls.add(_normalize_url(source_url))
            return
    title_index.append(
        _TitleIndexEntry(
            project_id=project_id,
            variants=_title_variants(title),
            sources={source},
            urls={_normalize_url(source_url)} if source_url else set(),
        )
    )


def _find_existing_project_for_record(
    record: NormalizedSourceRecord,
    title_index: list[_TitleIndexEntry],
) -> UUID | None:
    """Find an existing project by normalized URL or fuzzy cross-source title."""
    target_url = _normalize_url(record.source_url)
    for entry in title_index:
        if target_url in entry.urls:
            return entry.project_id

    variants = _title_variants(record.title)
    if not variants:
        return None
    for entry in title_index:
        # Only attach a source the project does not already have; this keeps
        # two distinct repositories on the same source from merging via an alias.
        if record.source in entry.sources:
            continue
        if _titles_match(variants, entry.variants):
            return entry.project_id
    return None


async def _upsert_source_record(
    db: AsyncSession,
    record: NormalizedSourceRecord,
    *,
    retrieved_at: datetime,
    title_index: list[_TitleIndexEntry] | None = None,
) -> IngestedSource:
    lock_key = f"projectscout:{record.source.value}:{record.external_id}"
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": lock_key},
    )
    existing_source = (
        await db.execute(
            select(ProjectSource).where(
                ProjectSource.source == record.source,
                ProjectSource.external_id == record.external_id,
            )
        )
    ).scalar_one_or_none()
    project_values = {field_name: getattr(record, field_name) for field_name in _SOURCE_FACT_FIELDS}

    if existing_source is not None:
        project = await db.get(Project, existing_source.project_id)
        if project is None:
            raise RuntimeError("ProjectSource references a missing Project row.")
        for field_name, value in project_values.items():
            setattr(project, field_name, value)
        existing_source.source_url = record.source_url
        existing_source.attribution = dict(record.attribution)
        existing_source.raw_payload = dict(record.raw_payload)
        existing_source.source_created_at = record.source_created_at
        existing_source.source_updated_at = record.source_updated_at
        existing_source.retrieved_at = retrieved_at
        await db.flush()
        return IngestedSource(
            project_id=project.id,
            project_source_id=existing_source.id,
            source=record.source,
            external_id=record.external_id,
            source_url=record.source_url,
            created=False,
        )

    index = title_index if title_index is not None else await _load_title_index(db)
    merge_project_id = _find_existing_project_for_record(record, index)
    if merge_project_id is not None:
        project = await db.get(Project, merge_project_id)
        if project is None:
            raise RuntimeError("Matched project row disappeared during ingestion.")
        source_row = ProjectSource(
            project_id=project.id,
            source=record.source,
            external_id=record.external_id,
            source_url=record.source_url,
            attribution=dict(record.attribution),
            raw_payload=dict(record.raw_payload),
            source_created_at=record.source_created_at,
            source_updated_at=record.source_updated_at,
            retrieved_at=retrieved_at,
        )
        db.add(source_row)
        await db.flush()
        _remember_title(
            index,
            project_id=project.id,
            title=record.title,
            source=record.source,
            source_url=record.source_url,
        )
        return IngestedSource(
            project_id=project.id,
            project_source_id=source_row.id,
            source=record.source,
            external_id=record.external_id,
            source_url=record.source_url,
            created=False,
        )

    project = Project(**project_values)
    db.add(project)
    await db.flush()
    source_row = ProjectSource(
        project_id=project.id,
        source=record.source,
        external_id=record.external_id,
        source_url=record.source_url,
        attribution=dict(record.attribution),
        raw_payload=dict(record.raw_payload),
        source_created_at=record.source_created_at,
        source_updated_at=record.source_updated_at,
        retrieved_at=retrieved_at,
    )
    db.add(source_row)
    await db.flush()
    _remember_title(
        index,
        project_id=project.id,
        title=record.title,
        source=record.source,
        source_url=record.source_url,
    )
    return IngestedSource(
        project_id=project.id,
        project_source_id=source_row.id,
        source=record.source,
        external_id=record.external_id,
        source_url=record.source_url,
        created=True,
    )


async def ingest_records(
    db: AsyncSession,
    records: Sequence[NormalizedSourceRecord],
    *,
    retrieved_at: datetime | None = None,
) -> list[IngestedSource]:
    """Upsert normalized records without touching heuristic enrichment fields."""
    retrieval_time = retrieved_at or datetime.now(UTC)
    if retrieval_time.tzinfo is None:
        raise ValueError("retrieved_at must be timezone-aware.")
    deduplicated: dict[tuple[SourceName, str], NormalizedSourceRecord] = {}
    for record in records:
        deduplicated[(record.source, record.external_id)] = record
    if not deduplicated:
        return []

    ingested: list[IngestedSource] = []
    title_index = await _load_title_index(db)
    try:
        for record in deduplicated.values():
            ingested.append(
                await _upsert_source_record(
                    db,
                    record,
                    retrieved_at=retrieval_time,
                    title_index=title_index,
                )
            )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    return ingested


def _outcome(
    source: SourceName,
    resource: str,
    params: Mapping[str, Any],
    *,
    retrieved_at: datetime,
    from_cache: bool,
    ingested: Sequence[IngestedSource],
) -> ConnectorOutcome:
    return ConnectorOutcome(
        source=source,
        resource=resource,
        params=dict(params),
        retrieved_at=retrieved_at,
        from_cache=from_cache,
        records=tuple(ingested),
    )


async def fetch_github_repository(
    db: AsyncSession,
    settings: Settings,
    http: ConnectorHttpClient,
    owner: object,
    repo: object,
    *,
    now: datetime | None = None,
) -> ConnectorOutcome:
    clean_owner, clean_repo = github.normalize_repository_ref(owner, repo)
    params = {"owner": clean_owner, "repository": clean_repo}
    token = _secret_value(settings.github_token)

    async def fetcher() -> dict[str, Any]:
        return await github.request_repository(http, clean_owner, clean_repo, token=token)

    cached = await get_or_fetch_parsed(
        db,
        settings,
        source=SourceName.GITHUB,
        resource="repositories.get",
        params=params,
        fetcher=fetcher,
        parser=github.parse_repository,
        now=now,
    )
    ingested = await ingest_records(db, [cached.parsed], retrieved_at=cached.fetched_at)
    return _outcome(
        SourceName.GITHUB,
        "repositories.get",
        params,
        retrieved_at=cached.fetched_at,
        from_cache=cached.from_cache,
        ingested=ingested,
    )


async def search_github_repositories(
    db: AsyncSession,
    settings: Settings,
    http: ConnectorHttpClient,
    query: object,
    *,
    limit: int = 10,
    now: datetime | None = None,
) -> ConnectorOutcome:
    clean_query = normalize_search_query(query)
    clean_limit = validate_limit(limit)
    fetch_limit = min(max(clean_limit * 4, 80), 100)
    params = {
        "query": github.build_github_project_query(clean_query, min_stars=15),
        "limit": clean_limit,
        "fetch_limit": fetch_limit,
        "project_only": True,
    }
    token = _secret_value(settings.github_token)

    async def fetcher() -> dict[str, Any]:
        payload = await github.request_repository_search(
            http,
            clean_query,
            limit=fetch_limit,
            token=token,
            project_only=True,
            min_stars=15,
        )
        filtered = [
            record
            for record in github.parse_repository_search(payload)
            if not github.is_non_project_record(record)
        ]
        # Fall back to no star floor if an ultra-niche query returned too few real repos.
        if len(filtered) < min(clean_limit, 4):
            broader = await github.request_repository_search(
                http,
                clean_query,
                limit=fetch_limit,
                token=token,
                project_only=True,
                min_stars=0,
            )
            return broader
        return payload

    def parse_results(payload: dict[str, Any]) -> list[NormalizedSourceRecord]:
        return [
            record
            for record in github.parse_repository_search(payload)
            if not github.is_non_project_record(record)
        ][:clean_limit]

    cached = await get_or_fetch_parsed(
        db,
        settings,
        source=SourceName.GITHUB,
        resource="repositories.search",
        params=params,
        fetcher=fetcher,
        parser=parse_results,
        now=now,
    )
    ingested = await ingest_records(db, cached.parsed, retrieved_at=cached.fetched_at)
    return _outcome(
        SourceName.GITHUB,
        "repositories.search",
        params,
        retrieved_at=cached.fetched_at,
        from_cache=cached.from_cache,
        ingested=ingested,
    )


async def fetch_arxiv_papers(
    db: AsyncSession,
    settings: Settings,
    http: ConnectorHttpClient,
    ids: object,
    *,
    now: datetime | None = None,
) -> ConnectorOutcome:
    clean_ids = arxiv.normalize_paper_ids(ids)
    params: dict[str, Any] = {"ids": clean_ids}

    async def fetcher() -> dict[str, Any]:
        return {"content": await arxiv.request_papers(http, clean_ids)}

    def parse_feed_payload(payload: dict[str, Any]) -> list[NormalizedSourceRecord]:
        content = payload.get("content")
        if not isinstance(content, str):
            raise payload_error("arXiv feed payload must contain a text 'content' field.")
        return arxiv.parse_feed(content)

    cached = await get_or_fetch_parsed(
        db,
        settings,
        source=SourceName.ARXIV,
        resource="papers.get",
        params=params,
        fetcher=fetcher,
        parser=parse_feed_payload,
        now=now,
    )
    ingested = await ingest_records(db, cached.parsed, retrieved_at=cached.fetched_at)
    return _outcome(
        SourceName.ARXIV,
        "papers.get",
        params,
        retrieved_at=cached.fetched_at,
        from_cache=cached.from_cache,
        ingested=ingested,
    )


async def search_arxiv_papers(
    db: AsyncSession,
    settings: Settings,
    http: ConnectorHttpClient,
    query: object,
    *,
    limit: int = 10,
    now: datetime | None = None,
) -> ConnectorOutcome:
    clean_query = normalize_search_query(query)
    clean_limit = validate_limit(limit)
    params = {"query": arxiv.build_arxiv_search_query(clean_query), "limit": clean_limit}

    async def fetcher() -> dict[str, Any]:
        return {
            "content": await arxiv.request_search(
                http,
                clean_query,
                limit=clean_limit,
                smart_query=True,
            )
        }

    def parse_feed_payload(payload: dict[str, Any]) -> list[NormalizedSourceRecord]:
        content = payload.get("content")
        if not isinstance(content, str):
            raise payload_error("arXiv feed payload must contain a text 'content' field.")
        return arxiv.parse_feed(content)[:clean_limit]

    cached = await get_or_fetch_parsed(
        db,
        settings,
        source=SourceName.ARXIV,
        resource="papers.search",
        params=params,
        fetcher=fetcher,
        parser=parse_feed_payload,
        now=now,
    )
    ingested = await ingest_records(db, cached.parsed, retrieved_at=cached.fetched_at)
    return _outcome(
        SourceName.ARXIV,
        "papers.search",
        params,
        retrieved_at=cached.fetched_at,
        from_cache=cached.from_cache,
        ingested=ingested,
    )


async def fetch_huggingface_resource(
    db: AsyncSession,
    settings: Settings,
    http: ConnectorHttpClient,
    resource_type: object,
    repo_id: object,
    *,
    now: datetime | None = None,
) -> ConnectorOutcome:
    typed_resource = huggingface.normalize_resource_type(resource_type)
    clean_repo_id = huggingface.normalize_repo_id(repo_id)
    plural = huggingface.resource_plural(typed_resource)
    resource = f"{plural}.get"
    params = {"resource": typed_resource, "repo_id": clean_repo_id}
    token = _secret_value(settings.huggingface_token)

    async def fetcher() -> dict[str, Any]:
        return await huggingface.request_resource(
            http,
            typed_resource,
            clean_repo_id,
            token=token,
        )

    def parse_resource_payload(payload: dict[str, Any]) -> NormalizedSourceRecord:
        return huggingface.parse_resource(payload, typed_resource)

    cached = await get_or_fetch_parsed(
        db,
        settings,
        source=SourceName.HUGGINGFACE,
        resource=resource,
        params=params,
        fetcher=fetcher,
        parser=parse_resource_payload,
        now=now,
    )
    ingested = await ingest_records(db, [cached.parsed], retrieved_at=cached.fetched_at)
    return _outcome(
        SourceName.HUGGINGFACE,
        resource,
        params,
        retrieved_at=cached.fetched_at,
        from_cache=cached.from_cache,
        ingested=ingested,
    )


async def search_huggingface_resources(
    db: AsyncSession,
    settings: Settings,
    http: ConnectorHttpClient,
    resource_type: object,
    query: object,
    *,
    limit: int = 10,
    now: datetime | None = None,
) -> ConnectorOutcome:
    typed_resource = huggingface.normalize_resource_type(resource_type)
    clean_query = normalize_search_query(query)
    clean_limit = validate_limit(limit)
    plural = huggingface.resource_plural(typed_resource)
    resource = f"{plural}.search"
    params = {
        "resource": typed_resource,
        "query": clean_query,
        "limit": clean_limit,
    }
    token = _secret_value(settings.huggingface_token)

    async def fetcher() -> dict[str, Any]:
        return {
            "items": await huggingface.request_search(
                http,
                typed_resource,
                clean_query,
                limit=clean_limit,
                token=token,
            )
        }

    def parse_search_payload(payload: dict[str, Any]) -> list[NormalizedSourceRecord]:
        items = payload.get("items")
        if not isinstance(items, list):
            raise payload_error("Hugging Face search payload must contain an 'items' array.")
        return huggingface.parse_resource_search(items, typed_resource)[:clean_limit]

    cached = await get_or_fetch_parsed(
        db,
        settings,
        source=SourceName.HUGGINGFACE,
        resource=resource,
        params=params,
        fetcher=fetcher,
        parser=parse_search_payload,
        now=now,
    )
    ingested = await ingest_records(db, cached.parsed, retrieved_at=cached.fetched_at)
    return _outcome(
        SourceName.HUGGINGFACE,
        resource,
        params,
        retrieved_at=cached.fetched_at,
        from_cache=cached.from_cache,
        ingested=ingested,
    )
