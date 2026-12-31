# Architecture

**Status:** All 11 roadmap phases are implemented. The architecture comprises
the FastAPI modular monolith and durable PostgreSQL worker, the 30-table
PostgreSQL 16 + pgvector schema in one reversible migration, cookie/CSRF auth
and profiles, source connectors with caching and provenance, deterministic
embeddings with hybrid RRF retrieval and a ten-component ranker, project detail
and saved projects, deterministic comparison matrices with an optional grounded
AI summary seam (`AI_PROVIDER=disabled` by default), deterministic gap reports
and five-phase roadmaps, a live owner-scoped workspace dashboard, job polling,
and the Next.js 16 frontend covering landing/auth/workspace flows. See
[progress.md](progress.md) for verification evidence and honest environment
boundaries.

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
    API -->|"optional validated summary output"| AI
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
| AI | Provider interface: `disabled` by default; optional Ollama, OpenAI-compatible, or Gemini | AI can be turned off without breaking deterministic features; hosted/local providers are opt-in server-side configuration. |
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
  and `migrate`. It claims queued jobs (`FOR UPDATE SKIP LOCKED`),
  leases/retries them, runs connector, enrichment, and embedding handlers using
  the same services as the CLI, and logs database/pgvector heartbeats. With no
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
│   ├── worker.py             Job claiming/leasing/retry loop, connector/enrichment/embedding handlers
│   ├── cli.py                check-db, seed-taxonomy, fetch, search, enqueue, enrich, embed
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
│   ├── schemas/              health, auth, taxonomy, profile, search, projects,
│   │                         planning, and dashboard Pydantic models
│   ├── services/
│   │   ├── auth.py           Register/login/session/verify/reset logic
│   │   ├── token_delivery.py No-op, dev-log, and SMTP token delivery adapters
│   │   ├── profile.py        Profile, skills, and domain services
│   │   ├── taxonomy.py       Public taxonomy queries
│   │   ├── rate_limit.py     Fixed-window DB limiter (auth + per-user Phase 5/6 scopes)
│   │   ├── connectors.py     Cache, source rate limits, provenance ingestion, fetch/search flows
│   │   ├── jobs.py           Idempotent job enqueue (optional owner) and JSON serialization
│   │   ├── enrichment.py     Deterministic rule-v1 enrichment/tagging + backfill
│   │   ├── embeddings.py     Local BGE/hashing providers, document composition, backfill
│   │   ├── retrieval.py      pgvector cosine + PostgreSQL FTS candidates and RRF fusion
│   │   ├── ranking.py        Deterministic ten-component weighted ranker + explanations
│   │   ├── search.py         Search validation, orchestration, persistence, owner reads
│   │   ├── projects.py       Project detail, view tracking, saved projects
│   │   ├── comparisons.py    Deterministic matrices, evidence registry, grounded AI summaries
│   │   ├── ai.py             Provider seam, prompts, structured-output validation, URL guards
│   │   ├── planning.py       Gap analysis reports and five-phase learning roadmaps
│   │   └── dashboard.py      Owner-scoped live counts and recent activity
│   └── api/
│       ├── deps.py           Settings/DB/session/auth/CSRF/origin/client-IP deps
│       └── v1/
│           ├── router.py     Version 1 router aggregation
│           └── endpoints/    health, auth, taxonomy, profile, dashboard, jobs,
│                             search, projects, saved_projects, comparisons,
│                             analysis_reports, roadmaps
├── tests/
│   ├── unit/                 Config, security, schemas, deps, delivery, seed data,
│   │                         connector HTTP/parsers, worker helpers, embeddings,
│   │                         retrieval/RRF, ranking, search schemas, enrichment,
│   │                         comparisons/AI validation, planning, evaluation
│   ├── integration/          Migrations, auth, CSRF, rate limits, profile, taxonomy,
│   │                         connectors, jobs/worker, CLI, enrichment/embeddings,
│   │                         search, Phase 6–8 project/comparison/planning/dashboard flows
│   └── fixtures/             Offline connector payloads and golden-query evaluation fixture
├── Dockerfile                Python 3.12 slim + alembic.ini/alembic for release step
└── pyproject.toml / uv.lock  Dependencies, tools, dev/localdb extras
```

### Implemented surface through Phase 11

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
- **Source connectors and live discovery:** GitHub repository fetch/search,
  arXiv ID fetch/search, and Hugging Face model/dataset/space fetch/search.
  Connectors normalize records and ingest `projects`/`project_sources` through
  the service layer, merging duplicates across sources. Students trigger live
  search through `POST /api/v1/search/discover` (owner-scoped worker jobs, polled
  via `GET /api/v1/jobs/{job_id}`); lower-level fetch/search/enqueue commands
  remain CLI/operator tools.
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
- **Projects, saved projects, comparisons, AI seam (Phase 6):**
  `GET /api/v1/projects/{project_id}`, `POST /api/v1/projects/{project_id}/views`,
  owner-scoped `/api/v1/saved-projects`, 2–4 project deterministic comparison
  matrices at `/api/v1/comparisons`, and an optional grounded summary endpoint
  (`POST /api/v1/comparisons/{comparison_id}/summary`). The provider seam
  supports `disabled`, `ollama`, `openai_compatible`, and `gemini`; disabled
  returns `503 AI_DISABLED`. Summaries are Pydantic-validated, reject URL
  fields/text, verify project and evidence IDs against stored records, and
  record completed/failed status with provider metadata.
- **Planning (Phase 7):** owner-scoped deterministic `/api/v1/analysis-reports`
  (matched/missing/uncertain gap classification) and `/api/v1/roadmaps`
  (ordered five-phase heuristic plans with checkpoints and evidence IDs), each
  supporting list/read/create/delete with zero invented course links.
- **Dashboard and job polling (Phase 8):** `GET /api/v1/me/dashboard` provides
  live owner-scoped counts plus recent searches/views;
  `GET /api/v1/jobs/{job_id}` returns job metadata only for jobs owned by the
  caller. Deterministic `rule-v1` enrichment runs via `enrich` CLI and
  `enrich_project`/`enrichment_backfill` jobs.
- **CLI:** `python -m app.cli check-db`, `seed-taxonomy`,
  `fetch github|arxiv|huggingface`, `search github|arxiv|huggingface`,
  `enqueue`, `enrich [--project UUID ...] [--limit N] [--force]`, and
  `embed [--project UUID ...] [--limit N] [--force]` (JSON output; non-zero exit
  on failure).
- **Worker:** `python -m app.worker` claims/leases/retries queued jobs and
  handles the six connector job types plus `enrich_project`,
  `enrichment_backfill`, `embed_project`, and `embedding_backfill`; it logs
  lifecycle events and a DB/pgvector heartbeat every 30 seconds.
- **Frontend (Phases 3–11 plus gap-fix pass):** Next.js 16 App Router UI
  covering the landing page with natural-language search box, auth flows,
  workspace dashboard with Activity & Planning Hub, profile builder, search
  explorer with editable parsed chips and live discovery progress, project
  detail with grouped stored sources and optional AI improvement suggestions,
  saved shortlist, comparisons, gap reports/roadmaps, and plain-language
  error/empty/AI-disabled states. Student-facing copy uses plain language
  without internal phase/status wording.
- **Evaluation/deployment (Phases 9–11):** synthetic golden-query evaluation
  fixture and tests, adversarial prompt-injection/URL-rejection coverage,
  `frontend/Dockerfile`, Compose environment passthrough (AI, rate limits,
  SMTP), production/security checklists, and
  [live-eval-report.md](live-eval-report.md) recording a real local BGE CPU
  benchmark.
- **Schema:** 30 tables via Alembic revision `0001_initial_schema`; seed
  taxonomy counts 8/34/29/8/60 terms and 53/96 mappings. Phases 4–11 reuse the
  existing schema tables (`jobs`, `connector_cache`, `projects`,
  `project_sources`, `project_embeddings`, `search_queries`, `search_results`,
  `saved_projects`, `project_views`, `project_comparisons`,
  `comparison_projects`, `analysis_reports`, `generated_roadmaps`, and
  `rate_limit_counters`); no additional migration was added.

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
| `RATE_LIMIT_ENABLED` | `true` | Master switch for database-backed rate limits across auth and per-user search/view/comparison/summary scopes (tests/local tuning only). |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | `900` (15 minutes) | Fixed window length; minimum 1. |
| `LOGIN_RATE_LIMIT_ACCOUNT` | `10` | Per-account login attempts per window. |
| `LOGIN_RATE_LIMIT_IP` | `60` | Per-IP login attempts per window. |
| `REGISTER_RATE_LIMIT_IP` | `20` | Per-IP registration requests per window. |
| `VERIFY_EMAIL_RATE_LIMIT_IP` | `30` | Per-IP verification attempts per window. |
| `PASSWORD_RESET_RATE_LIMIT_ACCOUNT` | `5` | Per-account reset requests per window. |
| `PASSWORD_RESET_RATE_LIMIT_IP` | `20` | Per-IP reset requests per window. |
| `PASSWORD_RESET_CONFIRM_RATE_LIMIT_IP` | `20` | Per-IP reset confirmations per window. |
| `EMAIL_PROVIDER` | `noop` | Token delivery: `noop` or `smtp` (ignored while `AUTH_DEV_LOG_TOKENS=true`). |
| `APP_PUBLIC_URL` | `http://localhost:3000` | Public frontend origin used to build verification/reset links in emails. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS` | unset, `587`, unset, unset, `no-reply@projectscout.example`, `true` | Server-side SMTP delivery settings; `SMTP_HOST` is required when `EMAIL_PROVIDER=smtp` (hosted/password values are secrets). |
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
| `AI_PROVIDER` | `disabled` | Optional comparison-summary provider: `disabled`, `ollama`, `openai_compatible`, or `gemini`. |
| `AI_TIMEOUT_SECONDS`, `AI_MAX_RETRIES`, `AI_MAX_OUTPUT_TOKENS`, `AI_MAX_CONTEXT_CHARS` | `30`, `1`, `1200`, `12000` | AI request timeout, bounded retry count, token cap, and prompt context cap. |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, `OPENAI_API_KEY`, `GEMINI_MODEL`, `GEMINI_API_KEY` | local defaults, blank model/key placeholders | Server-side provider configuration; secrets never reach the browser. |
| `PROJECT_VIEW_RATE_LIMIT_REQUESTS`, `PROJECT_VIEW_RATE_LIMIT_WINDOW_SECONDS` | `120`, `60` | Per-user project-view tracking limit. |
| `COMPARISON_RATE_LIMIT_REQUESTS`, `COMPARISON_RATE_LIMIT_WINDOW_SECONDS` | `30`, `60` | Per-user comparison creation limit. |
| `SUMMARY_RATE_LIMIT_REQUESTS`, `SUMMARY_RATE_LIMIT_WINDOW_SECONDS` | `10`, `3600` | Per-user grounded AI summary limit (after provider-enabled check). |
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
| `enrich_project` | `project_id` | `force` (boolean) |
| `enrichment_backfill` | — | `project_ids` (list), `limit`, `force` |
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
- AI calls go through one provider interface (`AI_PROVIDER=disabled` by
  default; comparison summaries and project improvement suggestions). Structured
  output is validated by Pydantic and cannot contain URL fields/text; comparison
  summaries cite stored comparison evidence IDs only, and project improvement
  suggestions are grounded only in stored project fields. `GET /ai/status`
  reports availability so the UI hides AI actions when disabled. Deterministic
  comparisons, gap reports, and roadmaps never require AI.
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

No backend source changed in Phase 3. Later phases added SMTP token delivery,
source connectors and ingestion, embeddings, hybrid search/ranking, project
details, saved projects, comparisons with an optional AI summary seam,
deterministic gap reports and roadmaps, the dashboard, and job polling.
Live discovery (`POST /api/v1/search/discover` → worker source jobs →
enrich/embed → ranked `POST /api/v1/search`), the natural-language search box,
project improvement suggestions, and cross-source/fuzzy deduplication in
connector upserts were added later. Retention cleanup, production security
headers, and an in-repo browser E2E/axe suite remain future work.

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
retention cleanup, and embedding/retrieval/ranking/AI features. Later phases
implemented embeddings, retrieval, ranking, project/saved/comparison/planning/
dashboard/job routes, and live discovery via `POST /search/discover`; the
lower-level fetch/search/enqueue CLI commands remain operator tools.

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

Not implemented in Phase 5 itself: real BGE downloads/inference in the local
verification environment at the time (a real CPU benchmark was later recorded
in [live-eval-report.md](live-eval-report.md)), Docker runtime checks, project
detail pages, saved projects, comparisons, AI summaries/analysis/roadmaps,
heuristic enrichment rules, job polling, live source smoke tests, and browser
E2E/axe automation. Phases 6–8 subsequently implemented the product features;
Docker runtime checks, live provider/source smoke tests, and browser E2E/axe
automation remain environment/future boundaries.

## 12. Phase 6–8 Boundaries (Personalization, Planning, Dashboard)

Implemented: project detail with separated source/derived/heuristic fields and
per-user view tracking; idempotent saved projects; deterministic 2–4 project
comparison matrices with evidence registries; optional grounded comparison AI
summaries through one server-side provider seam with strict Pydantic output
validation, URL/link rejection, stored-evidence verification, bounded context/
timeouts/retries, and per-user limits; deterministic matched/missing/uncertain
gap reports and five-phase heuristic roadmaps with evidence IDs and zero
external course URLs; owner-scoped dashboard counts/recent activity; owner-scoped
job polling; deterministic `rule-v1` enrichment via CLI/worker; frontend routes
for project detail, saved shortlist, comparisons, reports/roadmaps, and the
Activity & Planning Hub.

Boundaries: comparison summaries and `POST /projects/{id}/improve` are the
AI-seam endpoints (availability is reported by `GET /ai/status`); `AI_PROVIDER`
defaults to `disabled` and live Ollama/OpenAI/Gemini calls were not exercised in
automated tests (deterministic stubs are used); `include_ai_narrative` on
reports/roadmaps reports `ai_status="unavailable"`; reports/roadmaps run
synchronously and are not job-backed; live discovery is exposed through
`POST /search/discover` plus worker jobs, while lower-level connector commands
remain CLI-only. Cross-source/fuzzy deduplication is implemented in connector
upserts; retention cleanup is not implemented.

## 13. Phase 9–11 Boundaries (Evaluation, Deployment, Portfolio)

Implemented: synthetic offline golden-query eval fixture and harness tests
(MRR/nDCG/recall/precision), adversarial prompt-injection/URL-injection and AI
validation coverage, regression suites, `frontend/Dockerfile` with build-time
`BACKEND_URL`, Compose passthrough for AI/rate-limit and SMTP settings,
production/security checklists, a real local CPU benchmark report for
`BAAI/bge-small-en-v1.5` versus hashing, and the engineering case study.

Boundaries: Docker/Compose images are configuration-reviewed in CI but were not
built or run on the local development host because Docker is unavailable there;
live source-API and live LLM provider checks are not part of CI; SMTP delivery
is mocked in tests rather than sent through a live mail provider; golden-query
judgments are synthetic rather than human-reviewed over a real ingested corpus;
and browser E2E/axe automation is not yet an in-repo gate.
