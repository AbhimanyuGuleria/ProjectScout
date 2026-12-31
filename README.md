# ProjectScout

**Find the right academic project. Know why it fits.**

ProjectScout is an academic project discovery platform built around verifiable
source records, explainable rankings, and evidence-grounded planning. It is
designed to help students discover real projects from GitHub, arXiv, and Hugging
Face, compare options, and plan learning roadmaps without invented sources or
links.

> **Current status: Phases 1–11 complete.** ProjectScout now includes the
> full MVP end-to-end: PostgreSQL 16 + pgvector schema (30 tables), Argon2id
> auth/sessions/CSRF/rate limits, academic profiles and live taxonomy orbit,
> GitHub/arXiv/Hugging Face connectors with caching and a durable worker,
> hybrid pgvector + FTS RRF retrieval with a deterministic ten-component ranker,
> project detail & view tracking, saved projects, deterministic comparison
> matrices with an optional grounded AI provider seam (`AI_PROVIDER=disabled`
> by default), deterministic gap analysis reports, 5-phase evidence-grounded
> roadmaps, live workspace activity dashboard (`GET /api/v1/me/dashboard`),
> golden-query offline evaluation & adversarial AI tests, deployment checklists
> + `frontend/Dockerfile`, and the [portfolio case study](docs/case-study.md).
> See [docs/progress.md](docs/progress.md) for verification results (`311`
> backend + `66` frontend tests) and environment caveats (Docker runtime, live
> LLM calls, and SMTP delivery).

## What works now

- **Database schema and migrations:** SQLAlchemy 2 models for all 30 tables and
  a reversible initial Alembic revision (`0001_initial_schema`) with 35 `CHECK`
  constraints, HNSW vector index, GIN full-text index, and generated
  `search_vector`. `alembic check` confirms model/migration parity.
- **Taxonomy seed:** idempotent `python -m app.cli seed-taxonomy` populates 8
  academic branches, 34 specializations, 29 domains, 8 categories, 60 skills,
  and 53/96 branch/specialization-domain mappings while preserving IDs.
- **Authentication and sessions:** email/password registration, login, logout,
  session lookup, single-use email verification, and password reset. Passwords
  use Argon2id; opaque session/CSRF tokens are stored SHA-256-hashed; sessions
  have sliding idle (7 day) and fixed absolute (30 day) expiry; cookies are
  `HttpOnly`/`SameSite=Lax` (`Secure` by default); mutations require
  `X-CSRF-Token` plus origin checks; database-backed rate limits cover auth
  endpoints. Email verification and password reset support a local dev-log
  delivery mode (non-production only) and a server-side SMTP delivery adapter;
  live SMTP delivery is not exercised by automated tests.
- **Profiles and taxonomy APIs:** public `GET /api/v1/taxonomies` and
  `GET /api/v1/branches`; authenticated `GET/PUT /api/v1/me/profile` and
  `PUT /api/v1/me/skills`, `PUT /api/v1/me/domains` with taxonomy validation,
  branch/specialization consistency, and per-user isolation.
- **System endpoints:** `GET /health` and `GET /api/v1/health` (liveness),
  `GET /ready` and `GET /api/v1/ready` (PostgreSQL + pgvector readiness,
  returning 503 when unavailable), plus `/docs` and `/openapi.json`.
- **Source connectors (Phase 4, backend CLI/worker only):** GitHub
  repository fetch/search, arXiv ID fetch/search (version-normalized dedup
  IDs), and Hugging Face model/dataset/space fetch/search. Connectors normalize
  source records and upsert `projects`/`project_sources` preserving source URL,
  attribution, raw payload, source timestamps, and payload fetch time
  (`retrieved_at`). Payloads are cached in `connector_cache` with TTL and
  per-source fixed-window limits use `rate_limit_counters`. Outbound requests
  are HTTPS-only to allowlisted hosts with timeouts, bounded retries/backoff,
  no redirects, and response-size checks; optional server-side
  `GITHUB_TOKEN`/`HUGGINGFACE_TOKEN` are supported. Tests use committed offline
  fixtures/mocked HTTP transports; no live source API calls were made.
- **Durable jobs and worker:** `python -m app.worker` claims queued jobs with
  `FOR UPDATE SKIP LOCKED`, leases them, recovers expired leases, retries
  retryable failures with capped backoff honoring `Retry-After`, fails invalid/
  non-retryable work, and handles `github_fetch`, `github_search`,
  `arxiv_fetch`, `arxiv_search`, `huggingface_fetch`, `huggingface_search`,
  `embed_project`, `embedding_backfill`, `enrich_project`, and
  `enrichment_backfill`. `python -m app.cli enqueue` supports unique idempotency
  keys, priority, and attempt limits. The worker also logs DB/pgvector
  heartbeats while idle. Authenticated `GET /api/v1/jobs/{job_id}` polls jobs
  owned by the current user (`404` otherwise).
- **Connector and embedding CLI:** `python -m app.cli fetch ...`, `search ...`,
  `enqueue`, `enrich [--project UUID ...] [--limit N] [--force]`, and
  `embed [--project UUID ...] [--limit N] [--force]` print JSON outcomes/errors
  and return non-zero on failure. There are no HTTP endpoints or frontend
  screens for connector search/ingest yet.
- **Search, retrieval, and ranking (Phase 5):**
  `POST /api/v1/search` (authenticated, CSRF/origin-checked, per-user rate
  limited) validates a 2–300 character query, limit 1–50, and optional hard
  filters (`branch_id`, `domain_ids`, `technology_ids`, `difficulty`,
  `duration`, `hardware`, `category_id`; unknown/duplicate IDs return 422 with
  details). Retrieval fuses top pgvector cosine candidates (active embedding
  config only) with PostgreSQL FTS (`websearch_to_tsquery`/`ts_rank_cd`)
  candidates using Reciprocal Rank Fusion (`k=60` adjustable), then ranks a
  bounded pool with the ten-component weighted formula (semantic, keyword,
  branch, domain, technology, difficulty, duration, hardware, project type,
  source quality). Results include scores, per-component statuses/scores/
  weights/contributions, and deterministic template explanations — no LLM.
  Missing query embeddings degrade honestly to `mode: "keyword_only"` with
  `degraded_reason: "EMBEDDING_UNAVAILABLE"`, `embedding_model: null`, and a
  `missing_evidence` semantic component. Searches persist to `search_queries`/
  `search_results`; `GET /api/v1/search/{query_id}` replays an owner-scoped
  result (`404` for other users). Embeddings are deterministic local project
  documents stored as L2-normalized 384-dim vectors keyed by provider config;
  the default provider is local `BAAI/bge-small-en-v1.5` via optional
  `sentence-transformers` (not installed in the slim image), and the
  deterministic `hashing` provider is for offline tests/local demos only
  (rejected in production). A real CPU benchmark of `BAAI/bge-small-en-v1.5`
  against the hashing baseline is recorded in
  [docs/live-eval-report.md](docs/live-eval-report.md).
- **Project detail, saved projects, and comparisons (Phase 6):**
  `GET /api/v1/projects/{project_id}`, idempotent view tracking at
  `POST /api/v1/projects/{project_id}/views`, owner-scoped `/saved-projects`,
  and deterministic 2–4 project comparison matrices with separately labelled
  source facts, derived tags, and heuristic estimates. Optional AI comparison
  summaries use a server-side provider seam (`disabled`, `ollama`,
  `openai_compatible`, `gemini`), strict Pydantic validation, URL/link
  rejection, stored-evidence verification, bounded context/timeouts/retries,
  and rate limits; `AI_PROVIDER=disabled` returns HTTP `503 AI_DISABLED` while
  the deterministic matrix remains fully available. Live provider calls were
  not made; tests use deterministic stubs.
- **Gap analysis and roadmaps (Phase 7):** deterministic owner-scoped
  `/api/v1/analysis-reports` and `/api/v1/roadmaps` classify matched, missing,
  and uncertain requirements without assuming unlisted skills, and build
  ordered five-phase learning roadmaps with heuristic hour estimates,
  validation checkpoints, stored evidence references, and no invented course
  links. Reports and roadmaps support list, read, and delete operations.
- **Dashboard and enrichment (Phase 8):** authenticated
  `GET /api/v1/me/dashboard` returns live workspace counts plus recent searches
  and viewed projects (Activity & Planning Hub). Deterministic rule-based
  enrichment (`rule-v1`) is available through the worker and `enrich` CLI while
  keeping source facts, derived tags, heuristic estimates, and retrieval signals
  separate.
- **Next.js 16 frontend (Phases 3–8):** design system and theme, interactive
  live taxonomy orbit, real auth screens, typed same-origin API client with
  cookie/CSRF handling, workspace shell with desktop sidebar and mobile bottom
  navigation, profile overview/completeness tracking, and a three-section
  profile builder. Authenticated routes cover `/workspace` dashboard,
  `/workspace/profile`, `/workspace/search`, `/workspace/projects/[projectId]`,
  `/workspace/saved`, `/workspace/comparisons`, and `/workspace/roadmaps`, with
  honest loading/empty/error/degraded/disabled-AI states, safe stored source
  links, evidence-separated estimates, and explicit Phase 1–11 live status.
  Browser axe-core QA was run for the Phase 3 screens; later UI additions were
  verified by lint, typecheck, unit tests, and production build, not a new
  browser QA pass.
- **Evaluation and deployment assets (Phases 9–11):** offline golden-query
  evaluation fixture, adversarial prompt-injection/URL-injection tests,
  deterministic comparison/planning coverage, full regression suites,
  `frontend/Dockerfile`, Compose AI/rate-limit environment passthrough,
  production/security checklists, live local catalog benchmark report, and the
  [portfolio case study](docs/case-study.md).
- **Infrastructure:** `docker-compose.yml` with `db` (pgvector/pgvector:pg16),
  one-shot `migrate` (Alembic + taxonomy seed), `api`, and `worker`; non-root
  backend `Dockerfile`; `frontend/Dockerfile`; PostgreSQL init script; pinned
  lockfiles; GitHub Actions CI (backend checks, frontend
  lint/typecheck/tests/build, Compose config validation).
- **Tests and checks:** 243 backend unit tests, 68 PostgreSQL integration tests
  (311 total), 66 frontend Vitest unit tests across 4 files, Ruff, strict mypy
  (73 source files), frontend ESLint/TypeScript/build, and Compose config
  validation in CI.

Known boundaries: Docker Compose/images are configuration-validated but were
not run on the local development host because Docker is unavailable there; live
source API and live LLM provider smoke tests are not part of automated
verification; SMTP delivery is unit-tested with mocked transports rather than a
live mail provider; judged retrieval relevance uses a synthetic offline fixture
plus the recorded live local BGE benchmark; cross-source/fuzzy deduplication,
retention cleanup, and an in-repo browser E2E/axe suite remain future work.

## Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS 4, lucide-react, Geist, Vitest; custom accessible primitives |
| Backend | FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2 async, asyncpg, Alembic, argon2-cffi, httpx, structlog, Uvicorn; optional SentenceTransformers/torch/NumPy for local BGE embeddings |
| Database | PostgreSQL 16 + pgvector; `vector(384)` column and HNSW index active for `BAAI/bge-small-en-v1.5` embeddings; GIN `search_vector` used for FTS; `project_embeddings`, `search_queries`, `search_results`, `connector_cache`, `rate_limit_counters`, and `jobs` active |
| Worker | Same Python codebase, separate process; claims `jobs` with `FOR UPDATE SKIP LOCKED`, leases/retries, and runs registered connector and embedding job handlers |
| AI providers (optional seam) | `disabled` by default; Ollama, OpenAI-compatible, and Gemini supported server-side |
| Local tooling | Docker Compose, uv (Python 3.12), npm; optional `pgserver` local PostgreSQL fallback |
| Production direction | Vercel frontend + Docker-hosted FastAPI + managed PostgreSQL with pgvector |

## Repository layout

```text
.
├── backend/
│   ├── alembic/             Async Alembic environment + 0001_initial_schema.py
│   ├── app/                 FastAPI app, core, models, schemas, services, connectors, db seed, worker, CLI
│   ├── tests/               Unit and PostgreSQL integration tests + offline connector fixtures
│   ├── Dockerfile           Python 3.12 slim, non-root runtime, includes Alembic assets
│   ├── pyproject.toml       Dependencies, tools, optional dev/localdb extras
│   └── uv.lock              Locked backend dependencies
├── frontend/
│   ├── src/app/             App Router routes: landing, auth pages, workspace overview/profile/search, fallbacks
│   ├── src/components/      Auth forms, orbit/status, workspace shell, profile builder, search explorer/filters/result cards, UI primitives & providers
│   ├── src/lib/             Typed API client, profile/completeness logic, search helpers, validation, labels, unit tests
│   ├── next.config.ts       `/api/v1/*` rewrite using server-only BACKEND_URL
│   ├── vitest.config.mts    Vitest configuration
│   └── package-lock.json    Locked frontend dependencies
├── docs/                    Approved plan, designs, diagrams, progress
├── infra/postgres/init/     One-time PostgreSQL `vector` extension initialization
├── scripts/                 dev_bootstrap.ps1 and optional local_db.py
├── .github/workflows/ci.yml GitHub Actions CI (backend, frontend, Compose config)
├── docker-compose.yml       Local db + migrate + api + worker stack
└── .env.example             Compose environment placeholders/defaults
```

## Quick start with Docker Compose

Prerequisites: Docker Desktop (WSL2 backend preferred on Windows) and Node.js
20.9+ with npm.

```powershell
# 1. Create local Compose environment values
Copy-Item .env.example .env

# 2. Build and start PostgreSQL + pgvector, migrations/seed, API, and worker
docker compose up --build

# 3. In a second terminal, start the frontend
Set-Location frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

What the commands do:

- `Copy-Item .env.example .env` creates local-only defaults for Compose,
  including `COOKIE_SECURE=false` and `AUTH_DEV_LOG_TOKENS=true` for plain-HTTP
  localhost development.
- `docker compose up --build` builds the backend image and starts `db`,
  `migrate`, `api`, and `worker`. `db` enables `vector` on first initialization
  of its volume; the one-shot `migrate` service waits for a healthy database,
  runs `alembic upgrade head && python -m app.cli seed-taxonomy`, and exits;
  `api` and `worker` start only after `migrate` succeeds.
- `npm ci` installs the exact frontend dependencies from `package-lock.json`.
- `npm run dev` serves Next.js at `http://localhost:3000` and forwards
  `/api/v1/*` to `BACKEND_URL` (default `http://localhost:8000`).

Open `http://localhost:3000` for the ProjectScout app (landing page, auth,
workspace, profile builder, and `/workspace/search`) and
`http://localhost:8000/docs` for interactive API documentation. Useful checks:

```powershell
curl.exe http://localhost:8000/api/v1/health
curl.exe http://localhost:8000/api/v1/ready
curl.exe http://localhost:3000/api/v1/ready   # through the Next.js proxy
curl.exe http://localhost:8000/api/v1/taxonomies
docker compose logs migrate                   # migration + seed summary
docker compose logs -f api                    # auth.dev_token_issued logs in local dev
docker compose logs -f worker                 # worker lifecycle + DB/pgvector heartbeat
```

Optional live connector and embedding CLI checks (connector commands require
outbound network access and an allowed database; tests never call live sources):

```powershell
# Run from backend/ with DATABASE_URL set
Set-Location backend
.\.venv\Scripts\python.exe -m app.cli fetch github huggingface transformers
.\.venv\Scripts\python.exe -m app.cli search arxiv "retrieval augmented generation" --limit 5
.\.venv\Scripts\python.exe -m app.cli enqueue github_fetch --payload '{"owner":"huggingface","repo":"transformers"}'
.\.venv\Scripts\python.exe -m app.worker
# Deterministic rule-based enrichment (JSON summary).
.\.venv\Scripts\python.exe -m app.cli enrich --limit 100
# Backfill embeddings (JSON summary). With the slim image/default provider this
# fails honestly with EMBEDDING_UNAVAILABLE; set EMBEDDING_PROVIDER=hashing for
# deterministic local demos or install the optional sentence-transformers runtime.
.\.venv\Scripts\python.exe -m app.cli embed --limit 100
```

ML runtime note: `sentence-transformers`, `torch`, and `numpy` are optional and
not installed by the slim Compose image or default `uv sync`. In that state
`POST /api/v1/search` works honestly in keyword-only mode
(`degraded_reason: "EMBEDDING_UNAVAILABLE"`) and embedding jobs fail with stable
`EMBEDDING_*` codes. For local offline semantic-vector testing set
`EMBEDDING_PROVIDER=hashing` (never allowed in production); for real BGE
embeddings install the ML runtime, allow the model download, and run
`python -m app.cli embed` or enqueue `embedding_backfill`. The local backend venv
has this runtime and a real CPU benchmark is recorded in
[docs/live-eval-report.md](docs/live-eval-report.md). See
[docs/deployment.md](docs/deployment.md) and [docs/progress.md](docs/progress.md).

Local auth notes:

- `AUTH_DEV_LOG_TOKENS=true` logs raw email-verification and password-reset
  tokens as structured `auth.dev_token_issued` events in the API logs. This
  flag is refused when `APP_ENV=production`; configure the server-side SMTP
  delivery adapter (`EMAIL_PROVIDER=smtp` and SMTP settings) for real email
  delivery.
- Browser auth requests must send an allowed `Origin` (the local frontend
  origins are configured in Compose), and authenticated mutations must send
  `X-CSRF-Token` matching the `projectscout_csrf` cookie. See
  [docs/api.md](docs/api.md) for request/response examples and
  [docs/security.md](docs/security.md) for cookie/CSRF details.
- To reset local database data (destructive): `docker compose down -v`. The next
  `docker compose up --build` recreates the volume, extension, schema, and seed
  data. To re-run migrations/seed only: `docker compose run --rm migrate`.

You can also copy env files and install locked dependencies with:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev_bootstrap.ps1
```

> **Verification note:** The development host used for this work did not have
> Docker installed, so Compose was YAML/semantics-reviewed and **not executed**
> there. Migrations, seeding, auth, connectors, jobs/worker, enrichment,
> embedding backfill, search, Phase 6–8 APIs, CLI, the frontend, and readiness
> were verified against a real local PostgreSQL 16 + pgvector instance.
> Connector behavior was verified only against committed fixtures/mocked HTTP
> transports, not live source APIs. The local backend venv now has the optional
> `sentence-transformers`/`torch` runtime and a real CPU benchmark of
> `BAAI/bge-small-en-v1.5` is recorded in
> [docs/live-eval-report.md](docs/live-eval-report.md); automated tests still use
> deterministic hashing and stub providers, and the missing-runtime degradation
> path is explicitly simulated. AI grounding/validation tests use deterministic
> stubs, not live Ollama/OpenAI/Gemini calls, and SMTP delivery is tested with
> mocked transports. Run Compose on a Docker-capable host (or let CI validate
> its config) before relying on it. Details:
> [docs/progress.md](docs/progress.md).

## Quick start without Docker (optional fallback)

For machines without Docker, the backend has a `localdb` extra that runs
PostgreSQL 16 + pgvector through `pgserver`. This is for local development only.
It requires Python 3.12 (`pgserver` does not publish a Windows wheel for 3.13)
and `uv` (`python -m pip install --user "uv==0.14.0"` if `python -m uv` is not
available yet).

```powershell
# Terminal 1: create Python 3.12 venv, install deps, and start local PostgreSQL
python -m uv python install 3.12
Set-Location backend
python -m uv sync --extra dev --extra localdb
.\.venv\Scripts\python.exe ..\scripts\local_db.py --data-dir ..\.local\pgdata
```

Copy the printed `DATABASE_URL=...` value, then in a second terminal:

```powershell
Set-Location backend
$env:DATABASE_URL = "postgresql+asyncpg://postgres:@127.0.0.1:<port>/postgres"

# Apply schema migrations and seed canonical taxonomy
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.cli seed-taxonomy

# Confirm connectivity/pgvector, then start the API
.\.venv\Scripts\python.exe -m app.cli check-db
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Optional in another terminal with the same DATABASE_URL:
# .\.venv\Scripts\python.exe -m app.worker
# .\.venv\Scripts\python.exe -m app.cli enqueue github_fetch --payload '{"owner":"huggingface","repo":"transformers"}'
# Optional Phase 5 offline embedding demo (local only):
# $env:EMBEDDING_PROVIDER = "hashing"
# .\.venv\Scripts\python.exe -m app.cli embed --limit 100
```

For plain-HTTP local auth flows outside Docker, also set
`$env:COOKIE_SECURE="false"` and `$env:AUTH_DEV_LOG_TOKENS="true"` in that
terminal (or keep a local `backend/.env` copied from `backend/.env.example`).
In a third terminal start the frontend:

```powershell
Set-Location frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

`local_db.py` creates the `vector` extension, stops PostgreSQL cleanly on
Ctrl+C, and preserves data in the chosen directory. If you already have an
older `backend/.env`, add `COOKIE_SECURE=false` and `AUTH_DEV_LOG_TOKENS=true`
for local HTTP use, and merge the Phase 4–6 connector/worker, SMTP,
embedding/retrieval/ranking, rate-limit, and AI provider settings from
`backend/.env.example` if you plan to run CLI/worker jobs, use search, or
configure email/AI behavior. See [docs/deployment.md](docs/deployment.md) for
details.

## Development checks

Run backend commands from `backend/` after
`python -m uv sync --extra dev` (add `--extra localdb` for the fallback above).
On macOS/Linux use `.venv/bin/...` instead of `.venv\Scripts\...`.

| Command | What it verifies |
| --- | --- |
| `.\.venv\Scripts\ruff.exe check .` | Lint, import order, bugbears, async/pyupgrade rules. |
| `.\.venv\Scripts\ruff.exe format --check .` | Formatting matches project style. |
| `.\.venv\Scripts\mypy.exe app` | Strict static typing of the backend app. |
| `.\.venv\Scripts\pytest.exe tests/unit -q` | Config, middleware, errors, health, security helpers, schemas, dependencies, token/SMTP delivery, seed data, connector HTTP/parser, cache-key/worker-helper, embedding provider/document composition, RRF/ranking math/explanation, enrichment, comparisons/AI validation, planning, evaluation, and search schema tests; no database or network needed (243 tests). |
| `$env:TEST_DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\pytest.exe tests/integration -q` | Migration round-trip/parity, constraints, FTS/vector queries, auth/session/verification/reset, CSRF/origin, rate limits, profiles, taxonomy/seed, connector cache/provenance/dedup/rates, jobs/worker, CLI, enrichment/embedding backfill, hybrid search, Phase 6 project/saved/comparison/AI-summary flows, Phase 7 reports/roadmaps, and Phase 8 dashboard/job ownership (68 tests; 311 total with unit). |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\alembic.exe upgrade head` | Applies the schema migration. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\alembic.exe check` | Fails if ORM metadata and migrated schema differ. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\alembic.exe downgrade base` | Reverses the schema migration (then re-run `upgrade head`). |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli check-db` | CLI readiness JSON; exit code 0 only when database and pgvector are ready. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli seed-taxonomy` | Idempotent canonical taxonomy seed; prints JSON counts. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli fetch github owner repo` | Fetch/normalize/upsert one source record (also `arxiv IDs...`, `huggingface model\|dataset\|space repo_id`) and print JSON outcome. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli search arxiv "query" --limit 5` | Search a source, normalize/upsert results, and print JSON outcome (also `github`, `huggingface [--resource ...]`). |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli enqueue github_fetch --payload '{"owner":"...","repo":"..."}'` | Enqueue a durable job with optional `--idempotency-key`, `--priority`, `--max-attempts`; prints JSON. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli embed --limit 100` | Backfill embeddings for stored projects (optional `--project UUID ...`, `--limit N`, `--force`); prints a JSON summary and fails honestly with `EMBEDDING_UNAVAILABLE` if the configured runtime is missing. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli enrich --limit 100` | Run deterministic rule-based enrichment/tagging for stored projects (optional `--project UUID ...`, `--limit N`, `--force`); prints a JSON summary. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.worker` | Worker claims/retries jobs, runs connector, enrichment, and embedding handlers, and logs DB/pgvector heartbeats (Ctrl+C to stop). |

Integration tests require a dedicated migrated database (CI uses
`projectscout` on `pgvector/pgvector:pg16`); they clear dynamic tables between
tests and create/drop temporary databases to test migration round-trips.

Run frontend commands from `frontend/`:

| Command | What it verifies |
| --- | --- |
| `npm run lint` | ESLint with Next.js Core Web Vitals and TypeScript rules. |
| `npm run typecheck` | Generates Next.js route types (`next typegen`) and runs strict `tsc --noEmit`. |
| `npm run test` | Vitest unit tests (66 tests across 4 files) for the API client, validation, profile draft/completeness logic, labels, and search helpers/filter formatting/link safety; no backend needed. |
| `npm run build` | Production Next.js build, including compiled rewrites. |
| `npm run start` | Serve the production build (run `npm run build` first). |

Run the PowerShell bootstrap check from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev_bootstrap.ps1 -SkipBackend -SkipFrontend
```

This validates env-file creation without reinstalling dependencies. Omit the
switches to install locked backend/frontend dependencies.

`BACKEND_URL` is compiled into Next.js rewrites at build time: set it in
`frontend/.env.local` (or the Vercel environment) before `npm run build`, and
rebuild after changing it.

## Implemented API

| Method | Path | Result |
| --- | --- | --- |
| `GET` | `/api/v1/health` (alias `/health`) | `200` with `status`, `service`, `version`, `environment`. |
| `GET` | `/api/v1/ready` (alias `/ready`) | `200` when PostgreSQL and the `vector` extension are ready; otherwise `503` with `status: "not_ready"`, check states, and `detail` (`database_unavailable` or `pgvector_missing`). |
| `POST` | `/api/v1/auth/register` | `202` generic message; creates an account when the email is available. Anti-enumeration and rate limited. |
| `POST` | `/api/v1/auth/login` | `200` user + session metadata and sets `projectscout_session` (`HttpOnly`) and `projectscout_csrf` cookies. |
| `POST` | `/api/v1/auth/logout` | `204`; requires session + CSRF header, revokes the session, clears cookies. |
| `GET` | `/api/v1/auth/session` | `200` current user/session metadata; `401` when unauthenticated/expired/revoked. |
| `POST` | `/api/v1/auth/verify-email` | `200` `{"status": "verified", "verified_at": ...}`; `400 INVALID_TOKEN` for unusable tokens. |
| `POST` | `/api/v1/auth/password-reset/request` | `202` generic message; rotates/creates a reset token through the delivery adapter. |
| `POST` | `/api/v1/auth/password-reset/confirm` | `200` `{"status": "password_reset"}`; revokes all sessions; `400 INVALID_TOKEN` for unusable tokens. |
| `GET` | `/api/v1/taxonomies` | Seeded branches (with specializations/domains), domains, categories, skills, and constraint options. |
| `GET` | `/api/v1/branches` | Ordered branch list with specializations and domains. |
| `GET` | `/api/v1/me/profile` | Authenticated overview `{profile, skills, domains}`. |
| `PUT` | `/api/v1/me/profile` | Partial profile upsert; branch/specialization consistency validation. |
| `PUT` | `/api/v1/me/skills` | Replaces skill selections (up to 50) with proficiency. |
| `PUT` | `/api/v1/me/domains` | Replaces domain interests (up to 30). |
| `POST` | `/api/v1/search` | Authenticated + CSRF/origin + per-user rate limit. Validates trimmed query (2–300 chars), limit (1–50, default 10), and optional hard filters; runs hybrid RRF retrieval + deterministic ranking; persists and returns ranked results with score contributions, explanations, retrieval mode/degraded reason, and project details. |
| `GET` | `/api/v1/search/{query_id}` | Authenticated owner-scoped replay of a persisted search; `404 NOT_FOUND` for unknown queries or queries owned by another user. |
| `GET` | `/api/v1/projects/{project_id}` | Full project detail with separated source facts, derived tags, heuristic estimates, saved/view state, and evidence IDs. |
| `POST` | `/api/v1/projects/{project_id}/views` | Record a project view for the authenticated user (rate limited, CSRF/origin protected). |
| `GET/POST` | `/api/v1/saved-projects` | List or save projects for the current user; `DELETE /api/v1/saved-projects/{project_id}` removes one. |
| `GET/POST` | `/api/v1/comparisons` | List or create owner-scoped deterministic comparisons for 2–4 unique projects; `GET/DELETE /api/v1/comparisons/{comparison_id}` read/delete one. |
| `POST` | `/api/v1/comparisons/{comparison_id}/summary` | Request optional grounded AI summary; returns `503 AI_DISABLED` when disabled while deterministic matrix stays available. |
| `GET/POST` | `/api/v1/analysis-reports` | List or generate deterministic gap/fit analysis reports; `GET/DELETE /api/v1/analysis-reports/{report_id}` read/delete own reports. |
| `GET/POST` | `/api/v1/roadmaps` | List or generate deterministic evidence-grounded learning roadmaps; `GET/DELETE /api/v1/roadmaps/{roadmap_id}` read/delete own roadmaps. |
| `GET` | `/api/v1/me/dashboard` | Authenticated workspace counts and recent searches/project views. |
| `GET` | `/api/v1/jobs/{job_id}` | Authenticated owner-scoped background job status/result metadata; `404` for jobs not owned by the caller. |
| `GET` | `/docs`, `/openapi.json` | Interactive docs and versioned OpenAPI schema (root aliases hidden). |

Errors use `{"error": {"code", "message", "request_id", "details"?}}`, include
`X-Request-ID`, and rate-limit responses add `Retry-After`. Auth mutations
require an allowed `Origin`; authenticated mutations (including `POST /search`)
require `X-CSRF-Token`. Full contracts are in [docs/api.md](docs/api.md).

## Configuration

| File | Purpose |
| --- | --- |
| [`.env.example`](.env.example) | Compose defaults: PostgreSQL credentials/database/ports, API port, local auth flags `COOKIE_SECURE=false`, `AUTH_DEV_LOG_TOKENS=true`, optional SMTP placeholders (`EMAIL_PROVIDER=noop`), empty optional `GITHUB_TOKEN`/`HUGGINGFACE_TOKEN` placeholders, Phase 5 embedding/retrieval/ranking overrides, and Phase 6 rate-limit/AI provider settings (`AI_PROVIDER=disabled` by default, blank hosted keys). Copy to `.env`. Local development only. |
| [`backend/.env.example`](backend/.env.example) | `APP_ENV`, `DEBUG`, `LOG_LEVEL`, `DATABASE_URL`, `CORS_ORIGINS`, session/token TTLs, `COOKIE_SECURE`, `AUTH_DEV_LOG_TOKENS`, `TRUSTED_PROXY_HOPS`, auth rate limits, SMTP delivery settings, optional source tokens, connector cache/HTTP/source rate-limit settings, worker settings, Phase 5 `EMBEDDING_*`/`SEARCH_*`/`RANKING_*` settings, and Phase 6 view/comparison/summary rate limits plus AI provider/timeout/retry/context settings. |
| [`frontend/.env.example`](frontend/.env.example) | Server-only `BACKEND_URL`. Never prefix with `NEXT_PUBLIC_`. |

`.env` and `.env.local` files are gitignored. Do not commit real credentials or
API keys; `.env.example` files contain only placeholders and local defaults.
Production configuration refuses `AUTH_DEV_LOG_TOKENS=true`,
`COOKIE_SECURE=false`, and `EMBEDDING_PROVIDER=hashing`; optional source tokens
and hosted AI API keys stay server-side only.

## Documentation

- [Phase 0 plan](docs/phase-0-plan.md) — approved scope, architecture summary,
  roadmap, risks, and approval record.
- [Architecture](docs/architecture.md) — system boundaries, request lifecycle,
  runtime topology, backend modules, configuration, worker processing, and
  implemented Phase 1–11 surfaces/boundaries.
- [Database design](docs/database.md) — implemented 30-table schema, enums,
  constraints, indexes, seed data, provenance, Phase 4/5 data-usage notes, and
  the single `0001_initial_schema` migration reused by later phases.
- [API design](docs/api.md) — implemented system/auth/taxonomy/profile/search,
  project/saved/comparison/summary, analysis-report, roadmap, dashboard, and job
  contracts plus connector/enrichment/embedding CLI/worker surfaces.
- [AI/ML methodology](docs/ai-ml-methodology.md) — local embedding, hybrid RRF
  retrieval, ten-component ranking, heuristic enrichment, AI provider seam,
  structured output validation, and grounded comparison/planning workflows.
- [Evaluation](docs/evaluation.md) — test layers and coverage through Phase 9,
  connector fixture/worker coverage, embedding/retrieval/ranking contracts,
  golden-query fixture, AI grounding/prompt-injection tests, and live local
  benchmark notes.
- [Security](docs/security.md) — implemented foundation/auth/session/CSRF/rate
  limit/frontend controls, connector/worker, search/embedding, Phase 6–8
  authorization, AI grounding/URL rejection, deployment hardening notes, and
  known boundaries.
- [Deployment](docs/deployment.md) — local Compose (with `migrate` service),
  Docker-less fallback, full environment variables, connector/worker,
  enrichment/embedding/search, AI provider, and production direction.
- [Progress](docs/progress.md) — all 11 phases checklist, verification evidence,
  environment limitations, and remaining operational boundaries. Earlier
  records: [phase-5-progress.md](docs/phase-5-progress.md),
  [phase-4-progress.md](docs/phase-4-progress.md),
  [phase-3-progress.md](docs/phase-3-progress.md),
  [phase-2-progress.md](docs/phase-2-progress.md), and
  [phase-1-progress.md](docs/phase-1-progress.md).
- Mermaid sources: [`docs/diagrams/`](docs/diagrams/).

## Roadmap

All **11 roadmap phases** are implemented and verified locally (with the
Docker runtime, live-source, live-LLM, and SMTP delivery caveats documented in
[docs/progress.md](docs/progress.md)). Read the engineering summary in
[docs/case-study.md](docs/case-study.md), the live local catalog benchmark in
[docs/live-eval-report.md](docs/live-eval-report.md), and the original approved
baseline in [docs/phase-0-plan.md](docs/phase-0-plan.md).

## Product rules

- Never invent repositories, papers, datasets, or URLs. Source attribution and
  `retrieved_at` are always preserved.
- Keep source facts, heuristic estimates, and AI-generated content separate.
- Ranking scores and explanations are deterministic; AI is optional and must
  cite stored evidence IDs without URL fields.
- No nonfunctional buttons, fake results, or unlabeled mock data.
- No secrets in the frontend or git.
