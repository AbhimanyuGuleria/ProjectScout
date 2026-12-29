# Deployment Guide

**Status:** Phase 1 provides local Docker Compose assets, a backend image, a
Vercel-ready Next.js frontend, and a CI skeleton. Production hardening and
release automation are Phase 10. This guide distinguishes what exists now from
the approved production direction.

## 1. Target Topologies

| Environment | Frontend | API | Worker | Database |
| --- | --- | --- | --- | --- |
| Local with Docker | `npm run dev` on host (`http://localhost:3000`) | Compose `api` (`http://localhost:8000`) | Compose `worker` | Compose `db` (`pgvector/pgvector:pg16`) |
| Local without Docker (optional fallback) | `npm run dev` on host | `uvicorn` in backend venv | `python -m app.worker` in backend venv | `pgserver` PostgreSQL 16 + pgvector |
| Production direction | Vercel | Docker-hosted FastAPI over HTTPS | Same image, worker command | Managed PostgreSQL with pgvector |

In every topology, the browser talks only to the Next.js origin. `/api/v1/*` is
forwarded to FastAPI so cookies remain first-party and the backend origin is not
part of browser configuration.

## 2. Environment Variables

### Root `.env` (Compose defaults; copied from `.env.example`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `POSTGRES_USER` | `projectscout` | Local database user. |
| `POSTGRES_PASSWORD` | `projectscout` | Local development password only. |
| `POSTGRES_DB` | `projectscout` | Local database name. |
| `POSTGRES_PORT` | `5432` | Host port for PostgreSQL. |
| `API_PORT` | `8000` | Host port for FastAPI. |

### Backend environment (`.env` in `backend/` or platform env)

| Variable | Default | Notes |
| --- | --- | --- |
| `APP_ENV` | `development` | `development`, `test`, or `production`. |
| `DEBUG` | `false` | Keep false in production. |
| `LOG_LEVEL` | `INFO` | Console logs in development, JSON logs otherwise. |
| `DATABASE_URL` | local Compose URL | `postgres://`, `postgresql://`, or `postgresql+asyncpg://`; normalized to asyncpg. |
| `CORS_ORIGINS` | local frontend origins | JSON array or comma-separated origins. |

Phase 4+ adds source/API keys and AI provider settings. They must be documented
in `.env.example` with placeholders when introduced and stored only in server
environment/secrets.

### Frontend environment (`frontend/.env.local` or Vercel env)

| Variable | Default | Notes |
| --- | --- | --- |
| `BACKEND_URL` | `http://localhost:8000` | Server-side FastAPI base URL used by Next.js rewrites. Must be an absolute HTTP(S) base URL without credentials, path, query, or hash. Never prefixed with `NEXT_PUBLIC_`. |

Next.js compiles rewrites into the build output. Set `BACKEND_URL` **before**
`npm run build` and rebuild after changing it.

## 3. Local Development with Docker Compose

Prerequisites: Docker Desktop (on Windows, WSL2 integration preferred) and
Node.js 20.9+ with npm. Python 3.12 + uv are needed only for host-side backend
checks.

```powershell
# 1. Create Compose environment file (safe local defaults)
Copy-Item .env.example .env

# 2. Build and start PostgreSQL + pgvector, API, and worker
docker compose up --build

# 3. In a second terminal, configure and start the frontend
Set-Location frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

Open `http://localhost:3000` for the live readiness page. Other checks:

```powershell
# API health and readiness directly
Invoke-RestMethod http://localhost:8000/api/v1/health
Invoke-RestMethod http://localhost:8000/api/v1/ready

# Through the Next.js proxy (same-origin browser path)
Invoke-RestMethod http://localhost:3000/api/v1/ready

# Swagger UI
Start-Process http://localhost:8000/docs

# Worker heartbeat logs (Phase 1 worker registers no job handlers)
docker compose logs -f worker
```

Compose behavior:

- `db` uses `pgvector/pgvector:pg16`, stores data in the `postgres_data` volume,
  and runs `infra/postgres/init/001_extensions.sql` only when initializing a
  fresh volume. That script creates the `vector` extension.
- `api` waits for a healthy `db`, mounts `backend/app` read-only, and runs
  Uvicorn with `--reload` for local development.
- `api` and `worker` share the backend image and both get the Compose
  `DATABASE_URL`.
- To reset the local database (destructive): `docker compose down -v`.
- The frontend is not a Compose service in Phase 1; it runs on the host or on
  Vercel.

`scripts/dev_bootstrap.ps1` can copy env files and install locked backend and
frontend dependencies before starting the services:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev_bootstrap.ps1
```

## 4. Optional Docker-less Local Fallback

When Docker is unavailable, use the backend `localdb` extra, which bundles
PostgreSQL 16 and pgvector through `pgserver`. This is intended for local
development and verification only. Requires Python 3.12 (the `pgserver`
Windows wheel is not published for Python 3.13).

```powershell
# PowerShell example from repository root
python -m uv python install 3.12
Set-Location backend
python -m uv sync --extra dev --extra localdb

# Start PostgreSQL + pgvector; data directory is preserved across runs.
# Choose a folder on a drive with sufficient free space.
.\.venv\Scripts\python.exe ..\scripts\local_db.py --data-dir D:\Temp\projectscout_pgdata
```

The helper prints a line such as
`DATABASE_URL=postgresql+asyncpg://postgres:@127.0.0.1:<port>/postgres`.
Use that URL in a second terminal (environment variable overrides `.env`):

```powershell
Set-Location backend
$env:DATABASE_URL = "postgresql+asyncpg://postgres:@127.0.0.1:<port>/postgres"
.\.venv\Scripts\python.exe -m app.cli check-db
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a third terminal start the frontend (`cd frontend; npm run dev`). `local_db.py`
creates the `vector` extension automatically and stops PostgreSQL cleanly on
Ctrl+C while keeping data in the chosen directory. Do not use this fallback for
production.

## 5. Production Direction (Phase 10 hardens and automates this)

### Frontend on Vercel

- Project root directory: `frontend`.
- Install command: `npm ci`; build command: `npm run build`.
- Environment variable: `BACKEND_URL=https://<api-host>` (placeholder; set per
  environment before building). Never expose backend secrets.
- Optional custom domain and HTTPS are handled by Vercel.
- Rewrites proxy `/api/v1/*` to the API origin; cookies stay first-party from
  the browser's perspective.

### FastAPI and worker containers

- Build from `backend/Dockerfile` (Python 3.12 slim, non-root user).
- API command (production): `uvicorn app.main:app --host 0.0.0.0 --port 8000`
  (add proxy headers/TLS termination at the platform or reverse proxy).
- Worker command: `python -m app.worker`.
- Do not mount source or enable `--reload` in production.
- Configure liveness probe `/health` and readiness probe `/ready`; readiness
  must fail if PostgreSQL/pgvector is unavailable.
- Run one worker or several; job claiming is designed for concurrency. Worker
  and API share the same image version.

### Managed PostgreSQL with pgvector

- Enable the `vector` extension during database provisioning (or run
  `CREATE EXTENSION IF NOT EXISTS vector;` as a privileged setup step).
- Use TLS, least-privilege application role, automated backups, and
  point-in-time recovery.
- From Phase 2, run `alembic upgrade head` as a controlled release step before
  rolling out API/worker versions that depend on new schema.
- Connection URL may be `postgresql://...`; the app normalizes it to asyncpg.
  Hosted providers often require SSL parameters; configure them in
  `DATABASE_URL` without committing real credentials.

### Secrets and configuration

- Store production secrets in the hosting platform's secret manager; never in
  git, images, or frontend env.
- Set `APP_ENV=production` (JSON logs, no debug), explicit `CORS_ORIGINS`, and
  `LOG_LEVEL=INFO`.
- Rotate database and provider credentials on a schedule and after suspected
  exposure.

### Observability and operations

- Collect stdout JSON logs (request ID, status, duration, worker job events).
- Track readiness failures, 5xx rate, latency, and worker backlog.
- Phase 2+ will add job lifecycle logging; Phase 9 adds evaluation reporting;
  Phase 10 adds dashboards/alerts, backup restore tests, and deployment
  automation.

## 6. CI/CD Skeleton

`.github/workflows/ci.yml` runs on pushes to `main` and pull requests:

1. **Backend:** Python 3.12, `uv sync --locked --extra dev`, Ruff lint/format
   check, mypy, unit tests, and integration tests against a
   `pgvector/pgvector:pg16` service container.
2. **Frontend:** Node 22, `npm ci`, ESLint, `npm run typecheck` (`next typegen && tsc --noEmit`), production build.
3. **Compose config:** `docker compose config --quiet`.

Deployment jobs are intentionally not configured in Phase 1.

## 7. Phase 1 Deployment Limitations

- Docker Compose was syntax-checked where tooling allowed, but the local
  verification machine had no Docker CLI/daemon, so Compose runtime behavior
  (image pulls, container health, volume init) has **not** been executed there.
  CI includes Compose configuration validation; a Docker-capable host should run
  `docker compose up --build` before relying on the Compose path.
- The verified local stack used `pgserver` (PostgreSQL 16.2, pgvector 0.6.2)
  instead of the Compose image; results are recorded in [progress.md](progress.md).
- No Alembic migrations, schema tables, auth, source connectors, or AI provider
  configuration exist yet.
- Frontend unit/E2E test frameworks and production security headers are not set
  up yet.
