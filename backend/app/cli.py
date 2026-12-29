"""Command-line utilities for local development and operations."""

import argparse
import asyncio
import json
from collections.abc import Sequence

from app.db.seed import seed_taxonomy
from app.db.session import (
    check_database_ready,
    create_session_factory,
    dispose_engine,
    get_engine,
)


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


def main(argv: Sequence[str] | None = None) -> int:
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
    args = parser.parse_args(argv)

    if args.command == "check-db":
        return asyncio.run(_check_db())
    if args.command == "seed-taxonomy":
        return asyncio.run(_seed_taxonomy())

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
