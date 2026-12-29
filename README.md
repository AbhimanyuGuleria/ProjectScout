# ProjectScout

**Find the right academic project. Know why it fits.**

ProjectScout is an academic project discovery platform built around verifiable
source records, explainable rankings, and evidence-grounded planning. It is
designed to help students discover real projects from GitHub, arXiv, and Hugging
Face, compare options, and plan learning roadmaps without invented sources or
links.

> **Current status: Phase 3 — Frontend foundation complete.** The Next.js 16
> app now includes the “deep-space observatory” design system, a live taxonomy
> orbit and system-status landing page, real account flows (register, login,
> logout, email verification, password reset), the authenticated workspace
> shell, and an independently savable academic profile builder backed by the
> Phase 2 API. Backend foundations from Phases 1–2 are unchanged. Source
> connectors, project catalog, search, ranking, and AI features are **not**
> implemented yet. See [docs/progress.md](docs/progress.md) for verification
> results and environment limitations.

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
  endpoints.
- **Profiles and taxonomy APIs:** public `GET /api/v1/taxonomies` and
  `GET /api/v1/branches`; authenticated `GET/PUT /api/v1/me/profile` and
  `PUT /api/v1/me/skills`, `PUT /api/v1/me/domains` with taxonomy validation,
  branch/specialization consistency, and per-user isolation.
- **System endpoints:** `GET /health` and `GET /api/v1/health` (liveness),
  `GET /ready` and `GET /api/v1/ready` (PostgreSQL + pgvector readiness,
  returning 503 when unavailable), plus `/docs` and `/openapi.json`.
- **Worker skeleton:** `python -m app.worker` verifies database connectivity on
  a heartbeat. The `jobs` table exists; the job-claiming loop and handlers are
  not implemented yet.
- **Next.js 16 frontend (Phase 3):** design system and theme, interactive live
  taxonomy orbit, real auth screens (login, register, forgot/reset password,
  verify email), typed same-origin API client with cookie/CSRF handling,
  workspace shell with desktop sidebar and mobile bottom navigation, profile
  overview with completeness tracking, and a three-section profile builder
  (academic basics/goals, skills, interest domains) with independent saves,
  validation, dirty tracking, and honest loading/empty/error/404 states. QA
  passed in desktop and mobile Chrome with zero axe-core violations.
- **Infrastructure:** `docker-compose.yml` with `db` (pgvector/pgvector:pg16),
  one-shot `migrate` (Alembic + taxonomy seed), `api`, and `worker`; non-root
  backend `Dockerfile`; PostgreSQL init script; pinned lockfiles; GitHub
  Actions CI (backend checks, frontend lint/typecheck/tests/build, Compose
  config validation).
- **Tests and checks:** 64 backend unit tests, 38 PostgreSQL integration tests,
  50 frontend Vitest unit tests, Ruff, strict mypy, frontend
  ESLint/TypeScript/build, and Compose config validation in CI.

Not yet available: email delivery, source connectors, project catalog, verified
sources UI, embeddings, hybrid search, ranking, saved projects, comparisons, AI
providers, gap analysis, roadmaps, and the background job loop. These are later
phases and appear in the UI only as labelled, non-interactive roadmap items.

## Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS 4, lucide-react, Geist, Vitest; custom accessible primitives |
| Backend | FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2 async, asyncpg, Alembic, argon2-cffi, structlog, Uvicorn |
| Database | PostgreSQL 16 + pgvector; `vector(384)` column and HNSW index ready for `BAAI/bge-small-en-v1.5` |
| Worker | Same Python codebase, separate process; `jobs` table with `FOR UPDATE SKIP LOCKED` claiming designed for later phases |
| AI providers (planned) | Ollama by default, OpenAI-compatible, Gemini, disabled/503 state |
| Local tooling | Docker Compose, uv (Python 3.12), npm; optional `pgserver` local PostgreSQL fallback |
| Production direction | Vercel frontend + Docker-hosted FastAPI + managed PostgreSQL with pgvector |

## Repository layout

```text
.
├── backend/
│   ├── alembic/             Async Alembic environment + 0001_initial_schema.py
│   ├── app/                 FastAPI app, core, models, schemas, services, db seed, worker, CLI
│   ├── tests/               Unit and PostgreSQL integration tests
│   ├── Dockerfile           Python 3.12 slim, non-root runtime, includes Alembic assets
│   ├── pyproject.toml       Dependencies, tools, optional dev/localdb extras
│   └── uv.lock              Locked backend dependencies
├── frontend/
│   ├── src/app/             App Router routes: landing, auth pages, workspace, profile, fallbacks
│   ├── src/components/      Auth forms, orbit/status, workspace shell & profile builder, UI primitives & providers
│   ├── src/lib/             Typed API client, profile/completeness logic, validation, labels, unit tests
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
workspace, and profile builder) and `http://localhost:8000/docs` for interactive
API documentation. Useful checks:

```powershell
curl.exe http://localhost:8000/api/v1/health
curl.exe http://localhost:8000/api/v1/ready
curl.exe http://localhost:3000/api/v1/ready   # through the Next.js proxy
curl.exe http://localhost:8000/api/v1/taxonomies
docker compose logs migrate                   # migration + seed summary
docker compose logs -f api                    # auth.dev_token_issued logs in local dev
docker compose logs -f worker                 # heartbeat only; no job handlers yet
```

Local auth notes:

- `AUTH_DEV_LOG_TOKENS=true` logs raw email-verification and password-reset
  tokens as structured `auth.dev_token_issued` events in the API logs; no email
  provider exists yet. This flag is refused when `APP_ENV=production`.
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

> **Verification note:** The machine used to implement Phases 1–3 did not have
> Docker installed, so Compose was YAML/semantics-reviewed and
> **not executed** there. Migrations, seeding, auth, the frontend, and readiness
> were verified against a real local PostgreSQL 16 + pgvector instance via the
> optional `pgserver` fallback below. Run Compose on a Docker-capable host (or
> let CI validate its config) before relying on it. Details:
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
Ctrl+C, and preserves data in the chosen directory. If you already have a
Phase 1 `backend/.env`, add `COOKIE_SECURE=false` and
`AUTH_DEV_LOG_TOKENS=true` for local HTTP use. See
[docs/deployment.md](docs/deployment.md) for details.

## Development checks

Run backend commands from `backend/` after
`python -m uv sync --extra dev` (add `--extra localdb` for the fallback above).
On macOS/Linux use `.venv/bin/...` instead of `.venv\Scripts\...`.

| Command | What it verifies |
| --- | --- |
| `.\.venv\Scripts\ruff.exe check .` | Lint, import order, bugbears, async/pyupgrade rules. |
| `.\.venv\Scripts\ruff.exe format --check .` | Formatting matches project style. |
| `.\.venv\Scripts\mypy.exe app` | Strict static typing of the backend app. |
| `.\.venv\Scripts\pytest.exe tests/unit -q` | Config, middleware, errors, health, security helpers, schemas, dependencies, token delivery, and seed-data unit tests; no database needed (64 tests). |
| `$env:TEST_DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\pytest.exe tests/integration -q` | Migration round-trip/parity, constraints, FTS/vector queries, auth/session/verification/reset, CSRF/origin, rate limits, profiles, taxonomy/seed, CLI (38 tests). |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\alembic.exe upgrade head` | Applies the schema migration. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\alembic.exe check` | Fails if ORM metadata and migrated schema differ. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\alembic.exe downgrade base` | Reverses the schema migration (then re-run `upgrade head`). |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli check-db` | CLI readiness JSON; exit code 0 only when database and pgvector are ready. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli seed-taxonomy` | Idempotent canonical taxonomy seed; prints JSON counts. |
| `.\.venv\Scripts\python.exe -m app.worker` | Worker starts and logs heartbeat with DB/pgvector state (Ctrl+C to stop). |

Integration tests require a dedicated migrated database (CI uses
`projectscout` on `pgvector/pgvector:pg16`); they clear dynamic tables between
tests and create/drop temporary databases to test migration round-trips.

Run frontend commands from `frontend/`:

| Command | What it verifies |
| --- | --- |
| `npm run lint` | ESLint with Next.js Core Web Vitals and TypeScript rules. |
| `npm run typecheck` | Generates Next.js route types (`next typegen`) and runs strict `tsc --noEmit`. |
| `npm run test` | Vitest unit tests (50 tests) for the API client, validation, and profile draft/completeness logic; no backend needed. |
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
| `GET` | `/docs`, `/openapi.json` | Interactive docs and versioned OpenAPI schema (root aliases hidden). |

Errors use `{"error": {"code", "message", "request_id", "details"?}}`, include
`X-Request-ID`, and rate-limit responses add `Retry-After`. Auth mutations
require an allowed `Origin`; authenticated mutations require `X-CSRF-Token`.
Full contracts and planned routes are in [docs/api.md](docs/api.md).

## Configuration

| File | Purpose |
| --- | --- |
| [`.env.example`](.env.example) | Compose defaults: PostgreSQL credentials/database/ports, API port, and local auth flags `COOKIE_SECURE=false`, `AUTH_DEV_LOG_TOKENS=true`. Copy to `.env`. Local development only. |
| [`backend/.env.example`](backend/.env.example) | `APP_ENV`, `DEBUG`, `LOG_LEVEL`, `DATABASE_URL`, `CORS_ORIGINS`, session/token TTLs, `COOKIE_SECURE`, `AUTH_DEV_LOG_TOKENS`, `TRUSTED_PROXY_HOPS`, and rate-limit settings. |
| [`frontend/.env.example`](frontend/.env.example) | Server-only `BACKEND_URL`. Never prefix with `NEXT_PUBLIC_`. |

`.env` and `.env.local` files are gitignored. Do not commit real credentials or
API keys; later phases add only placeholder entries to example files. Production
configuration refuses `AUTH_DEV_LOG_TOKENS=true` and `COOKIE_SECURE=false`.

## Documentation

- [Phase 0 plan](docs/phase-0-plan.md) — approved scope, architecture summary,
  roadmap, risks, and approval record.
- [Architecture](docs/architecture.md) — system boundaries, request lifecycle,
  runtime topology, backend modules, configuration, and Phase 2/3 boundaries.
- [Database design](docs/database.md) — implemented 30-table schema, enums,
  constraints, indexes, seed data, provenance, and lifecycle notes.
- [API design](docs/api.md) — implemented system/auth/taxonomy/profile
  contracts, frontend integration, and planned later-phase routes.
- [AI/ML methodology](docs/ai-ml-methodology.md) — embeddings, hybrid RRF
  retrieval, ranking weights, enrichment, AI provider interface, and grounding.
- [Evaluation](docs/evaluation.md) — test layers through Phase 3, retrieval and
  ranking metrics, AI grounding and prompt-injection evaluation.
- [Security](docs/security.md) — implemented foundation/auth/session/CSRF/rate
  limit/frontend controls, limitations, and planned API/connector/AI safeguards.
- [Deployment](docs/deployment.md) — local Compose (with `migrate` service),
  Docker-less fallback, environment variables, and production direction.
- [Progress](docs/progress.md) — Phase 3 checklist, verification evidence,
  environment limitations, and next gate. Earlier records:
  [phase-2-progress.md](docs/phase-2-progress.md) and
  [phase-1-progress.md](docs/phase-1-progress.md).
- Mermaid sources: [`docs/diagrams/`](docs/diagrams/).

## Roadmap

Phase 1 (foundation), Phase 2 (backend foundation: models, migrations, auth,
profile/taxonomy services, rate limits), and Phase 3 (frontend foundation:
design system, auth screens, workspace shell, profile builder, typed API
client) are complete with the Docker runtime and email-delivery caveats
documented in [docs/progress.md](docs/progress.md). **Phase 4 (source
connectors) has not started** and awaits user approval. The full 11-phase
roadmap and estimated 8–12 week solo timeline are in
[docs/phase-0-plan.md](docs/phase-0-plan.md).

## Product rules

- Never invent repositories, papers, datasets, or URLs. Source attribution and
  `retrieved_at` are always preserved.
- Keep source facts, heuristic estimates, and AI-generated content separate.
- Ranking scores and explanations are deterministic; AI is optional and must
  cite stored evidence IDs without URL fields.
- No nonfunctional buttons, fake results, or unlabeled mock data.
- No secrets in the frontend or git.
