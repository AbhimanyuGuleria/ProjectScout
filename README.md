# ProjectScout

**Find the right academic project. Know why it fits.**

ProjectScout is an academic project discovery platform built around verifiable
source records, explainable rankings, and evidence-grounded planning. It is
designed to help students discover real projects from GitHub, arXiv, and Hugging
Face, compare options, and plan learning roadmaps without invented sources or
links.

> **Current status: Phase 1 — Foundation.** The API, PostgreSQL + pgvector
> readiness checks, frontend proxy, and live status page are working. Accounts,
> project catalog, search, ranking, connectors, and AI features are **not**
> implemented yet. See [docs/progress.md](docs/progress.md) for verification
> results and the Docker runtime limitation.

## What works now

- **FastAPI foundation** with validated settings, structured logging, request
  IDs, CORS allowlist, uniform error envelopes, and sanitized 500 responses.
- **System endpoints:** `GET /health` and `GET /api/v1/health` (liveness),
  `GET /ready` and `GET /api/v1/ready` (PostgreSQL + pgvector readiness,
  returning 503 when unavailable).
- **Worker skeleton:** `python -m app.worker` verifies database connectivity on
  a heartbeat; no job handlers are registered yet.
- **Next.js 16 frontend** with a polished Phase 1 status page that calls
  same-origin `/api/v1/health` and `/api/v1/ready` and shows live states,
  including degraded database state.
- **Same-origin proxy:** Next.js rewrites `/api/v1/*` to the server-only
  `BACKEND_URL`; backend URLs and credentials never reach the browser.
- **Infrastructure:** `docker-compose.yml` (`db`, `api`, `worker`), backend
  `Dockerfile`, PostgreSQL init script enabling `vector`, pinned lockfiles, and
  a GitHub Actions CI skeleton.
- **Tests and checks:** backend unit and PostgreSQL/pgvector integration tests,
  Ruff, mypy, ESLint, TypeScript, and production frontend build.

Not yet available: registration/login, student profiles, database migrations,
source connectors, embeddings, hybrid search, ranking, saved projects,
comparison, AI providers, gap analysis, or roadmaps. These are later phases.

## Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4 (shadcn/ui planned in Phase 3) |
| Backend | FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2 async, asyncpg, Alembic, structlog, Uvicorn |
| Database | PostgreSQL 16 + pgvector; `vector(384)` planned for `BAAI/bge-small-en-v1.5` |
| Worker | Same Python codebase, separate process, `jobs` table with `FOR UPDATE SKIP LOCKED` (Phase 2/4) |
| AI providers (planned) | Ollama by default, OpenAI-compatible, Gemini, disabled/503 state |
| Local tooling | Docker Compose, uv (Python 3.12), npm; optional `pgserver` local PostgreSQL fallback |
| Production direction | Vercel frontend + Docker-hosted FastAPI + managed PostgreSQL with pgvector |

## Repository layout

```text
.
├── backend/
│   ├── app/                 FastAPI app, core, db readiness, schemas, worker, CLI
│   ├── tests/               Unit and integration tests
│   ├── Dockerfile           Python 3.12 slim, non-root runtime
│   ├── pyproject.toml       Dependencies, tools, optional dev/localdb extras
│   └── uv.lock              Locked backend dependencies
├── frontend/
│   ├── src/app/             App Router layout, page, globals, icon
│   ├── src/components/      Live system-status client component
│   ├── next.config.ts       `/api/v1/*` rewrite using server-only BACKEND_URL
│   └── package-lock.json    Locked frontend dependencies
├── docs/                    Approved plan, designs, diagrams, progress
├── infra/postgres/init/     One-time PostgreSQL extension initialization
├── scripts/                 dev_bootstrap.ps1 and optional local_db.py
├── .github/workflows/ci.yml CI skeleton
├── docker-compose.yml       Local db + api + worker stack
└── .env.example             Compose environment placeholders/defaults
```

## Quick start with Docker Compose

Prerequisites: Docker Desktop (WSL2 backend preferred on Windows) and Node.js
20.9+ with npm.

```powershell
# 1. Create local Compose environment values
Copy-Item .env.example .env

# 2. Build and start PostgreSQL + pgvector, API, and worker
docker compose up --build

# 3. In a second terminal, start the frontend
Set-Location frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

What the commands do:

- `Copy-Item .env.example .env` creates local-only defaults for Compose.
- `docker compose up --build` builds the backend image and starts `db`, `api`,
  and `worker`; `api` and `worker` wait for a healthy database, and the init
  script enables `vector` on the first database volume.
- `npm ci` installs the exact frontend dependencies from `package-lock.json`.
- `npm run dev` serves Next.js at `http://localhost:3000` and forwards
  `/api/v1/*` to `BACKEND_URL` (default `http://localhost:8000`).

Open `http://localhost:3000` for the live readiness page. Direct checks:

```powershell
curl.exe http://localhost:8000/api/v1/health
curl.exe http://localhost:8000/api/v1/ready
curl.exe http://localhost:3000/api/v1/ready   # through the Next.js proxy
```

API documentation is at `http://localhost:8000/docs`. Worker logs:
`docker compose logs -f worker`. To reset local database data (destructive):
`docker compose down -v`.

You can also copy env files and install locked dependencies with:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev_bootstrap.ps1
```

> **Verification note:** The machine used to implement Phase 1 did not have
> Docker installed, so Compose was syntax-validated but **not executed** there.
> Live readiness was verified with the optional local `pgserver` fallback below.
> Run Compose on a Docker-capable host (or let CI validate its config) before
> relying on it. Details: [docs/progress.md](docs/progress.md).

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
.\.venv\Scripts\python.exe -m app.cli check-db
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a third terminal:

```powershell
Set-Location frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

`local_db.py` creates the `vector` extension, stops PostgreSQL cleanly on
Ctrl+C, and preserves data in the chosen directory. See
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
| `.\.venv\Scripts\pytest.exe tests/unit -q` | Config, middleware, error, health/readiness unit tests; no database needed. |
| `$env:TEST_DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\pytest.exe tests/integration -q` | Live PostgreSQL connectivity, `vector` extension, and pgvector cosine query. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli check-db` | CLI readiness JSON; exit code 0 only when database and pgvector are ready. |
| `.\.venv\Scripts\python.exe -m app.worker` | Worker starts and logs heartbeat with DB/pgvector state (Ctrl+C to stop). |

Run frontend commands from `frontend/`:

| Command | What it verifies |
| --- | --- |
| `npm run lint` | ESLint with Next.js Core Web Vitals and TypeScript rules. |
| `npm run typecheck` | Generates Next.js route types (`next typegen`) and runs strict `tsc --noEmit`. |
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

## Implemented Phase 1 API

| Method | Path | Result |
| --- | --- | --- |
| `GET` | `/api/v1/health` (alias `/health`) | `200` with `status`, `service`, `version`, `environment`. |
| `GET` | `/api/v1/ready` (alias `/ready`) | `200` when PostgreSQL and the `vector` extension are ready; otherwise `503` with `status: "not_ready"`, check states, and `detail` (`database_unavailable` or `pgvector_missing`). |
| `GET` | `/docs`, `/openapi.json` | Interactive docs and versioned OpenAPI schema (root aliases hidden). |

Errors use `{"error": {"code", "message", "request_id", "details"?}}` and
responses include `X-Request-ID`. Full conventions and planned routes are in
[docs/api.md](docs/api.md).

## Configuration

| File | Purpose |
| --- | --- |
| [`.env.example`](.env.example) | Compose defaults: PostgreSQL credentials/database/ports and API port. Copy to `.env`. Local development only. |
| [`backend/.env.example`](backend/.env.example) | `APP_ENV`, `DEBUG`, `LOG_LEVEL`, `DATABASE_URL`, `CORS_ORIGINS`. |
| [`frontend/.env.example`](frontend/.env.example) | Server-only `BACKEND_URL`. Never prefix with `NEXT_PUBLIC_`. |

`.env` and `.env.local` files are gitignored. Do not commit real credentials or
API keys; later phases add only placeholder entries to example files.

## Documentation

- [Phase 0 plan](docs/phase-0-plan.md) — approved scope, architecture summary,
  roadmap, risks, and approval record.
- [Architecture](docs/architecture.md) — system boundaries, request lifecycle,
  runtime topology, and Phase 1 boundaries.
- [Database design](docs/database.md) — planned 30-table schema, provenance
  rules, indexes, and vector/FTS plan.
- [API design](docs/api.md) — implemented Phase 1 endpoints and planned routes.
- [AI/ML methodology](docs/ai-ml-methodology.md) — embeddings, hybrid RRF
  retrieval, ranking weights, enrichment, AI provider interface, and grounding.
- [Evaluation](docs/evaluation.md) — test layers, retrieval/ranking metrics, AI
  grounding and prompt-injection evaluation.
- [Security](docs/security.md) — implemented Phase 1 controls and planned auth,
  API, connector, and AI safeguards.
- [Deployment](docs/deployment.md) — local Compose, Docker-less fallback, and
  production direction.
- [Progress](docs/progress.md) — Phase 1 checklist, verification evidence,
  environment limitation, and next gate.
- Mermaid sources: [`docs/diagrams/`](docs/diagrams/).

## Roadmap

Phase 1 (foundation) is complete with the Docker runtime caveat documented
above. **Phase 2 (backend foundation: models, migrations, auth) has not
started** and awaits approval after Phase 1 review. The full 11-phase roadmap
and estimated 8–12 week solo timeline are in
[docs/phase-0-plan.md](docs/phase-0-plan.md).

## Product rules

- Never invent repositories, papers, datasets, or URLs. Source attribution and
  `retrieved_at` are always preserved.
- Keep source facts, heuristic estimates, and AI-generated content separate.
- Ranking scores and explanations are deterministic; AI is optional and must
  cite stored evidence IDs without URL fields.
- No nonfunctional buttons, fake results, or unlabeled mock data.
- No secrets in the frontend or git.
