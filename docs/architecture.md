# Architecture

**Status:** Baseline architecture. Phase 1 implements the foundation subset
described at the end of this document; later components are planned.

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
| Background work | Separate worker process using the PostgreSQL `jobs` table and `FOR UPDATE SKIP LOCKED` | Durable jobs without Redis or Celery; one database to operate. |
| Frontend/API boundary | Browser talks only to the Next.js origin; `/api/v1/*` is rewritten to FastAPI | Backend URLs and secrets stay server-side; `HttpOnly` cookies remain first-party. |
| Database | PostgreSQL 16 + pgvector | Relational system of record, full-text search, vector similarity, and job queue in one service. |
| Embeddings | `BAAI/bge-small-en-v1.5`, local SentenceTransformers, 384 dimensions | Free local inference, good small-model retrieval quality, stable vector size. |
| Retrieval | pgvector cosine + PostgreSQL FTS, fused with RRF, then weighted ranker | Semantic and lexical recall with deterministic, tunable final ranking. |
| AI | Provider interface: Ollama by default; OpenAI-compatible; Gemini; disabled | Local/free default, optional hosted quality, AI can be turned off without breaking core features. |
| Local runtime | Docker Compose: `db`, `api`, `worker`; Next.js runs on host | Simple reproducible backend stack; frontend dev server and Vercel deployment share the same Next.js code. |
| Production direction | Vercel frontend + Docker-hosted FastAPI + managed PostgreSQL with pgvector | Managed edge frontend, controlled backend container, managed database operations. |

## 3. Runtime Topology

### Local development

- `db`: `pgvector/pgvector:pg16`, published on host port `5432` by default,
  named volume `postgres_data`, and one-time extension initialization from
  `infra/postgres/init/001_extensions.sql`.
- `api`: built from `backend/Dockerfile`; Uvicorn with reload for development;
  source directory `backend/app` mounted read-only; waits for `db` health.
- `worker`: same image, command `python -m app.worker`; waits for `db` health.
- `frontend`: `npm run dev` on the host; rewrites `/api/v1/*` to
  `BACKEND_URL` (default `http://localhost:8000`).

A Docker-less fallback uses `pgserver` (bundled PostgreSQL 16 + pgvector) for
development and verification. It is not a production topology; see
[deployment.md](deployment.md).

### Production

- Next.js on Vercel, with `BACKEND_URL` set to the public HTTPS origin of the
  FastAPI service at build time.
- FastAPI container on a Docker-capable host (no `--reload`, non-root user).
- Worker container from the same image.
- Managed PostgreSQL with the `vector` extension available.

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

### Middleware and error handling (implemented in Phase 1)

1. `RequestContextMiddleware` accepts a well-formed incoming `X-Request-ID`
   (1–64 characters from `A-Z`, `a-z`, `0-9`, `.`, `_`, `-`) or generates a
   32-character hex ID. The ID is attached to `request.state`, bound to
   structured logs, returned in the `X-Request-ID` response header, and included
   in error bodies.
2. `CORSMiddleware` allows only configured origins, credentials, and an explicit
   header/method allowlist. Because normal browser traffic is same-origin through
   the Next.js rewrite, CORS is a controlled fallback for direct API access.
3. Endpoints run and return validated Pydantic models.
4. Errors use a single envelope: `{"error": {"code", "message", "request_id", "details"?}}`.
   Expected errors, HTTP errors, validation errors, and unexpected errors are
   all normalized. Unexpected errors return a generic message and never expose
   stack traces, secrets, or raw input values.
5. Logs are human-readable in `development` and JSON in `test`/`production`,
   emitted to stdout with timestamp, level, request ID, method, path, status,
   and duration. Exception logs include only the error type.

## 5. Backend Module Layout

```text
backend/app/
├── main.py                  App factory, lifespan, middleware, routers
├── worker.py                Worker entrypoint (Phase 1: DB heartbeat only)
├── cli.py                   Operational CLI (Phase 1: check-db)
├── core/                    Settings, logging, error handlers, middleware
├── db/                      SQLAlchemy engine, session, readiness, ORM base
├── schemas/                 Pydantic request/response models
└── api/
    ├── deps.py              Shared dependencies
    └── v1/
        ├── router.py        Version 1 router aggregation
        └── endpoints/       Endpoint modules (Phase 1: health)
```

Planned Phase 2+ modules (not present yet): `services/`, `connectors/`,
`retrieval/`, `ai/`, `models/`, and `backend/alembic/`.

### Implemented Phase 1 surface

- `GET /health`, `GET /api/v1/health`: liveness with service, version, and
  environment metadata.
- `GET /ready`, `GET /api/v1/ready`: readiness requiring a working PostgreSQL
  connection and an installed `vector` extension. Returns `503` with
  `status: "not_ready"` and a stable `detail` (`database_unavailable` or
  `pgvector_missing`) otherwise.
- Root aliases `/health` and `/ready` are hidden from OpenAPI; versioned routes
  are documented at `/docs` and `/openapi.json`.
- `python -m app.cli check-db`: prints JSON readiness and exits non-zero when
  not ready.
- `python -m app.worker`: logs a heartbeat with DB/pgvector state every 30
  seconds. It explicitly reports that no job handlers are registered yet.

### Configuration

`Settings` (pydantic-settings) loads environment variables and `.env`:

| Variable | Default | Notes |
| --- | --- | --- |
| `APP_ENV` | `development` | One of `development`, `test`, `production`. |
| `DEBUG` | `false` | FastAPI debug flag; keep false outside local debugging. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`. |
| `DATABASE_URL` | local Compose default | `postgres://` and `postgresql://` are normalized to `postgresql+asyncpg://`; non-PostgreSQL URLs are rejected. |
| `CORS_ORIGINS` | local frontend origins | JSON array or comma-separated list. |
| `APP_NAME`, `APP_VERSION`, `API_V1_PREFIX` | app defaults | Internal metadata; usually left unchanged. |

## 6. Background Processing

The worker will claim queued jobs transactionally:

```sql
SELECT id
FROM jobs
WHERE status = 'queued' AND run_at <= now()
ORDER BY priority DESC, run_at ASC
FOR UPDATE SKIP LOCKED
LIMIT 1;
```

The job row is marked running, a lease/attempt count is recorded, and handlers
run by job type. Results or errors are stored on the job. Multiple workers can
run safely because locked rows are skipped.

Phase 1 implements only the worker's connectivity heartbeat. The `jobs` table,
handlers, retries, and leasing are Phase 2/4 work.

## 7. Source and AI Boundaries

- Source connectors are isolated modules that call public APIs with documented
  authentication, timeouts, and bounded retries. Normalized records always keep
  source identity, source URL, and `retrieved_at`.
- Heuristic enrichment (for example, inferred difficulty or technology tags) is
  stored as derived data and never overwrites raw source facts.
- AI calls go through one provider interface. Structured output is validated by
  Pydantic, cannot contain URL fields, and cites stored evidence IDs only.
- The UI turns evidence IDs into links using database records. An AI response
  alone can never create a clickable external URL.

See [ai-ml-methodology.md](ai-ml-methodology.md) and
[data-pipeline.mmd](diagrams/data-pipeline.mmd).

## 8. Phase 1 Boundaries

Implemented: repository and docs scaffolding, FastAPI app foundation, config,
logging, error envelope, request IDs, CORS, liveness/readiness, DB readiness
check, CLI, worker heartbeat skeleton, Next.js UI with live status page and
`/api/v1/*` rewrite, Compose topology, CI skeleton, and tests.

Not implemented in Phase 1: ORM tables, Alembic migrations, auth, profiles,
search, connectors, embeddings, ranking, AI providers, comparisons, roadmaps,
saved projects, or the jobs loop. These are intentionally left for later phases.
