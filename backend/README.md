# ProjectScout Backend

FastAPI service for ProjectScout. Phase 1 provides the application foundation;
Phase 2 adds the database schema/migrations, taxonomy seed, cookie auth,
profiles, and rate limits; Phase 4 adds GitHub, arXiv, and Hugging Face source
connectors, PostgreSQL payload caching, per-source rate limits,
provenance-preserving ingestion, connector job handlers, and the worker loop;
Phase 5 adds local embeddings (default `BAAI/bge-small-en-v1.5` via optional
SentenceTransformers, plus a deterministic offline `hashing` provider), hybrid
pgvector + PostgreSQL full-text RRF retrieval, the deterministic ten-component
weighted ranker, the authenticated search API, embedding CLI/worker jobs, and
templated explanations.

## Implemented surface

- `GET /health`, `GET /api/v1/health` — liveness
- `GET /ready`, `GET /api/v1/ready` — PostgreSQL + pgvector readiness
- `GET /api/v1/taxonomies`, `GET /api/v1/branches` — seeded canonical taxonomy
- `POST /api/v1/auth/register`, `login`, `logout`, `verify-email`,
  `password-reset/request`, `password-reset/confirm` — auth/session flows
- `GET /api/v1/auth/session` — current session/user
- `GET/PUT /api/v1/me/profile`, `PUT /api/v1/me/skills`,
  `PUT /api/v1/me/domains` — authenticated student profile
- `POST /api/v1/search` — authenticated, CSRF/origin-checked, per-user
  rate-limited hybrid search with optional hard filters, local embeddings,
  RRF retrieval, deterministic ten-component ranking, score contributions,
  template explanations, persistence, and honest keyword-only degradation when
  query embeddings are unavailable
- `GET /api/v1/search/{query_id}` — authenticated owner-scoped search replay
  (`404` for unknown/other users)
- `/docs`, `/openapi.json` — OpenAPI documentation
- `python -m app.cli check-db` — database/pgvector connectivity check
- `python -m app.cli seed-taxonomy` — idempotent canonical taxonomy seed
- `python -m app.cli fetch github OWNER REPO`, `fetch arxiv ID...`,
  `fetch huggingface {model,dataset,space} REPO_ID` — fetch/normalize/upsert a
  source record (JSON output; offline-tested, live network optional)
- `python -m app.cli search github|arxiv|huggingface QUERY [--limit N]` —
  search/normalize/upsert source results (Hugging Face also accepts
  `--resource`)
- `python -m app.cli enqueue JOB_TYPE [--payload JSON] [--idempotency-key KEY]
  [--priority N] [--max-attempts N]` — enqueue a durable worker job
- `python -m app.cli embed [--project UUID ...] [--limit N] [--force]` —
  backfill deterministic project documents into local embeddings keyed by the
  active provider config; prints a JSON summary and exits non-zero on failure
- `python -m app.worker` — claim/lease/retry durable jobs (`FOR UPDATE SKIP
  LOCKED`), run connector + embedding handlers (`embed_project`,
  `embedding_backfill`), log DB/pgvector heartbeats while idle

Connector, embedding, retrieval, ranking, and worker details, job payloads,
cache/key rules, and limitations are documented in
[docs/architecture.md](../docs/architecture.md),
[docs/database.md](../docs/database.md), [docs/api.md](../docs/api.md), and
[docs/ai-ml-methodology.md](../docs/ai-ml-methodology.md). No public HTTP/UI
connector endpoints or project catalog pages exist yet; Phase 5 adds the
search API and `/workspace/search` frontend route.

Phase 5 runtime note: `sentence-transformers`, `torch`, and `numpy` are
optional, lazily imported, and not installed by the slim backend image or the
default `uv sync`. Without them, query embedding fails honestly and search
degrades to `mode: "keyword_only"` with `degraded_reason:
"EMBEDDING_UNAVAILABLE"`, while embedding jobs fail with stable `EMBEDDING_*`
codes. Set `EMBEDDING_PROVIDER=hashing` for deterministic offline/local
embedding tests and demos (refused when `APP_ENV=production`), or install the
optional ML runtime for real `BAAI/bge-small-en-v1.5` inference.

Auth details: Argon2id passwords, SHA-256-hashed opaque session/verification/
reset tokens, sliding idle + fixed absolute sessions, `HttpOnly` session cookie
and JS-readable CSRF cookie (`X-CSRF-Token` required on authenticated
mutations), origin checks, and PostgreSQL-backed auth rate limits. No email
provider is wired yet: `AUTH_DEV_LOG_TOKENS=true` (local development only;
refused when `APP_ENV=production`) logs verification/reset tokens, while the
default adapter discards them. Production requires `COOKIE_SECURE=true`.

## Database setup

Run from `backend/` with `DATABASE_URL` pointing at a PostgreSQL 16 database
where the `vector` extension exists:

```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.cli seed-taxonomy
.\.venv\Scripts\alembic.exe check
```

`alembic upgrade head` applies revision `0001_initial_schema` (30 tables);
`alembic downgrade base` reverses it. In Docker Compose the one-shot `migrate`
service runs the migration and seed automatically before `api` and `worker`
start.

## Checks

```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\python.exe -m pytest tests\unit -q
$env:TEST_DATABASE_URL = "postgresql+asyncpg://..."
.\.venv\Scripts\python.exe -m pytest tests\integration -q
```

Tests are deterministic and offline: connector HTTP calls use committed
fixtures under `tests/fixtures/connectors/` with `httpx.MockTransport`
(no live GitHub/arXiv/Hugging Face requests), and Phase 5 embedding/search
integration tests use the deterministic `hashing` provider with no live model
downloads. Current suite: 219 unit tests + 62 PostgreSQL integration tests
(281 total; integration needs `TEST_DATABASE_URL` pointing at PostgreSQL 16 +
pgvector). Copy `backend/.env.example` to `backend/.env` for local
connector/worker and embedding/retrieval/ranking settings; source tokens are
optional server-side values and must never be committed.

See the repository root `README.md` for setup commands,
[docs/api.md](../docs/api.md) for contracts, and
[docs/progress.md](../docs/progress.md) for Phase 5 verification results and
environment limitations (including the unverified real-BGE runtime and Docker
Compose).
