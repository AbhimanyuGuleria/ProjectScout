"""Run a local PostgreSQL 16 + pgvector server without Docker.

This is an optional development fallback for machines without Docker. It uses
the ``pgserver`` package bundled through the backend's ``localdb`` extra and
stores data in a local directory that is preserved between runs.

Setup (from the repository root):
    cd backend
    python -m uv sync --extra dev --extra localdb
    .\\.venv\\Scripts\\python.exe ..\\scripts\\local_db.py --data-dir D:\\Temp\\projectscout_pgdata

Then copy the printed DATABASE_URL into backend/.env (or set it in the shell)
and start the API. Press Ctrl+C to stop PostgreSQL gracefully.
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
import time
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a local PostgreSQL 16 + pgvector server for development.",
    )
    parser.add_argument(
        "--data-dir",
        default=os.getenv("PROJECTSCOUT_LOCALDB_DIR", ".local/pgdata"),
        help="Directory for PostgreSQL data (default: .local/pgdata or PROJECTSCOUT_LOCALDB_DIR).",
    )
    return parser.parse_args()


def main() -> int:
    try:
        import pgserver
    except ImportError:
        print(
            "pgserver is not installed. Run inside the backend environment:\n"
            "  python -m uv sync --extra dev --extra localdb",
            file=sys.stderr,
        )
        return 1

    args = parse_args()
    data_dir = Path(args.data_dir).expanduser().resolve()
    data_dir.mkdir(parents=True, exist_ok=True)

    try:
        # cleanup_mode="stop" stops PostgreSQL on exit but keeps the data directory.
        server = pgserver.get_server(data_dir, cleanup_mode="stop")
    except Exception as exc:  # pragma: no cover - depends on local environment
        print(f"Could not start local PostgreSQL: {exc}", file=sys.stderr)
        return 1

    # Set an event from termination signals so PostgreSQL is stopped cleanly on
    # Ctrl+C, Ctrl+Break, and SIGTERM.
    stop_event = threading.Event()

    def _request_stop(_signum: int, _frame: object) -> None:
        stop_event.set()

    for signal_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, signal_name, None)
        if sig is not None:
            signal.signal(sig, _request_stop)

    try:
        server.psql("CREATE EXTENSION IF NOT EXISTS vector;")
        uri = server.get_uri()
        async_uri = uri.replace("postgresql://", "postgresql+asyncpg://", 1)
        print(f"PostgreSQL 16 + pgvector is running (data: {data_dir})", flush=True)
        print(f"DATABASE_URL={async_uri}", flush=True)
        print("Press Ctrl+C to stop PostgreSQL. Data is preserved for the next run.", flush=True)
        while not stop_event.is_set():
            time.sleep(0.5)
        print("\nStopping local PostgreSQL...", flush=True)
        return 0
    except KeyboardInterrupt:
        print("\nStopping local PostgreSQL...", flush=True)
        return 0
    finally:
        server.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
