"""Command-line utilities for local development and operations."""

import argparse
import asyncio
import json
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from app.connectors.base import ConnectorError, ConnectorHttpClient
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.seed import seed_taxonomy
from app.db.session import (
    check_database_ready,
    create_session_factory,
    dispose_engine,
    get_engine,
)
from app.services import connectors as connector_service
from app.services.embeddings import (
    EmbeddingError,
    backfill_project_embeddings,
    get_embedding_provider,
)
from app.services.enrichment import enrich_projects
from app.services.jobs import enqueue_job, job_to_dict


def _error_payload(code: str, message: str, details: object | None = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return {"error": error}


def _print_exception_error(exc: ConnectorError | AppError | EmbeddingError) -> int:
    details: object | None = None
    if isinstance(exc, ConnectorError):
        if exc.retry_after_seconds is not None:
            details = {"retry_after_seconds": exc.retry_after_seconds}
    elif isinstance(exc, AppError):
        details = exc.details
    print(json.dumps(_error_payload(exc.code, exc.message, details)))
    return 1


async def _check_db() -> int:
    try:
        readiness = await check_database_ready()
        payload = {
            "database": "ok" if readiness.database else "unavailable",
            "pgvector": "ok" if readiness.pgvector else "unavailable",
            "pgvector_version": readiness.pgvector_version,
            "error": readiness.error,
        }
        print(json.dumps(payload))
        return 0 if readiness.database and readiness.pgvector else 1
    finally:
        await dispose_engine()


async def _seed_taxonomy() -> int:
    try:
        session_factory = create_session_factory(get_engine())
        async with session_factory() as session:
            summary = await seed_taxonomy(session)
        print(json.dumps(summary.as_dict()))
        return 0
    finally:
        await dispose_engine()


async def _run_fetch(args: argparse.Namespace) -> int:
    settings = get_settings()
    http = ConnectorHttpClient.from_settings(settings)
    try:
        session_factory = create_session_factory(get_engine())
        async with session_factory() as session:
            if args.fetch_source == "github":
                outcome = await connector_service.fetch_github_repository(
                    session,
                    settings,
                    http,
                    args.owner,
                    args.repo,
                )
            elif args.fetch_source == "arxiv":
                outcome = await connector_service.fetch_arxiv_papers(
                    session,
                    settings,
                    http,
                    args.ids,
                )
            elif args.fetch_source == "huggingface":
                outcome = await connector_service.fetch_huggingface_resource(
                    session,
                    settings,
                    http,
                    args.resource,
                    args.repo_id,
                )
            else:
                print(json.dumps(_error_payload("VALIDATION_ERROR", "Unknown fetch source.")))
                return 2
        print(json.dumps(outcome.as_dict()))
        return 0
    except (ConnectorError, AppError) as exc:
        return _print_exception_error(exc)
    finally:
        await http.aclose()
        await dispose_engine()


async def _run_search(args: argparse.Namespace) -> int:
    settings = get_settings()
    http = ConnectorHttpClient.from_settings(settings)
    try:
        session_factory = create_session_factory(get_engine())
        async with session_factory() as session:
            if args.search_source == "github":
                outcome = await connector_service.search_github_repositories(
                    session,
                    settings,
                    http,
                    args.query,
                    limit=args.limit,
                )
            elif args.search_source == "arxiv":
                outcome = await connector_service.search_arxiv_papers(
                    session,
                    settings,
                    http,
                    args.query,
                    limit=args.limit,
                )
            elif args.search_source == "huggingface":
                outcome = await connector_service.search_huggingface_resources(
                    session,
                    settings,
                    http,
                    args.resource,
                    args.query,
                    limit=args.limit,
                )
            else:
                print(json.dumps(_error_payload("VALIDATION_ERROR", "Unknown search source.")))
                return 2
        print(json.dumps(outcome.as_dict()))
        return 0
    except (ConnectorError, AppError) as exc:
        return _print_exception_error(exc)
    finally:
        await http.aclose()
        await dispose_engine()


async def _run_embed(args: argparse.Namespace) -> int:
    settings = get_settings()
    project_ids: list[UUID] | None = None
    if args.project:
        try:
            project_ids = [UUID(value) for value in args.project]
        except ValueError:
            print(
                json.dumps(
                    _error_payload(
                        "VALIDATION_ERROR",
                        "--project values must be valid UUIDs.",
                    )
                )
            )
            return 1
    try:
        provider = get_embedding_provider(settings)
        session_factory = create_session_factory(get_engine())
        async with session_factory() as session:
            summary = await backfill_project_embeddings(
                session,
                settings,
                provider,
                project_ids=project_ids,
                limit=args.limit,
                force=args.force,
            )
        print(json.dumps(summary.as_dict()))
        return 0
    except EmbeddingError as exc:
        return _print_exception_error(exc)
    except ValueError as exc:
        print(json.dumps(_error_payload("VALIDATION_ERROR", str(exc))))
        return 1
    finally:
        await dispose_engine()


async def _run_enrich(args: argparse.Namespace) -> int:
    project_ids: list[UUID] | None = None
    if args.project:
        try:
            project_ids = [UUID(raw) for raw in args.project]
        except ValueError:
            print(
                json.dumps(
                    _error_payload(
                        "VALIDATION_ERROR",
                        "--project values must be valid UUIDs.",
                    )
                )
            )
            return 1
    try:
        session_factory = create_session_factory(get_engine())
        async with session_factory() as session:
            summary = await enrich_projects(
                session,
                project_ids=project_ids,
                limit=args.limit,
                force=args.force,
            )
        print(json.dumps(summary.to_dict()))
        return 0
    finally:
        await dispose_engine()


_DEFAULT_PREFILL_QUERIES = (
    "machine learning",
    "computer vision",
    "web application",
    "data science",
)


async def _run_prefill(args: argparse.Namespace) -> int:
    """Populate the catalog from live sources, then enrich and embed its projects."""
    settings = get_settings()
    http = ConnectorHttpClient.from_settings(settings)
    queries = list(args.query) if args.query else list(_DEFAULT_PREFILL_QUERIES)
    limit = args.limit
    ingested_ids: dict[UUID, None] = {}
    errors: list[dict[str, str]] = []
    searches: list[dict[str, Any]] = []
    try:
        session_factory = create_session_factory(get_engine())
        async with session_factory() as session:

            async def run_one(source: str, label: str, awaitable: Any) -> None:
                try:
                    outcome = await awaitable
                except (ConnectorError, AppError) as exc:
                    errors.append({"source": label, "code": exc.code, "message": exc.message})
                    return
                searches.append(
                    {
                        "source": label,
                        "query": source,
                        "count": len(outcome.records),
                        "from_cache": outcome.from_cache,
                    }
                )
                for record in outcome.records:
                    ingested_ids[record.project_id] = None

            for query in queries:
                await run_one(
                    query,
                    "github",
                    connector_service.search_github_repositories(
                        session, settings, http, query, limit=limit
                    ),
                )
                await run_one(
                    query,
                    "arxiv",
                    connector_service.search_arxiv_papers(
                        session, settings, http, query, limit=limit
                    ),
                )
                for resource in ("model", "dataset"):
                    await run_one(
                        query,
                        f"huggingface:{resource}",
                        connector_service.search_huggingface_resources(
                            session, settings, http, resource, query, limit=limit
                        ),
                    )

            project_ids = list(ingested_ids)
            enrichment: dict[str, Any] | None = None
            embeddings: dict[str, Any] | None = None
            if project_ids:
                summary = await enrich_projects(session, project_ids=project_ids)
                enrichment = summary.to_dict()
                try:
                    provider = get_embedding_provider(settings)
                    embedded = await backfill_project_embeddings(
                        session,
                        settings,
                        provider,
                        project_ids=project_ids,
                        limit=min(500, len(project_ids)),
                    )
                    embeddings = embedded.as_dict()
                except EmbeddingError as exc:
                    embeddings = {"error": exc.code, "message": exc.message}
        payload = {
            "queries": queries,
            "searches": searches,
            "projects_found": len(ingested_ids),
            "project_ids": [str(project_id) for project_id in ingested_ids],
            "enrichment": enrichment,
            "embeddings": embeddings,
            "errors": errors,
        }
        print(json.dumps(payload))
        if errors and not ingested_ids:
            return 1
        return 0
    finally:
        await http.aclose()
        await dispose_engine()


async def _run_enqueue(args: argparse.Namespace) -> int:
    try:
        try:
            decoded = json.loads(args.payload)
        except json.JSONDecodeError:
            print(json.dumps(_error_payload("VALIDATION_ERROR", "--payload must be valid JSON.")))
            return 1
        if not isinstance(decoded, dict):
            print(
                json.dumps(_error_payload("VALIDATION_ERROR", "--payload must be a JSON object."))
            )
            return 1
        payload: Mapping[str, Any] = decoded
        try:
            session_factory = create_session_factory(get_engine())
            async with session_factory() as session:
                job, created = await enqueue_job(
                    session,
                    args.job_type,
                    payload,
                    idempotency_key=args.idempotency_key,
                    priority=args.priority,
                    max_attempts=args.max_attempts,
                )
            output = job_to_dict(job)
            output["created"] = created
            print(json.dumps(output))
            return 0
        except AppError as exc:
            return _print_exception_error(exc)
    finally:
        await dispose_engine()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="projectscout",
        description="ProjectScout backend CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser(
        "check-db",
        help="Verify database connectivity and pgvector availability.",
    )
    subparsers.add_parser(
        "seed-taxonomy",
        help="Idempotently seed canonical academic branches, domains, categories, and skills.",
    )

    fetch_parser = subparsers.add_parser(
        "fetch",
        help="Fetch one source record, normalize it, and upsert it into the catalog.",
    )
    fetch_subparsers = fetch_parser.add_subparsers(dest="fetch_source", required=True)
    github_fetch = fetch_subparsers.add_parser("github", help="Fetch a GitHub repository.")
    github_fetch.add_argument("owner")
    github_fetch.add_argument("repo")
    arxiv_fetch = fetch_subparsers.add_parser("arxiv", help="Fetch arXiv papers by ID.")
    arxiv_fetch.add_argument("ids", nargs="+")
    hf_fetch = fetch_subparsers.add_parser(
        "huggingface",
        help="Fetch a Hugging Face model, dataset, or space.",
    )
    hf_fetch.add_argument("resource", choices=["model", "dataset", "space"])
    hf_fetch.add_argument("repo_id")

    search_parser = subparsers.add_parser(
        "search",
        help="Search a source API, normalize results, and upsert them into the catalog.",
    )
    search_subparsers = search_parser.add_subparsers(dest="search_source", required=True)
    github_search = search_subparsers.add_parser("github", help="Search GitHub repositories.")
    github_search.add_argument("query")
    github_search.add_argument("--limit", type=int, default=10)
    arxiv_search = search_subparsers.add_parser("arxiv", help="Search arXiv papers.")
    arxiv_search.add_argument("query")
    arxiv_search.add_argument("--limit", type=int, default=10)
    hf_search = search_subparsers.add_parser(
        "huggingface",
        help="Search Hugging Face models, datasets, or spaces.",
    )
    hf_search.add_argument("query")
    hf_search.add_argument("--resource", choices=["model", "dataset", "space"], default="model")
    hf_search.add_argument("--limit", type=int, default=10)

    embed_parser = subparsers.add_parser(
        "embed",
        help="Backfill missing or stale project embeddings and print a JSON summary.",
    )
    embed_parser.add_argument(
        "--project",
        action="append",
        metavar="UUID",
        help="Embed only this project ID (repeatable).",
    )
    embed_parser.add_argument("--limit", type=int, default=100)
    embed_parser.add_argument("--force", action="store_true")

    enrich_parser = subparsers.add_parser(
        "enrich",
        help="Apply deterministic taxonomy tags and heuristic estimates to stored projects.",
    )
    enrich_parser.add_argument(
        "--project",
        action="append",
        metavar="UUID",
        help="Enrich only this project ID (repeatable).",
    )
    enrich_parser.add_argument("--limit", type=int, default=100)
    enrich_parser.add_argument("--force", action="store_true")

    prefill_parser = subparsers.add_parser(
        "prefill",
        help="Search GitHub, arXiv, and Hugging Face, then enrich and embed the catalog.",
    )
    prefill_parser.add_argument(
        "--query",
        action="append",
        help="Search phrase to run against every source (repeatable).",
    )
    prefill_parser.add_argument("--limit", type=int, default=5)

    enqueue_parser = subparsers.add_parser(
        "enqueue",
        help="Enqueue a durable worker job and print its JSON representation.",
    )
    enqueue_parser.add_argument("job_type")
    enqueue_parser.add_argument("--payload", default="{}")
    enqueue_parser.add_argument("--idempotency-key")
    enqueue_parser.add_argument("--priority", type=int, default=0)
    enqueue_parser.add_argument("--max-attempts", type=int, default=3)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "check-db":
        return asyncio.run(_check_db())
    if args.command == "seed-taxonomy":
        return asyncio.run(_seed_taxonomy())
    if args.command == "fetch":
        return asyncio.run(_run_fetch(args))
    if args.command == "search":
        return asyncio.run(_run_search(args))
    if args.command == "embed":
        return asyncio.run(_run_embed(args))
    if args.command == "enrich":
        return asyncio.run(_run_enrich(args))
    if args.command == "prefill":
        return asyncio.run(_run_prefill(args))
    if args.command == "enqueue":
        return asyncio.run(_run_enqueue(args))

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
