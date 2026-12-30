# Deployment Guide

**Status:** Phase 2 provides local Docker Compose assets (including a one-shot
`migrate` service that runs Alembic and taxonomy seeding), a backend image
containing the migration environment, a Vercel-ready Next.js frontend, a CI
skeleton, and database-backed auth configuration. Phase 4 adds connector/worker
configuration, optional server-side source tokens, connector CLI commands, and
an active worker loop with connector handlers. Phase 5 adds local
embedding/retrieval/ranking configuration, the `/workspace/search` UI, search
rate limits, and `embed` CLI/`embed_project`/`embedding_backfill` worker jobs.
The slim backend/worker image does **not** install the optional
SentenceTransformers/torch runtime: the default `sentence_transformers` provider
degrades honestly to keyword-only search unless that runtime is added, or the
offline-only `hashing` provider is selected for local development. Production
hardening, email delivery, observability, and release automation are
later-phase work (Phase 10). This guide distinguishes what exists now from the
approved production direction.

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
| `GITHUB_TOKEN` | empty in `.env.example` | Optional server-side GitHub bearer token passed to Compose backend services; leave empty for anonymous requests. Never commit a real value. |
| `HUGGINGFACE_TOKEN` | empty in `.env.example` | Optional server-side Hugging Face bearer token passed to Compose backend services; leave empty for anonymous requests. Never commit a real value. |
| `EMBEDDING_PROVIDER` | `sentence_transformers` | Phase 5 embedding backend passed to Compose backend services: local `sentence_transformers` (needs optional ML runtime) or deterministic offline `hashing` (local only; refused when `APP_ENV=production`). |
| `EMBEDDING_MODEL`, `EMBEDDING_MODEL_REVISION`, `EMBEDDING_DEVICE`, `EMBEDDING_BATCH_SIZE`, `EMBEDDING_MAX_DOCUMENT_CHARS` | `BAAI/bge-small-en-v1.5`, `main`, `cpu`, `32`, `6000` | Phase 5 embedding model/config overrides. Defaults in `Settings` apply when blank. |
| `SEARCH_VECTOR_CANDIDATES`, `SEARCH_KEYWORD_CANDIDATES`, `SEARCH_CANDIDATE_POOL_LIMIT`, `SEARCH_RRF_K` | `30`, `30`, `50`, `60` | Hybrid retrieval candidate limits and RRF constant. |
| `SEARCH_RATE_LIMIT_REQUESTS`, `SEARCH_RATE_LIMIT_WINDOW_SECONDS` | `30`, `60` | Per-user search rate-limit budget (fixed window stored in PostgreSQL). |
| `RANKING_FRESHNESS_HORIZON_DAYS`, `RANKING_WEIGHTS` | `730`, empty | Source recency horizon and optional partial JSON override of the ten ranking weights (merged weights must sum to 1.0). |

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
| `RATE_LIMIT_ENABLED` | `true` | `true` | Master switch for auth and search rate limits; leave true in production. |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | `900` | omitted | Fixed window length (seconds) for auth rate limits. |
| `LOGIN_RATE_LIMIT_ACCOUNT` | `10` | omitted | Per-account login attempts per window. |
| `LOGIN_RATE_LIMIT_IP` | `60` | omitted | Per-IP login attempts per window. |
| `REGISTER_RATE_LIMIT_IP` | `20` | omitted | Per-IP registrations per window. |
| `VERIFY_EMAIL_RATE_LIMIT_IP` | `30` | omitted | Per-IP verification attempts per window. |
| `PASSWORD_RESET_RATE_LIMIT_ACCOUNT` | `5` | omitted | Per-account reset requests per window. |
| `PASSWORD_RESET_RATE_LIMIT_IP` | `20` | omitted | Per-IP reset requests per window. |
| `PASSWORD_RESET_CONFIRM_RATE_LIMIT_IP` | `20` | omitted | Per-IP reset confirmations per window. |
| `GITHUB_TOKEN` | unset | empty | Optional GitHub bearer token sent only server-side; blank/whitespace is treated as unset. Use a low-scope token; never expose to the frontend. |
| `HUGGINGFACE_TOKEN` | unset | empty | Optional Hugging Face bearer token sent only server-side; blank/whitespace is treated as unset. Never expose to the frontend. |
| `CONNECTOR_CACHE_ENABLED` | `true` | `true` | Enable PostgreSQL `connector_cache` lookup/writes. |
| `CONNECTOR_CACHE_TTL_SECONDS` | `3600` | `3600` | Cache entry TTL (minimum 1). |
| `CONNECTOR_HTTP_TIMEOUT_SECONDS` | `15` | `15` | Outbound request timeout (`>0..120`). |
| `CONNECTOR_HTTP_MAX_RETRIES` | `2` | `2` | Bounded retries per outbound request (`0..10`). |
| `CONNECTOR_HTTP_BACKOFF_BASE_SECONDS` | `1` | `1` | Retry exponential backoff base (`0..60`). |
| `CONNECTOR_HTTP_MAX_BACKOFF_SECONDS` | `30` | `30` | Retry backoff cap (`0..300`); must be at least the base. |
| `CONNECTOR_HTTP_MAX_RESPONSE_BYTES` | `5242880` | omitted | Response-size cap (`1024..50 MiB`); oversized responses are rejected. |
| `CONNECTOR_RATE_LIMIT_ENABLED` | `true` | `true` | Master switch for per-source connector rate limits. |
| `GITHUB_RATE_LIMIT_REQUESTS` / `GITHUB_RATE_LIMIT_WINDOW_SECONDS` | `60` / `3600` | same | GitHub fixed-window source request budget. |
| `ARXIV_RATE_LIMIT_REQUESTS` / `ARXIV_RATE_LIMIT_WINDOW_SECONDS` | `1` / `3` | same | arXiv fixed-window source request budget (polite default). |
| `HUGGINGFACE_RATE_LIMIT_REQUESTS` / `HUGGINGFACE_RATE_LIMIT_WINDOW_SECONDS` | `60` / `60` | same | Hugging Face fixed-window source request budget. |
| `WORKER_POLL_INTERVAL_SECONDS` | `2` | `2` | Idle worker sleep (`0.1..60`). |
| `WORKER_LEASE_SECONDS` | `120` | `120` | Job lease duration (`10..3600`). |
| `WORKER_HEARTBEAT_SECONDS` | `30` | `30` | DB/pgvector heartbeat interval (`5..3600`). |
| `WORKER_RETRY_BACKOFF_SECONDS` | `30` | `30` | Base retry delay (`0..3600`). |
| `WORKER_RETRY_MAX_BACKOFF_SECONDS` | `3600` | `3600` | Retry delay cap (`0..86400`); must be at least the base. |
| `WORKER_ID` | unset | empty | Optional stable worker ID (max 100 chars); blank is treated as unset and defaults to host/pid/random. |
| `EMBEDDING_PROVIDER` | `sentence_transformers` | `sentence_transformers` | Local embedding backend: `sentence_transformers` or deterministic `hashing`; `hashing` is refused when `APP_ENV=production`. |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | `BAAI/bge-small-en-v1.5` | Local Hugging Face model ID (1–120 chars). |
| `EMBEDDING_MODEL_REVISION` | `main` | `main` | Model revision (1–64 chars); included in the stored embedding config key. |
| `EMBEDDING_DEVICE` | `cpu` | `cpu` | Torch device passed to SentenceTransformers (`cpu`, `cuda`, etc.). |
| `EMBEDDING_BATCH_SIZE` | `32` | `32` | Document encoding batch size (`1..256`). |
| `EMBEDDING_MAX_DOCUMENT_CHARS` | `6000` | `6000` | Deterministic project-document truncation limit (`500..20000`). |
| `SEARCH_VECTOR_CANDIDATES` | `30` | `30` | pgvector cosine candidate limit (`1..200`). |
| `SEARCH_KEYWORD_CANDIDATES` | `30` | `30` | PostgreSQL FTS candidate limit (`1..200`). |
| `SEARCH_CANDIDATE_POOL_LIMIT` | `50` | `50` | Fused/ranked candidate pool cap (`1..200`). |
| `SEARCH_RRF_K` | `60` | `60` | Reciprocal Rank Fusion constant (`1..1000`). |
| `SEARCH_RATE_LIMIT_REQUESTS` | `30` | `30` | Per-user search requests per window (minimum 1). |
| `SEARCH_RATE_LIMIT_WINDOW_SECONDS` | `60` | `60` | Per-user search fixed window in seconds (minimum 1). |
| `RANKING_FRESHNESS_HORIZON_DAYS` | `730` | `730` | Source recency horizon (`1..3650` days). |
| `RANKING_WEIGHTS` | defaults | empty | Optional JSON object overriding a subset of the ten component weights; merged weights must sum to 1.0. |

`backend/.env.example` includes the local-only `COOKIE_SECURE=false` and
`AUTH_DEV_LOG_TOKENS=true` values so pages served over plain HTTP on
`localhost` can complete auth flows during development. If you have an older
local `backend/.env`, merge the Phase 4 connector/worker and Phase 5
embedding/retrieval/ranking variables from the example before running connector
or embedding CLI/worker commands locally.

Phase 5 ML runtime caveat: the default `EMBEDDING_PROVIDER=sentence_transformers`
imports `sentence-transformers`, `torch`, and `numpy` lazily. They are optional
dependencies and are **not** installed in the slim image or default `uv sync`.
Without them, `POST /search` still works honestly in keyword-only mode
(`retrieval.mode="keyword_only"`, `degraded_reason="EMBEDDING_UNAVAILABLE"`,
`embedding_model=null`) and embedding jobs fail with
`EMBEDDING_UNAVAILABLE`/`EMBEDDING_DEPENDENCY_MISSING`. For a deterministic
offline/local demo set `EMBEDDING_PROVIDER=hashing` (never allowed when
`APP_ENV=production`); for real semantic search install the ML runtime in the
backend/worker image and allow outbound access to Hugging Face Hub for the
initial model download (or pre-seed the model cache). Real BGE inference has
not been verified in the current local environment.

Source tokens and future AI provider keys must stay in server environment/secret
stores; `.env.example` files contain only empty placeholders and local defaults.
Compose passes optional `GITHUB_TOKEN`/`HUGGINGFACE_TOKEN` from root `.env` to
all backend services. AI provider settings are not implemented yet.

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

# Worker lifecycle + DB/pgvector heartbeat logs
docker compose logs -f worker

# Optional: enqueue a connector job from inside the running API/worker image
docker compose exec worker python -m app.cli enqueue github_fetch --payload '{"owner":"huggingface","repo":"transformers"}' --idempotency-key demo-github-fetch

# Optional Phase 5: backfill embeddings for stored projects (needs a working
# embedding runtime; hashing is local-only). Prints a JSON summary.
docker compose exec worker python -m app.cli embed --limit 100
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
  Phase 4/5 job loop: it claims queued connector and embedding jobs
  (`FOR UPDATE SKIP LOCKED`), leases/retries them, runs registered handlers
  (including `embed_project` and `embedding_backfill`), and logs
  database/pgvector heartbeats while idle. It inherits the optional source token
  and Phase 5 embedding/retrieval/ranking variables from root `.env`.
- The backend image stays slim: SentenceTransformers/`torch` are not installed,
  so the default embedding provider is unavailable until you add the optional ML
  runtime to the image or set `EMBEDDING_PROVIDER=hashing` for local offline
  demos. Keyword-only search works either way; see the ML runtime caveat above
  and [progress.md](progress.md).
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

To exercise Phase 4 connectors without live network calls, run the backend test
suite (connectors use committed fixtures/mocked transports). For a manual live
check in a network-enabled environment, use CLI commands such as
`python -m app.cli fetch github <owner> <repo>`, `python -m app.cli search arxiv "<query>"`,
or `python -m app.cli enqueue github_fetch --payload "{\"owner\":\"...\",\"repo\":\"...\"}"`
followed by `python -m app.worker` in another terminal. Connector CLI/worker
commands use the same `DATABASE_URL` and update the catalog in that database.

For Phase 5 locally without Docker, the local backend venv also lacks
`sentence-transformers`/`torch` unless you install them separately. The default
configuration therefore serves keyword-only search and embedding jobs fail
honestly with `EMBEDDING_UNAVAILABLE`; set `EMBEDDING_PROVIDER=hashing` for a
deterministic offline embedding/search demo (local-only, refused in production).
After ingesting projects, backfill vectors with `python -m app.cli embed`
(optionally `--project <uuid>` or `--limit N --force`) or enqueue
`embedding_backfill`, then start the API/worker as above. No Phase 5 schema
migration is required because `project_embeddings`, `search_queries`, and
`search_results` already exist in `0001_initial_schema`.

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
- Worker command: `python -m app.worker` (claims/leases/retries jobs, runs the
  six connector handlers plus `embed_project`/`embedding_backfill`, and
  heartbeats while idle).
- Do not mount source or enable `--reload` in production.
- Configure liveness probe `/health` and readiness probe `/ready`; readiness
  must fail if PostgreSQL/pgvector is unavailable.
- Run one worker or several; job claiming uses `FOR UPDATE SKIP LOCKED` and is
  designed for concurrency. Worker and API share the same image version.
  Workers make outbound connector requests, so allowlist `api.github.com`,
  `export.arxiv.org`, and `huggingface.co` over HTTPS in egress policy.
- Semantic search requires the optional SentenceTransformers/`torch` runtime in
  the API/worker image plus access to the Hugging Face model files (or a
  pre-populated model cache). The default slim image serves keyword-only search
  with honest degradation until that runtime is added; alternatively, internal
  non-production environments may use the deterministic `hashing` provider.
  After ingest, run an embedding backfill (`python -m app.cli embed` or an
  `embedding_backfill` job) so vector recall is available.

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
   `/api/v1/taxonomies`. Phase 5 adds no migration (its tables/indexes already
   exist from `0001_initial_schema`); run `python -m app.cli embed` or enqueue
   `embedding_backfill` after deploying when the ML runtime is available, then
   smoke-check `POST /api/v1/search` with an authenticated session.

### Managed PostgreSQL with pgvector

- Enable the `vector` extension during database provisioning.
- Use TLS, a least-privilege application role, automated backups, and
  point-in-time recovery.
- Connection URL may be `postgresql://...`; the app normalizes it to asyncpg.
  Hosted providers often require SSL parameters; configure them in
  `DATABASE_URL` without committing real credentials.
- There is no retention cleanup yet for expired sessions/tokens, old
  rate-limit counters, expired `connector_cache` rows, or finished jobs; schedule
  cleanup or add a maintenance job before production scale. Expiry is enforced
  at read time and cache keys are upserted on refresh.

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
- Optional `GITHUB_TOKEN`/`HUGGINGFACE_TOKEN` credentials are server-only and
  optional; use least-privilege tokens and reserve scopes for future write
  features. Manual token validation/rotation automation is not implemented.
- Phase 5: `EMBEDDING_PROVIDER=hashing` is refused when `APP_ENV=production`;
  keep the default local `sentence_transformers` provider there with a
  compatible ML runtime. Ranking weights/freshness horizon are operator
  configuration; invalid weight JSON (unknown keys, values outside 0–1, or a
  merged sum other than 1.0) fails startup validation. Search is authenticated,
  CSRF/origin-protected on `POST`, owner-scoped on `GET /search/{query_id}`, and
  rate-limited per user.
- Rotate database and provider credentials on a schedule and after suspected
  exposure.

### Observability and operations

- Collect stdout JSON logs (request ID, status, duration, auth events with user
  IDs/reason codes, worker events). Never ship raw verification/reset tokens
  from production; production configuration prevents the dev logger.
- Track readiness failures, 5xx rate, 429 rate (including per-user search
  limits), search latency, worker backlog, embedding failures
  (`worker.job_failed` with `EMBEDDING_*` codes), and
  `worker.job_failed`/`worker.job_retry_scheduled`/`worker.job_lease_lost`
  events.
- Phase 4 added job lifecycle logging; Phase 5 adds search/embedding services
  and logs query-embedding degradation warnings without query text; Phase 9
  adds evaluation reporting; Phase 10 adds dashboards/alerts, backup restore
  tests, retention jobs, and deployment automation.

## 6. CI/CD Skeleton

`.github/workflows/ci.yml` runs on pushes to `main` and pull requests:

1. **Backend:** Python 3.12, `uv sync --locked --extra dev`, Ruff lint/format
   check, mypy, unit tests, and integration tests against a
   `pgvector/pgvector:pg16` service container with `TEST_DATABASE_URL` set.
   Integration tests exercise migrations, schema constraints, auth, CSRF, rate
   limits, profiles, taxonomy seeding, connectors, job worker behavior,
   embeddings backfill, hybrid search/filters/ownership/replay, embedding jobs,
   and the CLI; connector tests use offline fixtures/mocked transports and
   embedding tests use the deterministic hashing provider with no live network
   calls. The test suite creates and drops temporary databases for migration
   round-trip tests, so the CI database user needs `CREATEDB` (the
   `pgvector/pgvector` service superuser has it).
2. **Frontend:** Node 22, `npm ci`, ESLint, `npm run typecheck`
   (`next typegen && tsc --noEmit`), Vitest unit tests (`npm run test`,
   including search helper/API-client tests), and the production build.
3. **Compose config:** `docker compose config --quiet`.

Deployment jobs and Docker image builds are intentionally not configured yet.

## 7. Current Deployment Limitations (Phase 5)

- Docker CLI/daemon is absent on the verification machine, so Compose runtime
  behavior — image pulls, the `migrate` service, container health checks,
  named-volume initialization, and worker connector/embedding jobs in
  containers — has **not** been executed locally. The Compose file parses as
  valid YAML and CI validates its configuration; run
  `docker compose up --build` on a Docker-capable host before relying on it.
- Local verification used `pgserver`/local PostgreSQL 16 with pgvector 0.6.2
  and the integration suite instead of the Compose image; results are recorded
  in [progress.md](progress.md). A local worker-loop smoke on a temporary
  database verified startup/heartbeat/shutdown with no queued jobs, not live
  source or embedding calls.
- No live GitHub, arXiv, or Hugging Face source smoke tests were run; source
  behavior is verified only through committed offline fixtures and mocked HTTP
  transports. Validate live APIs manually in a network-enabled environment
  before relying on them.
- `sentence-transformers`, `torch`, and `numpy` are not installed in the local
  verification environment or the slim backend/worker image. Real
  `BAAI/bge-small-en-v1.5` model download/inference, embedding quality, and
  latency are **unverified**; integration/unit tests use the deterministic
  hashing provider, and the default provider's failure path degrades honestly
  to keyword-only search. Install the optional ML runtime and run a backfill on
  a capable host before relying on semantic retrieval.
- Connector CLI/worker commands and the embedding CLI remain operational
  backend tools; there are no public HTTP endpoints or frontend screens for
  connector search/ingest, and no `GET /jobs/{id}` polling API yet.
- No email delivery provider is integrated; in production, email verification
  and password reset tokens are currently discarded by `NoopTokenDelivery`.
- The frontend is a Next.js build that calls the backend through server-side
  rewrites. `BACKEND_URL` is compiled at build time, so changing it requires a
  rebuild; auth cookies are first-party on the frontend origin through the
  proxy. Phase 5 adds `/workspace/search` and updated workspace/landing copy;
  browser QA (Chrome + axe) was run for the Phase 3 screens but was **not**
  rerun for the new search page (verified by lint, strict TypeScript, unit
  tests, and production build).
- Project detail pages, saved projects, comparisons, AI providers/summaries/gap
  analysis/roadmaps, an in-repo browser E2E suite, retention cleanup
  (including old search queries/results), cross-source/fuzzy deduplication,
  streaming response-size limits, and production security headers (CSP, HSTS,
  frame restrictions) do not exist yet.

## Phase 10 Production Deployment & Security Checklist

- **Frontend deployment:** Deploy `frontend/` to Vercel (or build
  `frontend/Dockerfile` with `--build-arg BACKEND_URL=https://api.example.com`).
  `BACKEND_URL` is compiled into Next.js rewrites at build time — rebuild after
  changing it. Never prefix `BACKEND_URL` with `NEXT_PUBLIC_`.
- **Backend & worker deployment:** Build `backend/Dockerfile` (non-root
  `projectscout` user) and run:
  1. One-shot release step: `alembic upgrade head && python -m app.cli seed-taxonomy`
  2. API process: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
  3. Worker process: `python -m app.worker`
- **Database:** Managed PostgreSQL 16 with `pgvector` extension enabled,
  automated daily backups + point-in-time recovery, and TLS connection string.
- **Required production environment guards** (enforced by `Settings` validation):
  - `APP_ENV=production`
  - `COOKIE_SECURE=true` (refused if `false`)
  - `AUTH_DEV_LOG_TOKENS=false` (refused if `true`)
  - `EMBEDDING_PROVIDER=sentence_transformers` (`hashing` refused in production)
  - `CORS_ORIGINS=["https://your-frontend.example"]`
  - `TRUSTED_PROXY_HOPS` matched to your actual reverse-proxy depth (`0`–`5`)
- **Secrets management:** Supply `DATABASE_URL`, optional `GITHUB_TOKEN`,
  `HUGGINGFACE_TOKEN`, `OPENAI_API_KEY`, and `GEMINI_API_KEY` only through your
  host's secret manager. Keep `AI_PROVIDER=disabled` until an email/LLM rollout
  is approved.
- **Observability:** Monitor `/api/v1/health` (liveness), `/api/v1/ready`
  (PostgreSQL + pgvector readiness), `X-Request-ID` correlation headers, and
  structured JSON logs from API and worker processes.
- **Pre-launch gaps remaining:** Wire a transactional email adapter (replacing
  `NoopTokenDelivery`), execute `docker compose up --build` in a Docker-capable
  host/CI runner, install the optional ML runtime if semantic search is enabled,
  and run live connector smoke tests + human-judged retrieval evaluation.
