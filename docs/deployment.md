# Deployment Guide

**Status:** All 11 roadmap phases plus the gap-fix pass (live discovery,
natural-language search, project improvement AI, production email guard,
cross-source deduplication, and the `prefill` CLI) are implemented and
documented. Deployment assets include local Docker Compose (`db`, one-shot
`migrate`, `api`, `worker`), non-root `backend/Dockerfile` and
`frontend/Dockerfile`, a Vercel-ready Next.js frontend, CI checks, server-side
SMTP token delivery, search/AI rate limits and AI provider configuration,
enrichment/embedding CLI and worker jobs, and the production/security checklist.
The default backend/worker image does **not** install the optional
SentenceTransformers/torch runtime unless built with `INSTALL_EMBEDDINGS=true`:
without the runtime the default `sentence_transformers` provider still returns
keyword-ranked results and embedding jobs fail clearly (internal codes are
never shown in the student UI), or the offline-only `hashing` provider can be
selected for local development. Docker runtime execution and live SMTP/LLM/
source smoke tests remain unverified on this local host; this guide separates
implemented configuration from those remaining checks.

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
| `EMAIL_PROVIDER`, `APP_PUBLIC_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS` | `noop`, `http://localhost:3000`, empty, `587`, empty, empty, `no-reply@projectscout.example`, `true` | Server-side SMTP delivery passed to Compose backend services; `AUTH_DEV_LOG_TOKENS=true` takes precedence locally. Production (`APP_ENV=production`) requires `EMAIL_PROVIDER=smtp` and `SMTP_HOST` or the app refuses to start. Never commit real SMTP credentials. |
| `GITHUB_TOKEN` | empty in `.env.example` | Optional server-side GitHub bearer token passed to Compose backend services; leave empty for anonymous requests. Never commit a real value. |
| `HUGGINGFACE_TOKEN` | empty in `.env.example` | Optional server-side Hugging Face bearer token passed to Compose backend services; leave empty for anonymous requests. Never commit a real value. |
| `INSTALL_EMBEDDINGS` | `false` in `.env.example` | Build arg for Compose backend services; set `true` to bake the optional `embeddings` extra (sentence-transformers/torch) into the image. |
| `EMBEDDING_PROVIDER` | `sentence_transformers` | Embedding backend passed to Compose backend services: local `sentence_transformers` (needs the optional `embeddings` runtime) or deterministic offline `hashing` (local only; refused when `APP_ENV=production`). |
| `EMBEDDING_MODEL`, `EMBEDDING_MODEL_REVISION`, `EMBEDDING_DEVICE`, `EMBEDDING_BATCH_SIZE`, `EMBEDDING_MAX_DOCUMENT_CHARS` | `BAAI/bge-small-en-v1.5`, `main`, `cpu`, `32`, `6000` | Phase 5 embedding model/config overrides. Defaults in `Settings` apply when blank. |
| `SEARCH_VECTOR_CANDIDATES`, `SEARCH_KEYWORD_CANDIDATES`, `SEARCH_CANDIDATE_POOL_LIMIT`, `SEARCH_RRF_K` | `30`, `30`, `50`, `60` | Hybrid retrieval candidate limits and RRF constant. |
| `SEARCH_RATE_LIMIT_REQUESTS`, `SEARCH_RATE_LIMIT_WINDOW_SECONDS` | `30`, `60` | Per-user search rate-limit budget (fixed window stored in PostgreSQL). |
| `RANKING_FRESHNESS_HORIZON_DAYS`, `RANKING_WEIGHTS` | `730`, empty | Source recency horizon and optional partial JSON override of the ten ranking weights (merged weights must sum to 1.0). |
| `PROJECT_VIEW_RATE_LIMIT_REQUESTS`, `PROJECT_VIEW_RATE_LIMIT_WINDOW_SECONDS`, `COMPARISON_RATE_LIMIT_REQUESTS`, `COMPARISON_RATE_LIMIT_WINDOW_SECONDS`, `SUMMARY_RATE_LIMIT_REQUESTS`, `SUMMARY_RATE_LIMIT_WINDOW_SECONDS` | `120`/`60`, `30`/`60`, `10`/`3600` | Phase 6 per-user view/comparison/summary rate limits passed to Compose backend services. |
| `AI_PROVIDER`, `AI_TIMEOUT_SECONDS`, `AI_MAX_RETRIES`, `AI_MAX_OUTPUT_TOKENS`, `AI_MAX_CONTEXT_CHARS` | `disabled`, `30`, `1`, `1200`, `12000` | Optional grounded AI provider (`disabled`, `ollama`, `openai_compatible`, `gemini`) and bounded request caps for comparison summaries and project improvement suggestions. Disabled hides AI actions and returns `503 AI_DISABLED`. |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, `OPENAI_API_KEY`, `GEMINI_MODEL`, `GEMINI_API_KEY` | `http://localhost:11434`, `llama3.2`, `https://api.openai.com/v1`, empty, empty, `gemini-2.0-flash`, empty | Server-side provider endpoint/model/key overrides; leave hosted keys empty unless opting in. |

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
| `AUTH_DEV_LOG_TOKENS` | `false` | `true` (local dev) | Logs raw verification/reset tokens via structured `auth.dev_token_issued` events. Takes precedence over `EMAIL_PROVIDER` and is refused when `APP_ENV=production`; configure SMTP instead for production delivery. |
| `EMAIL_PROVIDER` | `noop` | `noop` | `smtp` selects `SmtpTokenDelivery` (requires `SMTP_HOST`); `noop` discards tokens. Ignored while `AUTH_DEV_LOG_TOKENS=true`. With `APP_ENV=production`, startup fails unless `EMAIL_PROVIDER=smtp` and `SMTP_HOST` are set. |
| `APP_PUBLIC_URL` | `http://localhost:3000` | `http://localhost:3000` | Public frontend origin used to build verification/reset links in emails. |
| `SMTP_HOST` | unset | empty | SMTP host; required when `EMAIL_PROVIDER=smtp`. |
| `SMTP_PORT` | `587` | `587` | SMTP port. |
| `SMTP_USERNAME` | unset | empty | Optional SMTP auth username. |
| `SMTP_PASSWORD` | unset | empty | Optional SMTP auth password (secret; never commit or log). |
| `SMTP_FROM_EMAIL` | `no-reply@projectscout.example` | `no-reply@projectscout.example` | From address on auth emails. |
| `SMTP_USE_TLS` | `true` | `true` | Use STARTTLS (recommended). |
| `TRUSTED_PROXY_HOPS` | `0` | `0` | Number of trusted reverse proxies (`0..5`) whose `X-Forwarded-For` entry may supply the client IP for rate limiting. `0` uses the TCP peer and ignores `X-Forwarded-For`. |
| `RATE_LIMIT_ENABLED` | `true` | `true` | Master switch for auth and per-user search/view/comparison/summary rate limits; leave true in production. |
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
| `PROJECT_VIEW_RATE_LIMIT_REQUESTS` / `PROJECT_VIEW_RATE_LIMIT_WINDOW_SECONDS` | `120` / `60` | same | Per-user project view tracking limit. |
| `COMPARISON_RATE_LIMIT_REQUESTS` / `COMPARISON_RATE_LIMIT_WINDOW_SECONDS` | `30` / `60` | same | Per-user comparison creation limit. |
| `SUMMARY_RATE_LIMIT_REQUESTS` / `SUMMARY_RATE_LIMIT_WINDOW_SECONDS` | `10` / `3600` | same | Per-user AI comparison summary limit (applied after provider-enabled check). |
| `AI_PROVIDER` | `disabled` | `disabled` | `disabled`, `ollama`, `openai_compatible`, or `gemini`; used by comparison summaries and project improvement suggestions. The UI checks `GET /api/v1/ai/status` and hides AI actions when unavailable. |
| `AI_TIMEOUT_SECONDS`, `AI_MAX_RETRIES`, `AI_MAX_OUTPUT_TOKENS`, `AI_MAX_CONTEXT_CHARS` | `30`, `1`, `1200`, `12000` | same | Bounded provider timeout/retry/output/context settings. |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | local defaults | same | Local Ollama endpoint/model when `AI_PROVIDER=ollama`. |
| `OPENAI_BASE_URL`, `OPENAI_MODEL`, `OPENAI_API_KEY` | OpenAI URL, empty, empty | same | OpenAI-compatible endpoint/model/key; key is server-side secret only. |
| `GEMINI_MODEL`, `GEMINI_API_KEY` | `gemini-2.0-flash`, empty | same | Gemini model/key; key is server-side secret only. |

`backend/.env.example` includes the local-only `COOKIE_SECURE=false` and
`AUTH_DEV_LOG_TOKENS=true` values so pages served over plain HTTP on
`localhost` can complete auth flows during development. If you have an older
local `backend/.env`, merge the Phase 4–6 connector/worker, embedding/search/
ranking, SMTP, rate-limit, and AI provider variables from the example before
running CLI/worker/API locally.

ML runtime caveat: the default `EMBEDDING_PROVIDER=sentence_transformers`
imports `sentence-transformers`, `torch`, and `numpy` lazily. They are optional
dependencies declared in the `embeddings` extra and are **not** installed in the
default slim image or plain `uv sync`. Install them with
`pip install -e ".[embeddings]"` / `uv sync --extra embeddings`, or build the
Compose backend image with `INSTALL_EMBEDDINGS=true`. Without them,
`POST /search` still returns keyword-ranked results (API metadata:
`retrieval.mode="keyword_only"`, `degraded_reason="EMBEDDING_UNAVAILABLE"`,
`embedding_model=null`) and embedding jobs fail with
`EMBEDDING_UNAVAILABLE`/`EMBEDDING_DEPENDENCY_MISSING`; the student UI does not
show these internal codes. For a deterministic offline/local demo set
`EMBEDDING_PROVIDER=hashing` (never allowed when `APP_ENV=production`); for real
semantic search install the runtime and allow outbound access to Hugging Face
Hub for the initial model download (or pre-seed the model cache). The local
verification venv has that runtime and a real CPU BGE benchmark is recorded in
[live-eval-report.md](live-eval-report.md).

Source tokens, hosted AI keys, and SMTP credentials must stay in server
environment/secret stores; `.env.example` files contain only empty placeholders
and local defaults. Compose passes optional `GITHUB_TOKEN`/`HUGGINGFACE_TOKEN`,
SMTP settings, Phase 5–6 rate limits, and AI provider settings from root `.env`
to all backend services.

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

# One-command catalog pre-fill: live search GitHub/arXiv/Hugging Face, then
# enrich and embed new projects. Prints a JSON summary.
docker compose exec api python -m app.cli prefill --limit 5

# Optional: enqueue a single connector job
docker compose exec worker python -m app.cli enqueue github_fetch --payload '{"owner":"huggingface","repo":"transformers"}' --idempotency-key demo-github-fetch

# Optional: deterministic rule-based enrichment for stored projects
docker compose exec worker python -m app.cli enrich --limit 100

# Optional: backfill embeddings for stored projects (needs a working embedding
# runtime; hashing is local-only). Prints a JSON summary.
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
  job loop: it claims queued connector, enrichment, and embedding jobs
  (`FOR UPDATE SKIP LOCKED`), leases/retries them, runs registered handlers
  (including `enrich_project`, `enrichment_backfill`, `embed_project`, and
  `embedding_backfill`), and logs database/pgvector heartbeats while idle. It
  inherits the optional source token, SMTP, AI, and Phase 5–6 rate-limit/
  embedding/retrieval/ranking variables from root `.env`.
- The backend image is slim by default: SentenceTransformers/`torch` are not
  installed unless you build with `INSTALL_EMBEDDINGS=true` (documented
  profile), install the `embeddings` extra in the image, or set
  `EMBEDDING_PROVIDER=hashing` for local offline demos. Keyword-ranked search
  works either way; student-facing screens never show embedding mode names or
  fallback jargon. See the ML runtime caveat above.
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

For semantic search locally without Docker, install the optional ML runtime
(`sentence-transformers`, `torch`, `numpy`) into the backend venv or set
`EMBEDDING_PROVIDER=hashing` for a deterministic offline embedding/search demo
(local-only, refused in production). Without either, the default configuration
serves keyword-only search and embedding jobs fail honestly with
`EMBEDDING_UNAVAILABLE`. The local verification venv has the runtime and a real
CPU BGE benchmark is recorded in [live-eval-report.md](live-eval-report.md).
After ingesting projects, run `python -m app.cli enrich --limit 100` and
backfill vectors with `python -m app.cli embed` (optionally `--project <uuid>`
or `--limit N --force`) or enqueue the matching backfill jobs, then start the
API/worker as above. No additional schema migration is required because all
tables already exist in `0001_initial_schema`.

To inspect migration state or verify model/migration parity:

```powershell
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe check
```

## 5. Production Direction (with Phase 10 Assets)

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
  six connector handlers plus `enrich_project`/`enrichment_backfill`/
  `embed_project`/`embedding_backfill`, and heartbeats while idle).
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
   `/api/v1/taxonomies`. No later phase adds a migration (all tables/indexes
   already exist from `0001_initial_schema`); run enrichment/embedding backfills
   after deploying when needed and allowed, then smoke-check authenticated
   search, project detail, comparison/summary, report/roadmap, dashboard, and
   job polling flows.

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
- Configure `EMAIL_PROVIDER=smtp`, `SMTP_HOST`/credentials, `SMTP_FROM_EMAIL`,
  `APP_PUBLIC_URL`, and `SMTP_USE_TLS` in production (with
  `AUTH_DEV_LOG_TOKENS=false`). With `APP_ENV=production`, startup fails loudly
  unless `EMAIL_PROVIDER=smtp` and `SMTP_HOST` are configured, preventing
  silently discarded verification/reset emails. `SmtpTokenDelivery` is
  unit-tested with mocked transports; send a real verification/reset email smoke
  test before relying on these flows.
- Optional `GITHUB_TOKEN`/`HUGGINGFACE_TOKEN` credentials are server-only and
  optional; use least-privilege tokens and reserve scopes for future write
  features. Manual token validation/rotation automation is not implemented.
- `EMBEDDING_PROVIDER=hashing` is refused when `APP_ENV=production`; keep the
  default local `sentence_transformers` provider there with a compatible ML
  runtime. Ranking weights/freshness horizon are operator configuration; invalid
  weight JSON (unknown keys, values outside 0–1, or a merged sum other than 1.0)
  fails startup validation. Search is authenticated, CSRF/origin-protected on
  `POST`, owner-scoped on `GET /search/{query_id}`, and rate-limited per user.
- Keep `AI_PROVIDER=disabled` unless a provider is approved. When enabling
  Ollama/OpenAI-compatible/Gemini, store keys in a secret manager, verify the
  outbound endpoint allowlist/network policy, and run live grounded-summary and
  project-improvement smoke/injection checks. `GET /api/v1/ai/status` reports
  availability so the UI hides AI actions when off; invalid output or failed
  calls never replace deterministic comparisons, reports, or roadmaps.
- Rotate database and provider credentials on a schedule and after suspected
  exposure.

### Observability and operations

- Collect stdout JSON logs (request ID, status, duration, auth events with user
  IDs/reason codes, worker events). Never ship raw verification/reset tokens
  from production; production configuration prevents the dev logger.
- Track readiness failures, 5xx rate, 429 rate (including per-user
  search/view/comparison/summary limits), search latency, worker backlog,
  enrichment/embedding failures (`worker.job_failed` with `EMBEDDING_*` codes),
  AI provider failure/timeout codes, and
  `worker.job_failed`/`worker.job_retry_scheduled`/`worker.job_lease_lost`
  events.
- Implemented logs cover request metadata, auth events, worker lifecycle, and
  search degradation warnings without query text. Dashboards/alerts, backup
  restore drills, retention jobs, and deployment automation remain operator/
  future work rather than shipped application code.

## 6. CI/CD Skeleton

`.github/workflows/ci.yml` runs on pushes to `main` and pull requests:

1. **Backend:** Python 3.12, `uv sync --locked --extra dev`, Ruff lint/format
   check, mypy, unit tests, and integration tests against a
   `pgvector/pgvector:pg16` service container with `TEST_DATABASE_URL` set.
   Integration tests exercise migrations, schema constraints, auth, CSRF, rate
   limits, profiles, taxonomy seeding, connectors, job worker behavior,
   enrichment/embedding backfill and jobs, hybrid search, Phase 6 project/saved/
   comparison/AI-summary flows, Phase 7 reports/roadmaps, Phase 8 dashboard/job
   ownership, and the CLI; connector tests use offline fixtures/mocked
   transports, SMTP is mocked, AI uses stub providers, and embedding tests use
   the deterministic hashing provider with no live network calls. The test suite
   creates and drops temporary databases for migration round-trip tests, so the
   CI database user needs `CREATEDB` (the `pgvector/pgvector` service superuser
   has it).
2. **Frontend:** Node 22, `npm ci`, ESLint, `npm run typecheck`
   (`next typegen && tsc --noEmit`), Vitest unit tests (`npm run test`, 88
   tests), and the production build.
3. **Compose config:** `docker compose config --quiet`.

Deployment jobs and Docker image builds are not configured in CI; validate
`docker compose build`/`up` and both Dockerfiles on a Docker-capable host.

## 7. Current Deployment Limitations (Phases 1–11)

- Docker CLI/daemon is absent on the verification machine, so Compose runtime
  behavior — image pulls/builds, the `migrate` service, container health checks,
  named-volume initialization, `frontend/Dockerfile`, and worker jobs in
  containers — has **not** been executed locally. The Compose file is YAML/
  config-validated in CI; run `docker compose up --build` and build both images
  on a Docker-capable host before relying on them.
- Local verification used PostgreSQL 16 + pgvector 0.6.2 and the integration
  suite instead of the Compose image; results are recorded in
  [progress.md](progress.md). The local worker-loop smoke verified startup/
  heartbeat/shutdown with no queued jobs, not live source calls.
- Automated source verification uses committed offline fixtures and mocked HTTP
  transports; a 23-record local catalog benchmark ingested real records, but
  live API schema checks are not part of CI. Validate live source behavior in a
  network-enabled environment before relying on it.
- A real CPU benchmark of cached `BAAI/bge-small-en-v1.5` measured with the
  optional runtime is recorded in [live-eval-report.md](live-eval-report.md).
  The `embeddings` extra is declared in `backend/pyproject.toml` and installable
  via `pip install -e ".[embeddings]"` or the `INSTALL_EMBEDDINGS=true` Compose
  build arg; without it, keyword-ranked search still works and embedding jobs
  fail with `EMBEDDING_UNAVAILABLE`. Automated tests use the deterministic
  hashing provider and explicitly simulate the missing-runtime path.
- Live discovery is exposed to students: `POST /api/v1/search/discover` enqueues
  owner-scoped GitHub/arXiv/Hugging Face search jobs, the worker enriches and
  embeds new projects, and the frontend polls `GET /api/v1/jobs/{job_id}` before
  `POST /api/v1/search`. The `prefill` CLI remains available for operators and
  one-command catalog pre-fill; lower-level fetch/search/embed/enrich commands
  remain CLI-only. CLI-created jobs have no owner and are not visible through
  the owner-scoped job endpoint.
- SMTP token delivery is implemented and unit-tested with mocked transports;
  live delivery through a real mail provider was not exercised. Production
  startup refuses `EMAIL_PROVIDER=noop`/missing `SMTP_HOST`; in local
  development `AUTH_DEV_LOG_TOKENS=true` logs tokens instead.
- AI features use a server-side provider seam (`AI_PROVIDER=disabled` by
  default hides AI actions and returns `503 AI_DISABLED`); live
  Ollama/OpenAI-compatible/Gemini calls were not exercised in verification.
  Reports/roadmaps are deterministic and do not call AI even when
  `include_ai_narrative=true` (it reports `ai_status="unavailable"`).
- The frontend is a Next.js 16 build that calls the backend through server-side
  rewrites. `BACKEND_URL` is compiled at build time, so changing it requires a
  rebuild; auth cookies are first-party on the frontend origin through the
  proxy. All 11 phase UI routes are built (16/16 routes); browser QA (Chrome +
  axe) was run for Phase 3 screens but was **not** rerun for Phase 5–8 screens
  (verified by lint, strict TypeScript, unit tests, production build, and live
  HTTP/HTML smoke checks).
- Remaining gaps: in-repo browser E2E suite (live discovery is covered by a
  backend FastAPI + worker integration test and frontend unit tests), retention
  cleanup (including old searches/results/counters/cache/jobs), streaming
  response-size limits, production security headers (CSP, HSTS, frame
  restrictions) at the hosting/edge layer, and human-judged retrieval
  evaluation over a real ingested catalog. Cross-source/fuzzy deduplication is
  implemented in connector upserts.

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
  - `EMAIL_PROVIDER=smtp` and `SMTP_HOST=...` (startup refuses production without them)
  - `CORS_ORIGINS=["https://your-frontend.example"]`
  - `TRUSTED_PROXY_HOPS` matched to your actual reverse-proxy depth (`0`–`5`)
- **Secrets management:** Supply `DATABASE_URL`, optional `GITHUB_TOKEN`,
  `HUGGINGFACE_TOKEN`, `SMTP_PASSWORD`, `OPENAI_API_KEY`, and `GEMINI_API_KEY`
  only through your host's secret manager. Keep `AI_PROVIDER=disabled` until an
  LLM rollout is approved, and configure `EMAIL_PROVIDER=smtp` with
  `APP_PUBLIC_URL`/`SMTP_*` for live auth emails.
- **Observability:** Monitor `/api/v1/health` (liveness), `/api/v1/ready`
  (PostgreSQL + pgvector readiness), `X-Request-ID` correlation headers, and
  structured JSON logs from API and worker processes.
- **Pre-launch gaps remaining:** Execute `docker compose up --build` and build
  both Dockerfiles on a Docker-capable host/CI runner; build with
  `INSTALL_EMBEDDINGS=true` (or install the extra) in the API/worker image if
  semantic search is enabled; smoke-test live SMTP delivery, hosted AI providers
  (if enabled), and live connectors; run human-judged retrieval evaluation;
  configure edge security headers; and add retention cleanup.
