"""Background worker entrypoint.

Phase 1 provides only a database connectivity heartbeat. Phase 2 adds the
``jobs`` table and ORM model; the job-claiming loop and handlers arrive with
source connectors and retrieval in later phases.
"""

import asyncio
import contextlib

import structlog

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import check_database_ready, dispose_engine

HEARTBEAT_SECONDS = 30


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings)
    logger = structlog.get_logger("projectscout.worker")
    logger.info("worker.started", environment=settings.app_env)
    logger.info(
        "worker.job_loop_pending",
        message="No job handlers are registered yet; heartbeat only.",
    )
    try:
        while True:
            readiness = await check_database_ready()
            if readiness.database and readiness.pgvector:
                logger.info(
                    "worker.heartbeat",
                    database="ok",
                    pgvector_version=readiness.pgvector_version,
                )
            else:
                logger.warning(
                    "worker.heartbeat_degraded",
                    database="ok" if readiness.database else "unavailable",
                    pgvector="ok" if readiness.pgvector else "unavailable",
                    error=readiness.error,
                )
            await asyncio.sleep(HEARTBEAT_SECONDS)
    finally:
        await dispose_engine()


def main() -> None:
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(run_worker())


if __name__ == "__main__":
    main()
