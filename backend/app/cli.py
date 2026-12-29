"""Command-line utilities for local development and operations."""

import argparse
import asyncio
import json
from collections.abc import Sequence

from app.db.session import check_database_ready, dispose_engine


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
    args = parser.parse_args(argv)

    if args.command == "check-db":
        return asyncio.run(_check_db())

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
