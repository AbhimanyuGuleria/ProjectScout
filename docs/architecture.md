# Architecture

**Status:** Baseline architecture. Phase 1 implements the runtime foundation;
Phase 2 implements the 30-table schema, Alembic migrations, taxonomy seeding,
email/password auth with cookie sessions and CSRF protection, student profile
services, and database-backed auth rate limits; Phase 3 adds the Next.js
frontend foundation; Phase 4 implements GitHub, arXiv, and Hugging Face source
connectors with PostgreSQL payload caching, source rate limits,
provenance-preserving ingestion, a durable job worker, and offline fixtures;
and Phase 5 implements local embeddings, pgvector + full-text RRF retrieval, a
deterministic ten-component weighted ranker, the search API, and the search UI.
AI features (summaries, gap analysis, roadmaps), project detail pages, saved
projects, and comparisons remain planned.

## 1. System Context

```mermaid
flowchart LR
    subgraph Browser["User browser"]
        UI["Next.js UI<br/>React, TypeScript, Tailwind"]
    end

    subgraph Frontend["Frontend origin - Vercel in production"]
        Rewrite["Same-origin /api/v1/* rewrite"]
    end

    subgraph Backend["FastAPI modular monolith - Docker-hosted"]
        API["API process<br/>FastAPI + Pydantic"]
        Worker["Worker process<br/>job consumer"]
    end

    DB[("PostgreSQL 16<br/>+ pgvector")]
    Sources["Source APIs<br/>GitHub, arXiv, Hugging Face"]
    AI["AI providers<br/>Ollama, OpenAI-compatible, Gemini, or disabled"]

    UI -->|"same-origin requests"| Rewrite
    Rewrite -->|"HTTP + cookies"| API
    API -->|"SQL / asyncpg"| DB
    Worker -->|"SQL / job claiming"| DB
    Worker -->|"connector calls"| Sources
    Worker -->|"validated structured output"| AI
    API -->|"optional structured output"| AI
```

Canonical source file: [`diagrams/system-architecture.mmd`](diagrams/system-architecture.mmd).

## 2. Key Decisions

| Decision | Choice | Rationale |
| --- | --- | --- |
| Backend shape | Modular monolith in FastAPI | One deployable codebase for a solo/small team; module boundaries without microservice overhead. |
| Background work | Separate worker process using the PostgreSQL `jobs` table and `FOR UPDATE SKIP LOCKED` | Durable jobs without Redis or Celery; one database to operate. Phase 4 adds transactional claiming, leases, retry/backoff, and connector job handlers. |
| Frontend/API boundary | Browser talks only to the Next.js origin; `/api/v1/*` is rewritten to FastAPI | Backend URLs and secrets stay server-side; cookies remain first-party and the backend origin is not part of browser configuration. |
| Database | PostgreSQL 16 + pgvector | Relational system of record, full-text search, vector similarity, and job queue in one service. |
| Auth and sessions | Server-side opaque sessions in `auth_sessions` (SHA-256 hashed), Argon2id passwords, `HttpOnly` session cookie plus JS-readable CSRF cookie | Revocable sessions without JWT storage or an extra session store; CSRF defense works with the same-origin proxy. |
| Rate limiting | Fixed-window counters in PostgreSQL (`rate_limit_counters`) | Shared across API replicas without Redis; hashed IP/account bucket keys. |
| Enumerations | VARCHAR columns with generated `CHECK` constraints | Reversible migrations without native-enum type churn. |
| Embeddings | `BAAI/bge-small-en-v1.5`, local SentenceTransformers, 384 dimensions | Free local inference, good small-model retrieval quality, stable vector size. |
| Retrieval | pgvector cosine + PostgreSQL FTS, fused with RRF, then weighted ranker | Semantic and lexical recall with deterministic, tunable final ranking. |
| AI | Provider interface: Ollama by default; OpenAI-compatible; Gemini; disabled | Local/free default, optional hosted quality, AI can be turned off without breaking core features. |
| Local runtime | Docker Compose: `db`, one-shot `migrate`, `api`, `worker`; Next.js runs on host | Simple reproducible backend stack; frontend dev server and Vercel deployment share the same Next.js code. |
| Production direction | Vercel frontend + Docker-hosted FastAPI + managed PostgreSQL with pgvector | Managed edge frontend, controlled backend container, managed database operations. |

## 3. Runtime Topology

### Local development

- `db`: `pgvector/pgvector:pg16`, published on host port `5432` by default,
  named volume `postgres_data`, and one-time extension initialization from
  `infra/postgres/init/001_extensions.sql`.
- `migrate`: one-shot service built from `backend/Dockerfile`; waits for `db`
  health, then runs `alembic upgrade head && python -m app.cli seed-taxonomy`
  and exits.
- `api`: built from `backend/Dockerfile`; Uvicorn with reload for development;
  source directory `backend/app` mounted read-only; starts after `db` is healthy
  and `migrate` completes successfully.
- `worker`: same image, command `python -m app.worker`; same dependency on `db`
  and `migrate`. It claims queued connector jobs (`FOR UPDATE SKIP LOCKED`),
  leases/retries them, runs the registered connector handlers using the same
  source service as the CLI, and logs database/pgvector heartbeats. With no
  queued jobs it idles and heartbeats.
- `frontend`: `npm run dev` on the host; rewrites `/api/v1/*` to
  `BACKEND_URL` (default `http://localhost:8000`).

A Docker-less fallback uses `pgserver` (bundled PostgreSQL 16 + pgvector) and
runs `alembic upgrade head` + `seed-taxonomy` directly in the backend venv. It
is not a production topology; see [deployment.md](deployment.md).

### Production

- Next.js on Vercel, with `BACKEND_URL` set to the public HTTPS origin of the
  FastAPI service at build time.
- FastAPI container on a Docker-capable host (no `--reload`, non-root user).
- Worker container from the same image.
- Managed PostgreSQL with the `vector` extension available; migrations run as a
  controlled release step before new API/worker versions roll out.

## 4. Request Lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant N as Next.js origin
    participant F as FastAPI
    participant D as PostgreSQL + pgvector
    B->>N: GET /api/v1/ready (same origin)
    N->>F: Rewrite to BACKEND_URL/api/v1/ready
    F->>F: Request context middleware (request ID, logs)
    F->>D: SELECT 1 and read vector extension version
    alt Database and pgvector ready
        D-->>F: Extension version
        F-->>N: 200 with status ready
    else Dependency unavailable
        D-->>F: Error or extension missing
        F-->>N: 503 with status not_ready
    end
    N-->>B: Proxied response and X-Request-ID
```

Canonical source file: [`diagrams/request-flow.mmd`](diagrams/request-flow.mmd).

### Middleware and error handling (Phase 1)

1. `RequestContextMiddleware` accepts a well-formed incoming `X-Request-ID`
   (1–64 characters from `A-Z`, `a-z`, `0-9`, `.`, `_`, `-`) or generates a
   32-character hex ID. The ID is attached to `request.state`, bound to
   structured logs, returned in the `X-Request-ID` response header, and included
   in error bodies. `CORSMiddleware` wraps it so preflights are answered outside
   the request-context handler.
2. `CORSMiddleware` allows only configured origins, credentials, and an explicit
   header/method allowlist (`Content-Type`, `Authorization`, `X-Request-ID`,
   `X-CSRF-Token`). Normal browser traffic is same-origin through the Next.js
   rewrite; CORS is a controlled fallback for direct API access.
3. Endpoints run and return validated Pydantic models.
4. Errors use a single envelope: `{"error": {"code", "message", "request_id", "details"?}}`.
   Expected errors, HTTP errors, validation errors, and unexpected errors are
   all normalized. Unexpected errors return a generic message and never expose
   stack traces, secrets, or raw input values.
5. Logs are human-readable in `development` and JSON in `test`/`production`,
   emitted to stdout with timestamp, level, request ID, method, path, status,
   and duration. Exception logs include only the error type.

### Authenticated mutation lifecycle (Phase 2)

For a request such as `PUT /api/v1/me/profile` with cookies and
`X-CSRF-Token`:

1. CORS/request-context middleware assigns the request ID and logs completion.
2. The origin guard checks the `Origin` header against `CORS_ORIGINS` (or the
   request origin) and rejects `Sec-Fetch-Site: cross-site`.
3. `get_current_auth` reads `projectscout_session`, looks up the SHA-256 token
   hash in `auth_sessions`, verifies it is not revoked or beyond idle/absolute
   expiry, verifies the user is active, then updates `last_seen_at` and slides
   `expires_at` up to the absolute cap.
4. `require_csrf` requires `X-CSRF-Token` to match both the `projectscout_csrf`
   cookie and the session's stored CSRF hash.
5. The service layer loads or updates only rows owned by the authenticated
   `user_id`, validates taxonomy references, and commits. Failures roll back
   and return the standard error envelope.
6. Unauthenticated auth endpoints (`register`, `login`, `verify-email`,
   password-reset request/confirm) run through the same origin guard and
   database-backed rate limiter; login issues the session row and sets both
   cookies.

## 5. Backend Module Layout

```text
backend/
├── alembic.ini
├── alembic/
│   ├── env.py                Async Alembic environment (DATABASE_URL from Settings)
│   └── versions/
│       └── 0001_initial_schema.py   30-table initial schema (reversible)
├── app/
│   ├── main.py               App factory, lifespan, middleware, routers
│   ├── worker.py             Job claiming/leasing/retry loop, connector + embedding handlers
│   ├── cli.py                check-db, seed-taxonomy, fetch, search, enqueue, embed
│   ├── connectors/           Source connector contracts/HTTP client, GitHub, arXiv, Hugging Face
│   ├── core/
│   │   ├── config.py         Settings, production guards
│   │   ├── logging.py        structlog configuration
│   │   ├── middleware.py     Request ID + request logging
│   │   ├── errors.py         AppError and exception handlers
│   │   └── security.py       Argon2id helpers, token hashing, auth cookies
│   ├── db/
│   │   ├── base.py           Declarative base, naming convention, UUID/timestamp mixins
│   │   ├── session.py        Engine/session factories, readiness checks
│   │   ├── seed_data.py      Canonical taxonomy definitions
│   │   └── seed.py           Idempotent taxonomy seeding
│   ├── models/
│   │   ├── enums.py          Controlled vocabularies (StrEnum)
│   │   ├── types.py          VARCHAR + CHECK enum type helper
│   │   ├── identity.py       users, auth_sessions, auth_tokens, student_profiles,
│   │   │                     user_skills, user_domains
│   │   ├── taxonomy.py       branches, specializations, domains, categories, skills,
│   │   │                     branch_domains, specialization_domains
│   │   ├── projects.py       projects, project_sources, project_embeddings,
│   │   │                     project_technologies, project_domains, project_categories
│   │   ├── personalization.py search_queries, search_results, saved_projects,
│   │   │                     project_views, project_comparisons, comparison_projects,
│   │   │                     generated_roadmaps, analysis_reports
│   │   └── operations.py     jobs, connector_cache, rate_limit_counters
│   ├── schemas/              health, auth, taxonomy, profile, search Pydantic models
│   ├── services/
│   │   ├── auth.py           Register/login/session/verify/reset logic
│   │   ├── token_delivery.py Token delivery protocol, no-op, dev logging adapter
│   │   ├── profile.py        Profile, skills, and domain services
│   │   ├── taxonomy.py       Public taxonomy queries
│   │   ├── rate_limit.py     Fixed-window DB rate limiter (auth + per-user search)
│   │   ├── connectors.py     Cache, source rate limits, provenance ingestion, fetch/search flows
│   │   ├── jobs.py           Idempotent job enqueue and JSON serialization
│   │   ├── embeddings.py     Local BGE/hashing providers, document composition, backfill
│   │   ├── retrieval.py      pgvector cosine + PostgreSQL FTS candidates and RRF fusion
│   │   ├── ranking.py        Deterministic ten-component weighted ranker + explanations
│   │   └── search.py         Search validation, orchestration, persistence, owner reads
│   └── api/
│       ├── deps.py           Settings/DB/session/auth/CSRF/origin/client-IP deps
│       └── v1/
│           ├── router.py     Version 1 router aggregation
│           └── endpoints/    health, auth, taxonomy, profile, search
├── tests/
│   ├── unit/                 Config, security, schemas, deps, delivery, seed data,
│   │                         connector HTTP/parsers, worker helpers, embeddings,
│   │                         retrieval/RRF, ranking, search schemas
│   ├── integration/          Migrations, auth, CSRF, rate limits, profile, taxonomy,
│   │                         connectors, jobs/worker, connector CLI, embeddings,
│   │                         hybrid search/filters/ownership replays
│   └── fixtures/connectors/  Committed offline GitHub/arXiv/Hugging Face payloads
├── Dockerfile                Python 3.12 slim + alembic.ini/alembic for release step
└── pyproject.toml / uv.lock  Dependencies, tools, dev/localdb extras
```

### Implemented surface through Phase 5

- **System:** `GET /health`, `GET /api/v1/health` (liveness);
  `GET /ready`, `GET /api/v1/ready` (PostgreSQL + `vector` readiness, 503 with
  stable detail when not ready). Root aliases are hidden from OpenAPI.
- **Auth:** `POST /api/v1/auth/register` (generic 202),
  `POST /api/v1/auth/login` (session + CSRF cookies),
  `POST /api/v1/auth/logout` (CSRF, revoke, clear cookies),
  `GET /api/v1/auth/session`, `POST /api/v1/auth/verify-email`,
  `POST /api/v1/auth/password-reset/request` (generic 202), and
  `POST /api/v1/auth/password-reset/confirm`.
- **Taxonomy:** `GET /api/v1/taxonomies`, `GET /api/v1/branches` (public).
- **Profile:** `GET /api/v1/me/profile`, `PUT /api/v1/me/profile`,
  `PUT /api/v1/me/skills`, `PUT /api/v1/me/domains` (authenticated; mutations
  CSRF-protected).
- **Source connectors (Phase 4, CLI/worker only):** GitHub repository fetch and
  repository search, arXiv ID fetch and paper search, and Hugging Face
  model/dataset/space fetch and search. Connectors normalize records and ingest
  `projects`/`project_sources` through the service layer; no HTTP API or
  frontend exposes connector search/ingest yet.
- **Retrieval and ranking (Phase 5):** `POST /api/v1/search` validates a
  trimmed 2–300 character query, limit 1–50, and hard filters, applies
  authenticated CSRF/origin rules and a per-user 30/60 s rate limit, fuses
  pgvector cosine (active embedding config) and PostgreSQL FTS candidates with
  RRF (`k=60`), ranks with the ten-component weighted formula, persists query
  and result snapshots, and returns score contributions plus deterministic
  explanations. `GET /api/v1/search/{query_id}` replays an owner-scoped search
  (`404` for other users). Missing query embeddings degrade to keyword-only
  retrieval with `degraded_reason="EMBEDDING_UNAVAILABLE"`.
- **Embeddings:** `app/services/embeddings.py` builds deterministic documents
  from project facts/tags, stores L2-normalized 384-dimensional vectors in
  `project_embeddings` keyed by model/config, defaults to local
  `BAAI/bge-small-en-v1.5` via optional `sentence-transformers`, and offers a
  deterministic `hashing` provider for offline tests (rejected in production).
- **CLI:** `python -m app.cli check-db`, `seed-taxonomy`,
  `fetch github|arxiv|huggingface`, `search github|arxiv|huggingface`,
  `enqueue`, and `embed [--project UUID ...] [--limit N] [--force]` (JSON
  output; non-zero exit on failure).
- **Worker:** `python -m app.worker` claims/leases/retries queued jobs and
  handles the six connector job types plus `embed_project` and
  `embedding_backfill`; it logs lifecycle events and a DB/pgvector heartbeat
  every 30 seconds.
- **Frontend (Phase 5 addition):** `/workspace/search` provides the query form,
  hard-filter panel, loading/empty/error/degraded states, and result cards with
  score breakdowns, provenance links, derived tags, and heuristic enrichment
  kept visually separate. Workspace navigation and overview now mark Phases 1–5
  live and Phase 6+ planned.
- **Schema:** 30 tables via Alembic revision `0001_initial_schema`; seed
  taxonomy counts 8/34/29/8/60 terms and 53/96 mappings. Phases 4 and 5 reuse
  the existing `jobs`, `connector_cache`, `projects`, `project_sources`,
  `project_embeddings`, `search_queries`, `search_results`, and
  `rate_limit_counters` tables; no new migration was added.

See [api.md](api.md) for request/response contracts and [database.md](database.md)
for schema details.

### Configuration

`Settings` (pydantic-settings) loads environment variables and `.env`:

| Variable | Default | Notes |
| --- | --- | --- |
| `APP_ENV` | `development` | `development`, `test`, or `production`. |
| `DEBUG` | `false` | FastAPI debug flag; keep false outside local debugging. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`. |
| `DATABASE_URL` | local Compose default | `postgres://` and `postgresql://` are normalized to `postgresql+asyncpg://`; non-PostgreSQL URLs are rejected. |
| `CORS_ORIGINS` | local frontend origins | JSON array or comma-separated list; also used by origin checks on browser mutations. |
| `COOKIE_SECURE` | `true` | Cookie `Secure` flag; `false` refused when `APP_ENV=production`. |
| `SESSION_IDLE_TTL_SECONDS` | `604800` (7 days) | Sliding idle expiry; minimum 60; must not exceed absolute TTL. |
| `SESSION_ABSOLUTE_TTL_SECONDS` | `2592000` (30 days) | Hard session lifetime cap; minimum 60. |
| `EMAIL_VERIFICATION_TTL_SECONDS` | `86400` (24 hours) | Verification token lifetime; minimum 60. |
| `PASSWORD_RESET_TTL_SECONDS` | `3600` (1 hour) | Password-reset token lifetime; minimum 60. |
| `AUTH_DEV_LOG_TOKENS` | `false` | Logs raw verification/reset tokens in non-production only; refused when `APP_ENV=production`. |
| `TRUSTED_PROXY_HOPS` | `0` | Number of trusted reverse proxies for `X-Forwarded-For` client IP resolution in rate limiting (`0..5`). |
| `RATE_LIMIT_ENABLED` | `true` | Master switch for auth rate limits (tests/local tuning only). |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | `900` (15 minutes) | Fixed window length; minimum 1. |
| `LOGIN_RATE_LIMIT_ACCOUNT` | `10` | Per-account login attempts per window. |
| `LOGIN_RATE_LIMIT_IP` | `60` | Per-IP login attempts per window. |
| `REGISTER_RATE_LIMIT_IP` | `20` | Per-IP registration requests per window. |
| `VERIFY_EMAIL_RATE_LIMIT_IP` | `30` | Per-IP verification attempts per window. |
| `PASSWORD_RESET_RATE_LIMIT_ACCOUNT` | `5` | Per-account reset requests per window. |
| `PASSWORD_RESET_RATE_LIMIT_IP` | `20` | Per-IP reset requests per window. |
| `PASSWORD_RESET_CONFIRM_RATE_LIMIT_IP` | `20` | Per-IP reset confirmations per window. |
| `GITHUB_TOKEN`, `HUGGINGFACE_TOKEN` | unset (`None`) | Optional server-side source bearer tokens; blank/whitespace is treated as unset; never exposed to clients or stored in payloads/cache. |
| `CONNECTOR_CACHE_ENABLED` | `true` | Use PostgreSQL `connector_cache` for source payloads. |
| `CONNECTOR_CACHE_TTL_SECONDS` | `3600` | Cache TTL, minimum 1. |
| `CONNECTOR_HTTP_TIMEOUT_SECONDS` | `15` | Outbound request timeout (`>0..120`). |
| `CONNECTOR_HTTP_MAX_RETRIES` | `2` | Bounded retries per request (`0..10`). |
| `CONNECTOR_HTTP_BACKOFF_BASE_SECONDS` | `1` | Exponential backoff base (`0..60`). |
| `CONNECTOR_HTTP_MAX_BACKOFF_SECONDS` | `30` | Backoff cap (`0..300`), must be at least base. |
| `CONNECTOR_HTTP_MAX_RESPONSE_BYTES` | `5242880` | Response-size cap (`1024..50 MiB`). |
| `CONNECTOR_RATE_LIMIT_ENABLED` | `true` | Master switch for per-source connector rate limits. |
| `GITHUB_RATE_LIMIT_REQUESTS`, `GITHUB_RATE_LIMIT_WINDOW_SECONDS` | `60`, `3600` | Per-source fixed window. |
| `ARXIV_RATE_LIMIT_REQUESTS`, `ARXIV_RATE_LIMIT_WINDOW_SECONDS` | `1`, `3` | Per-source fixed window. |
| `HUGGINGFACE_RATE_LIMIT_REQUESTS`, `HUGGINGFACE_RATE_LIMIT_WINDOW_SECONDS` | `60`, `60` | Per-source fixed window. |
| `WORKER_POLL_INTERVAL_SECONDS` | `2` | Idle poll sleep (`0.1..60`). |
| `WORKER_LEASE_SECONDS` | `120` | Job lease duration (`10..3600`). |
| `WORKER_HEARTBEAT_SECONDS` | `30` | DB/pgvector heartbeat interval (`5..3600`). |
| `WORKER_RETRY_BACKOFF_SECONDS` | `30` | Base worker retry backoff (`0..3600`). |
| `WORKER_RETRY_MAX_BACKOFF_SECONDS` | `3600` | Worker retry backoff cap (`0..86400`), must be at least base. |
| `WORKER_ID` | unset | Optional stable worker ID (max 100 chars); defaults to host/pid/random. |
| `EMBEDDING_PROVIDER` | `sentence_transformers` | Local embedding backend: `sentence_transformers` or deterministic `hashing`; `hashing` is refused when `APP_ENV=production`. |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Local Hugging Face model ID (1–120 chars). |
| `EMBEDDING_MODEL_REVISION` | `main` | Model revision (1–64 chars). |
| `EMBEDDING_DEVICE` | `cpu` | Torch device string passed to SentenceTransformers (`cpu`, `cuda`, etc.). |
| `EMBEDDING_BATCH_SIZE` | `32` | Document encoding batch size (`1..256`). |
| `EMBEDDING_MAX_DOCUMENT_CHARS` | `6000` | Deterministic project-document truncation limit (`500..20000`). |
| `SEARCH_VECTOR_CANDIDATES` | `30` | pgvector candidate limit (`1..200`). |
| `SEARCH_KEYWORD_CANDIDATES` | `30` | PostgreSQL FTS candidate limit (`1..200`). |
| `SEARCH_CANDIDATE_POOL_LIMIT` | `50` | Fused/ranked candidate pool cap (`1..200`). |
| `SEARCH_RRF_K` | `60` | Reciprocal Rank Fusion constant (`1..1000`). |
| `SEARCH_RATE_LIMIT_REQUESTS` | `30` | Per-user search requests per window (minimum 1). |
| `SEARCH_RATE_LIMIT_WINDOW_SECONDS` | `60` | Per-user search fixed window in seconds (minimum 1). |
| `RANKING_FRESHNESS_HORIZON_DAYS` | `730` | Source recency horizon (`1..3650` days). |
| `RANKING_WEIGHTS` | defaults sum to 1.0 | Optional JSON object overriding a subset of the ten component weights; merged weights must sum to 1.0. |
| `APP_NAME`, `APP_VERSION`, `API_V1_PREFIX` | app defaults | Internal metadata; usually left unchanged. |

All numeric settings are validated at startup; invalid values fail fast.

## 6. Background Processing

The `jobs` table and ORM model are part of the Phase 2 schema; Phase 4 activates
the worker loop (`backend/app/worker.py`). On each claim cycle the worker
expires running jobs whose lease ended after maximum attempts
(`WORKER_LEASE_EXPIRED`), then transactionally claims one eligible job (queued
and due, or running with an expired lease and attempts remaining):

```sql
SELECT id
FROM jobs
WHERE (status = 'queued' AND run_at <= now())
   OR (status = 'running' AND lease_expires_at <= now() AND attempts < max_attempts)
ORDER BY priority DESC, run_at ASC, created_at ASC
FOR UPDATE SKIP LOCKED
LIMIT 1;
```

Claiming increments `attempts`, sets `status='running'`, `locked_at`,
`locked_by`, and `lease_expires_at`, and clears prior result/error fields.
Handlers run by job type with the same connector services as the CLI; results
or errors are stored in the job row, and completion/failure updates require the
job to still be running and owned by the same `worker_id`. Retryable connector
or rate-limit failures re-queue with capped exponential backoff and
`retry_after` guidance while attempts remain; non-retryable, invalid, or
unexpected failures fail terminally. Multiple workers can run safely because
locked rows are skipped. With no eligible jobs the loop sleeps for
`WORKER_POLL_INTERVAL_SECONDS` and emits a DB/pgvector heartbeat.

Registered job types and payloads:

| Job type | Required payload | Optional payload |
| --- | --- | --- |
| `github_fetch` | `owner`, `repo` | — |
| `github_search` | `query` | `limit` |
| `arxiv_fetch` | `ids` (non-empty list, max 50) | — |
| `arxiv_search` | `query` | `limit` |
| `huggingface_fetch` | `resource` (`model`/`dataset`/`space`), `repo_id` | — |
| `huggingface_search` | `query` | `resource`, `limit` |
| `embed_project` | `project_id` | `force` (boolean) |
| `embedding_backfill` | — | `project_ids` (list), `limit`, `force` |

`enqueue` accepts an idempotency key, priority (`-100..100`), and
`max_attempts` (`1..100`); duplicate idempotency keys return the existing job.

## 7. Source and AI Boundaries

- Source connectors are isolated modules under `app/connectors/` that call only
  allowlisted public API hosts over HTTPS, with optional server-side bearer
  tokens, timeouts, bounded retries, and response-size checks. Payloads are
  cached in PostgreSQL and source calls consume per-source rate-limit buckets.
  Normalized records always keep source identity, source URL, attribution,
  raw payload, and the payload fetch time as `retrieved_at`.
- Heuristic enrichment (for example, inferred difficulty or technology tags) is
  stored as derived data and never overwrites raw source facts. The schema keeps
  enrichment fields and confidence values separate on `projects` and the
  classification tables.
- AI calls go through one provider interface. Structured output is validated by
  Pydantic, cannot contain URL fields, and cites stored evidence IDs only.
- The UI turns evidence IDs into links using database records. An AI response
  alone can never create a clickable external URL.

See [ai-ml-methodology.md](ai-ml-methodology.md) and
[data-pipeline.mmd](diagrams/data-pipeline.mmd).

## 8. Phase 2 Boundaries

Implemented: 30-table SQLAlchemy model layer and reversible Alembic migration;
idempotent taxonomy seed data/CLI (8 branches, 34 specializations, 29 domains,
8 categories, 60 skills and mappings); Argon2id password auth with generic
registration/login/reset responses; server-side sessions with idle/absolute
expiry, sliding refresh, revocation, and disabled-user rejection; `HttpOnly`
session and CSRF cookies; CSRF + origin enforcement for mutations; single-use
hashed email-verification and password-reset tokens; token delivery adapter
seam; database-backed fixed-window auth rate limits; public taxonomy APIs;
authenticated profile/skills/domains APIs with branch-specialization
consistency; unit and PostgreSQL integration tests; updated Compose `migrate`
service and environment examples.

## 9. Phase 3 Boundaries (Frontend Foundation)

Implemented: Tailwind CSS 4 “deep-space observatory” design system and shared
accessible UI primitives; typed same-origin API client (`src/lib/api.ts`) with
cookie credentials, CSRF header on mutations, error-envelope parsing, and
session-expired events; client-side `AuthProvider` bootstrap from
`GET /api/v1/auth/session`; landing page with live taxonomy orbit and
health/readiness status; real auth screens (`/login`, `/register`,
`/forgot-password`, `/reset-password`, `/verify-email`); workspace shell with
desktop sidebar and mobile bottom navigation; `/workspace` overview and
`/workspace/profile` independent section saves; custom 404, error, and global
error boundaries; Vitest unit tests wired into CI.

No backend source changed in Phase 3. Phase 3 did not implement email delivery,
source connectors, project ingestion, embeddings, hybrid search, ranking, saved
projects, comparisons, AI providers, gap analysis, roadmaps, retention cleanup,
production security headers, or an in-repo browser E2E suite. Phase 4 later
implemented source connectors and the jobs loop/handlers, and Phase 5 later
implemented embeddings, hybrid search, and ranking. Email delivery, project
details, saved projects, comparisons, AI features, roadmaps, retention cleanup,
production security headers, and an in-repo E2E suite remain unimplemented and
appear in the UI only as labelled “planned” items.

## 10. Phase 4 Boundaries (Source Connectors)

Implemented: shared connector contracts/HTTP client restricted to allowlisted
HTTPS hosts with no redirects, timeouts, bounded retries/backoff, response-size
checks, and stable error codes; GitHub REST repository fetch/search; arXiv Atom
ID fetch/search; Hugging Face Hub model/dataset/space fetch/search; PostgreSQL
`connector_cache` with canonical parameter hashes and TTL; database-backed
fixed-window per-source rate limits; provenance-preserving, deduplicating
ingestion into `projects`/`project_sources` under per-source advisory locks
without touching enrichment fields; idempotent job enqueue; worker
claim/lease/recovery/retry loop with handler validation; `fetch`, `search`, and
`enqueue` CLI commands; committed offline fixtures and deterministic unit/
integration coverage.

At the end of Phase 4 the Phase 3 frontend was unchanged. Not implemented in
Phase 4: public HTTP endpoints or UI for connector search/ingest, live source
smoke tests in CI, streaming response bodies, cross-source/fuzzy deduplication,
retention cleanup, and embedding/retrieval/ranking/AI features. Phase 5 later
implemented embeddings, retrieval, ranking, and the search API/UI; project
details, saved items, comparisons, reports, roadmaps, and job polling HTTP
routes remain planned.

## 11. Phase 5 Boundaries (Retrieval and Ranking)

Implemented: deterministic document composition and 384-dimensional normalized
vectors stored in `project_embeddings` with model/config versioning; local
`BAAI/bge-small-en-v1.5` provider via optional SentenceTransformers plus
deterministic offline `hashing` provider; `embed` CLI and
`embed_project`/`embedding_backfill` worker jobs with honest failure mapping;
hybrid pgvector cosine + PostgreSQL FTS retrieval with SQL hard filters and RRF
fusion; honest keyword-only degradation when query embeddings are unavailable;
deterministic ten-component weighted ranking with partial weight overrides,
status handling (`scored`/`no_preference`/`missing_evidence`), renormalized
active weights, score contributions, source-quality facts, and template
explanations; authenticated, CSRF/origin-checked, per-user rate-limited
`POST /search` and owner-scoped `GET /search/{query_id}` with persistence;
`/workspace/search` UI with filters, result cards, score breakdown, provenance
links, and degraded state.

Not implemented in Phase 5: real BGE model downloads/inference in the local
verification environment (ML runtime not installed), Docker runtime checks,
project detail pages, saved projects, comparisons, AI summaries/analysis/
roadmaps, heuristic enrichment generation rules, job polling, live source smoke
tests, and browser E2E/axe automation.
