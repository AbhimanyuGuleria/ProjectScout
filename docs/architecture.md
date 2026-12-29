# Architecture

**Status:** Baseline architecture. Phase 1 implements the runtime foundation;
Phase 2 implements the 30-table schema, Alembic migrations, taxonomy seeding,
email/password auth with cookie sessions and CSRF protection, student profile
services, and database-backed auth rate limits. Search, connectors, retrieval,
ranking, and AI features remain planned.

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
| Background work | Separate worker process using the PostgreSQL `jobs` table and `FOR UPDATE SKIP LOCKED` | Durable jobs without Redis or Celery; one database to operate. Table/model exist from Phase 2; claiming loop and handlers arrive in later phases. |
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
  and `migrate`. It currently logs a connectivity heartbeat; job handlers are
  not registered yet.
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
│   ├── worker.py             Worker entrypoint (DB heartbeat only; no job handlers yet)
│   ├── cli.py                check-db, seed-taxonomy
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
│   ├── schemas/              health, auth, taxonomy, profile Pydantic models
│   ├── services/
│   │   ├── auth.py           Register/login/session/verify/reset logic
│   │   ├── token_delivery.py Token delivery protocol, no-op, dev logging adapter
│   │   ├── profile.py        Profile, skills, and domain services
│   │   ├── taxonomy.py       Public taxonomy queries
│   │   └── rate_limit.py     Fixed-window DB rate limiter
│   └── api/
│       ├── deps.py           Settings/DB/session/auth/CSRF/origin/client-IP deps
│       └── v1/
│           ├── router.py     Version 1 router aggregation
│           └── endpoints/    health, auth, taxonomy, profile
├── tests/
│   ├── unit/                 Config, security, schemas, deps, delivery, seed data
│   └── integration/          Migrations, auth, CSRF, rate limits, profile, taxonomy
├── Dockerfile                Python 3.12 slim + alembic.ini/alembic for release step
└── pyproject.toml / uv.lock  Dependencies, tools, dev/localdb extras
```

### Implemented surface through Phase 2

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
- **CLI:** `python -m app.cli check-db` and
  `python -m app.cli seed-taxonomy` (JSON output; non-zero exit on failure).
- **Worker:** `python -m app.worker` logs startup, an honest notice that no job
  handlers are registered yet, and a DB/pgvector heartbeat every 30 seconds.
- **Schema:** 30 tables via Alembic revision `0001_initial_schema`; seed
  taxonomy counts 8/34/29/8/60 terms and 53/96 mappings.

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
| `APP_NAME`, `APP_VERSION`, `API_V1_PREFIX` | app defaults | Internal metadata; usually left unchanged. |

All numeric settings are validated at startup; invalid values fail fast.

## 6. Background Processing

The `jobs` table and ORM model are part of the Phase 2 schema. The worker will
claim queued jobs transactionally when handlers are added (Phase 4+):

```sql
SELECT id
FROM jobs
WHERE status = 'queued' AND run_at <= now()
ORDER BY priority DESC, run_at ASC
FOR UPDATE SKIP LOCKED
LIMIT 1;
```

The job row is marked running, a lease/attempt count is recorded, and handlers
run by job type. Results or errors are stored in the job row. Multiple workers
can run safely because locked rows are skipped.

Phase 2 implements only the schema and the worker's connectivity heartbeat. No
job-claiming loop, handlers, or retries are active yet; the worker logs
`worker.job_loop_pending` on startup.

## 7. Source and AI Boundaries

- Source connectors are isolated modules that call public APIs with documented
  authentication, timeouts, and bounded retries. Normalized records always keep
  source identity, source URL, and `retrieved_at`.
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

No backend source changed in Phase 3. Not implemented yet: email delivery,
source connectors, project ingestion, embeddings, hybrid search, ranking, saved
projects, comparisons, AI providers, gap analysis, roadmaps, the jobs claiming
loop/handlers, retention cleanup, production security headers, or an in-repo
browser E2E suite. These are intentionally left for later phases and appear in
the UI only as labelled “planned” items.
