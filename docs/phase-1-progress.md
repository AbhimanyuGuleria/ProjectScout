# Phase 1 Progress and Verification (Archived)

> **Archived record:** this document preserves the Phase 1 verification record
> as committed in `a05f53c`. Current project status is tracked in
> [progress.md](progress.md).

**Date:** 2026-12-29
**Phase:** 1 — Repository/environment foundation
**Status:** Complete for implementation and local readiness; Compose runtime
execution is the single documented environment-limited gap (Docker absent on the
verification machine).

Phase 2 has **not** started.

## 1. Deliverables Checklist

- [x] Git repository initialized on `main`; `.gitignore`, `.editorconfig`, root
      `.env.example`, and README.
- [x] FastAPI application foundation: settings, structured logging, request IDs,
      CORS allowlist, uniform error envelope, sanitized unhandled errors, app
      factory, versioned router.
- [x] Liveness and readiness endpoints: `/health`, `/ready`, `/api/v1/health`,
      `/api/v1/ready`; readiness verifies PostgreSQL connectivity and the
      `vector` extension.
- [x] Operational CLI: `python -m app.cli check-db`.
- [x] Worker skeleton: `python -m app.worker` logs startup, honest
      “no job handlers yet” notice, and DB/pgvector heartbeat. Job loop is
      intentionally Phase 2/4.
- [x] Backend tests: config, request ID validation/echo, error envelope,
      CORS, sanitized exceptions, OpenAPI, readiness states; integration tests
      for PostgreSQL/pgvector and cosine query.
- [x] Backend packaging: Python 3.12, `pyproject.toml`, `uv.lock`, optional
      `dev` and `localdb` extras, non-root `Dockerfile`, `.dockerignore`.
- [x] Next.js 16 / React 19 / TypeScript / Tailwind 4 foundation with
      server-only `BACKEND_URL`, `/api/v1/*` rewrite, live Phase 1 status page,
      functional refresh control, icon, metadata, and responsive layout.
- [x] PostgreSQL + pgvector Compose stack (`db`, `api`, `worker`), named volume,
      health checks, init script enabling `vector`.
- [x] GitHub Actions CI skeleton: backend lint/format/types/unit/integration
      with `pgvector/pgvector:pg16`, frontend lint/types/build, Compose config
      validation.
- [x] Developer scripts: `scripts/dev_bootstrap.ps1` and optional
      `scripts/local_db.py` (pgserver fallback).
- [x] Documentation: approved plan, architecture, database, API, AI/ML,
      evaluation, security, deployment, 4 Mermaid diagrams, progress.
- [ ] Compose runtime (`docker compose up --build`) on a Docker-capable host —
      **not verified on this machine** because Docker CLI/daemon is absent.
      Compose YAML parsed successfully; CI includes `docker compose config --quiet`.
      Follow-up: run Compose once on Docker Desktop/WSL2 or let CI/deployment
      verify image pulls, health checks, and DB volume initialization.

## 2. Environment Used

| Item | Value |
| --- | --- |
| OS / shell | Windows, PowerShell |
| Node / npm | Node `v26.3.1`, npm `11.16.0` |
| Python tooling | Global Python 3.13.5; `uv 0.14.0` via `python -m uv`; project venv Python **3.12.16** |
| Backend dependencies | 49 packages resolved in `backend/uv.lock`; dev extras + `pgserver 0.1.4` for local DB |
| Docker | **Not installed**; WSL2 Ubuntu existed without Docker, sudo unavailable; Docker Desktop not present |
| Local DB fallback | `pgserver 0.1.4` bundling **PostgreSQL 16.2** with **pgvector 0.6.2** (data directories placed on D: because C: had ~20 MB free before cache cleanup) |
| Browser verification | Headless Chrome against built Next.js server |

C: drive cleanup note: npm, pip, and uv caches were cleared to free space
(bringing free space to roughly 3.8 GB) before initializing local PostgreSQL.

## 3. Verification Results

### Backend

| Check | Result |
| --- | --- |
| `python -m uv lock --check` | PASS — lockfile up to date, 49 packages resolved. |
| `python -m uv sync --locked --extra dev --dry-run` | PASS — locked environment consistent (would remove `localdb` packages and reinstall the project package). |
| `.\.venv\Scripts\ruff.exe check .` | PASS — all checks passed. |
| `.\.venv\Scripts\ruff.exe format --check .` | PASS — 28 files already formatted. |
| `.\.venv\Scripts\mypy.exe app` | PASS — no issues in 20 source files (strict mode). |
| `.\.venv\Scripts\pytest.exe tests/unit -q` | PASS — **24 passed**. |
| `TEST_DATABASE_URL=... .\.venv\Scripts\pytest.exe tests/integration -q` | PASS — **2 passed** against PostgreSQL 16.2 + pgvector 0.6.2: readiness reports extension; `<=>` cosine nearest-neighbor query returns expected row. |
| `DATABASE_URL=... python -m app.cli check-db` | PASS — `{"database": "ok", "pgvector": "ok", "pgvector_version": "0.6.2", "error": null}`, exit 0. |
| `DATABASE_URL=... python -m app.worker` | PASS — started, emitted `worker.job_loop_pending` (no handlers yet) and `worker.heartbeat database=ok pgvector_version=0.6.2`; remained alive until stopped. |
| `uvicorn app.main:app --host 127.0.0.1 --port 8000` + direct `GET /api/v1/ready` | PASS — HTTP 200 `{"status":"ready","checks":{"database":"ok","pgvector":"ok"},"pgvector_version":"0.6.2","detail":null}`. |
| Stop PostgreSQL, then direct `GET /api/v1/ready` | PASS — HTTP 503 `{"status":"not_ready",...,"detail":"database_unavailable"}`. |

### Frontend

| Check | Result |
| --- | --- |
| `npm run lint` | PASS — no ESLint errors. |
| `npm run typecheck` (`next typegen && tsc --noEmit`) | PASS — no TypeScript errors, including on a clean `.next` directory. |
| `npm run build` | PASS — Next.js 16.5.3 (Turbopack, Cache Components enabled); `/` prerendered as static content. |
| `npm run start` on `127.0.0.1:3000` with compiled default `BACKEND_URL` | PASS — server ready. |
| `GET http://127.0.0.1:3000/api/v1/health` with `X-Request-ID: verify-proxy-1` | PASS — 200, header echoed by FastAPI through the proxy; body `ProjectScout API`, `0.1.0`, `development`. |
| `GET http://127.0.0.1:3000/api/v1/ready` (DB up) | PASS — 200 forwarded from FastAPI with pgvector `0.6.2`. |
| `GET http://127.0.0.1:3000/api/v1/does-not-exist` | PASS — 404 through proxy with `NOT_FOUND` error envelope and request ID. |
| `GET http://127.0.0.1:3000/api/v1/ready` (PostgreSQL stopped) | PASS — 503 forwarded with `database_unavailable`. |
| Headless Chrome render, DB up | PASS — page title/copy/status card rendered; live states showed Web application Operational, API service Operational (`v0.1.0 · development`), PostgreSQL + pgvector Operational (`pgvector 0.6.2`), and “Last checked at …”. |
| Headless Chrome render, PostgreSQL stopped | PASS — status card showed Web application Operational, API service Operational, PostgreSQL + pgvector **Degraded** with “PostgreSQL is unreachable from the API.” and `HTTP 503 · database_unavailable`. |

### Infrastructure and scripts

| Check | Result |
| --- | --- |
| `docker-compose.yml` YAML parse | PASS — valid YAML mapping (not a Compose runtime test). |
| `.github/workflows/ci.yml` YAML parse | PASS — valid YAML mapping. GitHub Actions execution is not yet observed because no remote/run exists. |
| `scripts/dev_bootstrap.ps1` | PASS — PowerShell parser found no syntax errors; `-SkipBackend -SkipFrontend` executed, created env files from examples, and printed next steps. Full dependency reinstall branches were not re-run end to end (backend install and initial frontend install were performed directly); they invoke `python -m uv sync --locked --extra dev` and `npm ci`. |
| `scripts/local_db.py` | PASS — started pgserver in a temp data directory, printed asyncpg URL, accepted asyncpg query showing `vector=0.6.2`, stopped gracefully on control signal (`rc=0`), closed port, and preserved the data directory. |
| Secret scan by construction | PASS — only `.env.example` placeholders/defaults are tracked; generated `.env` files are gitignored; no API keys exist. |

### Compose runtime limitation

This machine has no Docker CLI or daemon. Therefore the following were **not**
executed locally:

- `docker compose up --build`
- pulling `pgvector/pgvector:pg16`
- container health checks for `db` and `api`
- named volume initialization with `infra/postgres/init/001_extensions.sql`
- worker container startup

These remain the only Phase 1 items not proven by execution. The SQL init file
(`CREATE EXTENSION IF NOT EXISTS vector;`), backend Dockerfile, Compose topology,
and health-check commands were reviewed; CI includes `docker compose config --quiet`,
and the API/DB/pgvector behavior was verified against a real local PostgreSQL 16
+ pgvector instance. Run `docker compose up --build` on a Docker Desktop/WSL2 host
before depending on the Compose path.

## 4. Bugs Found and Fixed During Verification

- Pydantic-settings tried to JSON-decode `CORS_ORIGINS` before the field
  validator saw comma-separated values; fixed with `Annotated[list[str], NoDecode]`
  plus explicit JSON/comma parsing and malformed JSON rejection test.
- `pgcrypto` and `citext` were removed from the Phase 1 extension script because
  the fallback pgserver build did not ship their control files, and PostgreSQL 16
  provides `gen_random_uuid()` natively; only `vector` is required by design.
- Initial local integration test used nested transactions incorrectly; simplified
  to a single connection transaction that creates a temporary `vector(3)` table,
  inserts vectors, and asserts the nearest cosine neighbor.
- pytest-asyncio default fixture loop scope warning was resolved by setting
  `asyncio_default_fixture_loop_scope = "function"`.
- Ruff SIM105/I001 findings were fixed (`contextlib.suppress`, import sorting).

## 5. Phase 2 Entry Gate

Phase 2 (backend foundation: SQLAlchemy models, Alembic migrations, auth,
profile/taxonomy services) must wait for user review of Phase 1. When approved,
start from the approved 30-table schema in [database.md](database.md) and the
planned API surface in [api.md](api.md), add migrations first, and preserve the
provenance/AI-output rules.
