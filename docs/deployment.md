# Deployment Guide

**Status:** Phase 2 provides local Docker Compose assets (including a one-shot
`migrate` service that runs Alembic and taxonomy seeding), a backend image
containing the migration environment, a Vercel-ready Next.js frontend, a CI
skeleton, and database-backed auth configuration. Production hardening,
email delivery, observability, and release automation are later-phase work
(Phase 10). This guide distinguishes what exists now from the approved
production direction.

## 1. Target Topologies

| Environment | Frontend | API | Worker | Database |
| --- | --- | --- | --- | --- |
| Local with Docker | `npm run dev` on host (`http://localhost:3000`) | Compose `api` (`http://localhost:8000`) after one-shot `migrate` | Compose `worker` after `migrate` | Compose `db` (`pgvector/pgvector:pg16`) |
| Local without Docker (optional fallback) | `npm run dev` on host | `alembic upgrade head` + `seed-taxonomy`, then `uvicorn` in backend venv | `python -m app.worker` in backend venv | `pgserver` PostgreSQL 16 + pgvector |
| Production direction | Vercel | Docker-hosted FastAPI over HTTPS | Same image, worker command | Managed PostgreSQL with pgvector |

In every topology, the browser talks only to the Next.js origin. `/api/v1/*` is
forwarded to FastAPI so cookies remain first-party from the browser's
perspective and the backend origin is not part of browser configuration.

## 2. Environment Variables

### Root `.env` (Compose defaults; copied from `.env.example`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `POSTGRES_USER` | `projectscout` | Local database user. |
| `POSTGRES_PASSWORD` | `projectscout` | Local development password only. |
| `POSTGRES_DB` | `projectscout` | Local database name. |
| `POSTGRES_PORT` | `5432` | Host port for PostgreSQL. |
| `API_PORT` | `8000` | Host port for FastAPI. |
| `COOKIE_SECURE` | `false` in `.env.example` | Passed to Compose `api`/`migrate`. Local HTTP requires `false`; production must use `true`. |
| `AUTH_DEV_LOG_TOKENS` | `true` in `.env.example` | Passed to Compose `api`/`migrate`. Local development convenience that logs raw verification/reset tokens; refused when `APP_ENV=production`. |

### Backend environment (`.env` in `backend/` or platform env)

| Variable | Default (Settings) | `.env.example` (local) | Notes |
| --- | --- | --- | --- |
| `APP_ENV` | `development` | `development` | `development`, `test`, or `production`. Production enables JSON logs and rejects dev/insecure auth flags. |
| `DEBUG` | `false` | `false` | Keep false in production. |
| `LOG_LEVEL` | `INFO` | `INFO` | Console logs in development, JSON logs otherwise. |
| `DATABASE_URL` | local Compose URL | local Compose URL | `postgres://`, `postgresql://`, or `postgresql+asyncpg://`; normalized to asyncpg. |
| `CORS_ORIGINS` | local frontend origins | local frontend origins | JSON array or comma-separated origins. Must include the public frontend origin in production: browsers send `Origin` on auth/profile mutations and the backend validates it. |
| `COOKIE_SECURE` | `true` | `false` (local HTTP) | Sets `Secure` on session and CSRF cookies. Must be `true` in production (`APP_ENV=production` with `false` is refused at startup). |
| `SESSION_IDLE_TTL_SECONDS` | `604800` (7 days) | omitted | Sliding idle expiry; min 60; must not exceed absolute TTL. |
| `SESSION_ABSOLUTE_TTL_SECONDS` | `2592000` (30 days) | omitted | Hard session lifetime cap; min 60. |
| `EMAIL_VERIFICATION_TTL_SECONDS` | `86400` (24 hours) | omitted | Verification token lifetime; min 60. |
| `PASSWORD_RESET_TTL_SECONDS` | `3600` (1 hour) | omitted | Password-reset token lifetime; min 60. |
| `AUTH_DEV_LOG_TOKENS` | `false` | `true` (local dev) | Logs raw verification/reset tokens via structured `auth.dev_token_issued` events. Refused when `APP_ENV=production`. No email provider exists yet. |
| `TRUSTED_PROXY_HOPS` | `0` | `0` | Number of trusted reverse proxies (`0..5`) whose `X-Forwarded-For` entry may supply the client IP for rate limiting. `0` uses the TCP peer and ignores `X-Forwarded-For`. |
| `RATE_LIMIT_ENABLED` | `true` | `true` | Master switch for auth rate limits; leave true in production. |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | `900` | omitted | Fixed window length (seconds) for auth rate limits. |
| `LOGIN_RATE_LIMIT_ACCOUNT` | `10` | omitted | Per-account login attempts per window. |
| `LOGIN_RATE_LIMIT_IP` | `60` | omitted | Per-IP login attempts per window. |
| `REGISTER_RATE_LIMIT_IP` | `20` | omitted | Per-IP registrations per window. |
| `VERIFY_EMAIL_RATE_LIMIT_IP` | `30` | omitted | Per-IP verification attempts per window. |
| `PASSWORD_RESET_RATE_LIMIT_ACCOUNT` | `5` | omitted | Per-account reset requests per window. |
| `PASSWORD_RESET_RATE_LIMIT_IP` | `20` | omitted | Per-IP reset requests per window. |
| `PASSWORD_RESET_CONFIRM_RATE_LIMIT_IP` | `20` | omitted | Per-IP reset confirmations per window. |

`backend/.env.example` includes the local-only `COOKIE_SECURE=false` and
`AUTH_DEV_LOG_TOKENS=true` values so pages served over plain HTTP on
`localhost` can complete auth flows during development. If you have an older
local `backend/.env` from Phase 1, add those two values (or recreate it from
the example) before trying auth locally.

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

# 2. Build and start PostgreSQL + pgvector, migrations, API, and worker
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

# Public seeded taxonomy
Invoke-RestMethod http://localhost:8000/api/v1/taxonomies

# Swagger UI
Start-Process http://localhost:8000/docs

# Migration/seed output from the one-shot service
docker compose logs migrate

# Worker heartbeat logs (no job handlers are registered yet)
docker compose logs -f worker
```

Compose behavior:

- `db` uses `pgvector/pgvector:pg16`, stores data in the `postgres_data` volume,
  and runs `infra/postgres/init/001_extensions.sql` only when initializing a
  fresh volume. That script creates the `vector` extension required by the
  migration and embedding tables.
- `migrate` builds the backend image, waits for a healthy `db`, then runs
  `alembic upgrade head && python -m app.cli seed-taxonomy` and exits. It is
  idempotent and safe to re-run after pulling code changes:
  `docker compose run --rm migrate`.
- `api` waits for `db` health and successful `migrate` completion, mounts
  `backend/app` read-only, and runs Uvicorn with `--reload` for local
  development. In local HTTP development it runs with `COOKIE_SECURE=false` and
  `AUTH_DEV_LOG_TOKENS=true`: verification/reset tokens are printed to the API
  container logs as `auth.dev_token_issued` events and are not emailed.
- `worker` shares the backend image, waits for `db` and `migrate`, and runs the
  Phase 1/2 heartbeat loop. No job handlers are registered yet.
- To reset the local database (destructive): `docker compose down -v`. The next
  `docker compose up --build` recreates the volume, extension, schema, and seed
  data.
- The frontend is not a Compose service; it runs on the host or on Vercel.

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

The helper creates the `vector` extension, prints a line such as
`DATABASE_URL=postgresql+asyncpg://postgres:@127.0.0.1:<port>/postgres`, and
stops PostgreSQL cleanly on Ctrl+C while keeping data in the chosen directory.
Use that URL in a second terminal (environment variables override `.env`):

```powershell
Set-Location backend
$env:DATABASE_URL = "postgresql+asyncpg://postgres:@127.0.0.1:<port>/postgres"

# Apply schema migrations and canonical taxonomy seed data
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.cli seed-taxonomy

# Confirm connectivity/pgvector, then start the API
.\.venv\Scripts\python.exe -m app.cli check-db
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

For local HTTP auth flows without Docker, set `COOKIE_SECURE=false` and
`AUTH_DEV_LOG_TOKENS=true` in the shell (or keep a local `backend/.env` copied
from `backend/.env.example`; the absolute `DATABASE_URL` environment variable
still overrides the file). In a third terminal start the frontend
(`cd frontend; npm run dev`). Do not use this fallback for production.

To inspect migration state or verify model/migration parity:

```powershell
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe check
```

## 5. Production Direction (Phase 10 hardens and automates this)

### Frontend on Vercel

- Project root directory: `frontend`.
- Install command: `npm ci`; build command: `npm run build`.
- Environment variable: `BACKEND_URL=https://<api-host>` (placeholder; set per
  environment before building). Never expose backend secrets.
- Optional custom domain and HTTPS are handled by Vercel.
- Rewrites proxy `/api/v1/*` to the API origin; cookies set by the API pass
  through the frontend origin as host-only first-party cookies because they
  carry no `Domain` attribute.

### FastAPI and worker containers

- Build from `backend/Dockerfile` (Python 3.12 slim, non-root user, includes
  `alembic.ini` and `alembic/` alongside the installed app).
- API command (production): `uvicorn app.main:app --host 0.0.0.0 --port 8000`
  (terminate TLS at the platform or reverse proxy and forward headers as
  appropriate).
- Worker command: `python -m app.worker` (heartbeat only until job handlers are
  added in later phases).
- Do not mount source or enable `--reload` in production.
- Configure liveness probe `/health` and readiness probe `/ready`; readiness
  must fail if PostgreSQL/pgvector is unavailable.
- Run one worker or several when job handlers exist; job claiming is designed
  for concurrency. Worker and API share the same image version.

### Database migrations and seeding (release step)

1. Ensure the `vector` extension exists before migrating. On managed
   PostgreSQL this is a one-time privileged provisioning step
   (`CREATE EXTENSION IF NOT EXISTS vector;`); Compose and `local_db.py` do this
   automatically.
2. Run the migration and seed with a release identity that has DDL privileges
   (ideally separate from the least-privilege runtime role):

   ```sh
   alembic upgrade head
   python -m app.cli seed-taxonomy
   ```

   The backend image includes `alembic.ini` and the `alembic/` directory. In
   Compose the `migrate` service performs both steps and the API/worker wait for
   it to succeed. Migrations are never run automatically at API startup.
3. Roll out the matching API and worker image versions after migrations
   succeed. `seed-taxonomy` is idempotent and preserves taxonomy UUIDs, so it is
   safe to run on every release.
4. Verify with `/ready`, `python -m app.cli check-db`, and a smoke check of
   `/api/v1/taxonomies`.

### Managed PostgreSQL with pgvector

- Enable the `vector` extension during database provisioning.
- Use TLS, a least-privilege application role, automated backups, and
  point-in-time recovery.
- Connection URL may be `postgresql://...`; the app normalizes it to asyncpg.
  Hosted providers often require SSL parameters; configure them in
  `DATABASE_URL` without committing real credentials.
- Phase 2 has no retention cleanup for expired sessions/tokens or old
  rate-limit counters; schedule cleanup or add a maintenance job before
  production scale.

### Auth, secrets, and configuration

- Store production secrets in the hosting platform's secret manager; never in
  git, images, or frontend env.
- Set `APP_ENV=production` (JSON logs, no debug), explicit `CORS_ORIGINS`
  containing the exact public frontend origin (for example
  `https://projectscout.example`), `COOKIE_SECURE=true`, and
  `AUTH_DEV_LOG_TOKENS=false`. Startup validation refuses
  `AUTH_DEV_LOG_TOKENS=true` and `COOKIE_SECURE=false` with
  `APP_ENV=production`.
- Configure `TRUSTED_PROXY_HOPS` to match the number of trusted proxies in
  front of the API; keep `0` if clients connect directly, otherwise per-IP rate
  limits can be bypassed or collapsed into one bucket.
- No email delivery adapter exists yet: verification and password-reset tokens
  have no delivery path in production. Add an email provider adapter before
  relying on those flows for end users; do not enable `AUTH_DEV_LOG_TOKENS` in
  production.
- Rotate database and provider credentials on a schedule and after suspected
  exposure.

### Observability and operations

- Collect stdout JSON logs (request ID, status, duration, auth events with user
  IDs/reason codes, worker events). Never ship raw verification/reset tokens
  from production; production configuration prevents the dev logger.
- Track readiness failures, 5xx rate, 429 rate, latency, and worker backlog.
- Phase 4+ adds job lifecycle logging; Phase 9 adds evaluation reporting;
  Phase 10 adds dashboards/alerts, backup restore tests, retention jobs, and
  deployment automation.

## 6. CI/CD Skeleton

`.github/workflows/ci.yml` runs on pushes to `main` and pull requests:

1. **Backend:** Python 3.12, `uv sync --locked --extra dev`, Ruff lint/format
   check, mypy, unit tests, and integration tests against a
   `pgvector/pgvector:pg16` service container with `TEST_DATABASE_URL` set.
   Integration tests exercise migrations, schema constraints, auth, CSRF, rate
   limits, profiles, taxonomy seeding, and the CLI. The test suite creates and
   drops temporary databases for migration round-trip tests, so the CI database
   user needs `CREATEDB` (the `pgvector/pgvector` service superuser has it).
2. **Frontend:** Node 22, `npm ci`, ESLint, `npm run typecheck`
   (`next typegen && tsc --noEmit`), Vitest unit tests (`npm run test`), and the
   production build.
3. **Compose config:** `docker compose config --quiet`.

Deployment jobs and Docker image builds are intentionally not configured yet.

## 7. Current Deployment Limitations (Phase 3)

- Docker CLI/daemon is absent on the verification machine, so Compose runtime
  behavior — image pulls, the `migrate` service, container health checks, and
  named-volume initialization — has **not** been executed locally. The Compose
  file parses as valid YAML and CI validates its configuration; run
  `docker compose up --build` on a Docker-capable host before relying on it.
- Local verification used `pgserver` (PostgreSQL 16.2, pgvector 0.6.2) with
  `alembic upgrade head`/`downgrade base`/`check` and the integration suite
  instead of the Compose image; results are recorded in
  [progress.md](progress.md).
- No email delivery provider is integrated; in production, email verification
  and password reset tokens are currently discarded by `NoopTokenDelivery`.
- The frontend is a static-exportable Next.js build (`next build` +
  `next start`) that calls the backend through server-side rewrites. `BACKEND_URL`
  is compiled at build time, so changing it requires a rebuild; auth cookies are
  first-party on the frontend origin through the proxy.
- Source connectors, retrieval, ranking, AI providers, job handlers, an in-repo
  browser E2E suite, retention cleanup, and production security headers (CSP,
  HSTS, frame restrictions) do not exist yet.
