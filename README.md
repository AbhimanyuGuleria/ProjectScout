# ProjectScout

**Find the right student project. Know why it fits.**

ProjectScout helps students find real projects from GitHub, arXiv, and Hugging
Face that match their branch, skills, time, and goals. Students describe what
they want in plain language, get ranked projects with links back to the original
sources, compare saved options, see what they need to learn, and optionally ask
a configured AI provider for grounded improvement ideas.

Nothing is invented: every project, paper, dataset, and link shown in the app
comes from stored source records.

## What works today

- **Natural-language search box:** the landing page and `/workspace/search`
  accept a sentence like _"I'm a CSE student. I know Python and want an
  intermediate AI project related to healthcare, software-only."_ It is parsed
  into editable branch, skill, topic, difficulty, time, and hardware chips before
  searching. The older filters stay available under "Refine filters (optional)".
- **Live discovery:** submitting a search calls `POST /api/v1/search/discover`,
  which queues owner-scoped `github_search`, `arxiv_search`, and
  `huggingface_search` jobs. The frontend polls `GET /api/v1/jobs/{job_id}` (with
  friendly progress and a timeout), then calls `POST /api/v1/search` to return
  ranked results. The worker enriches and embeds newly found projects. If a
  source fails or times out, the UI shows a clear friendly notice and still
  returns results from stored projects.
- **One-command catalog pre-fill:** `python -m app.cli prefill` runs live source
  searches, enriches and embeds the ingested projects, and prints a JSON
  summary.
- **Honest matching:** ranking combines semantic similarity (pgvector) with
  PostgreSQL full-text search and profile/preference scoring. Every result
  shows plain-language `match_reasons` ("why this matches you"), grouped links
  to related research papers, datasets, and project pages, difficulty, and
  estimated time. Missing difficulty/time is computed during enrichment instead
  of showing an empty state.
- **Duplicate control:** the same project arriving from multiple sources is
  merged by normalized URL or high-similarity normalized title; a new source
  record is attached without overwriting stored project facts.
- **Saved projects, comparisons, learning gaps, and roadmaps:** save projects,
  compare 2–4 side by side, generate gap reports ("what you need to learn"),
  and build ordered learning roadmaps.
- **Optional AI, safely gated:** `GET /api/v1/ai/status` reports whether a
  provider is configured. When AI is disabled, the UI hides AI actions and
  shows a friendly message instead of a raw error; deterministic features keep
  working. When enabled, comparison summaries and the "Improve this project"
  section on project detail pages use only stored project data, reject URLs/links
  in AI output, and are validated with strict schemas.
- **Plain-language student UI:** student-facing screens avoid internal jargon
  (no phase numbers, status panels, query IDs, embedding model names, retrieval
  modes, or API/database details). Errors and empty states say what happened and
  what to do next.
- **Email verification and password reset:** optional for sign-in; delivered by
  SMTP when configured. In local development, tokens are printed in the API log
  (`AUTH_DEV_LOG_TOKENS=true`). Production refuses to start without SMTP
  configured.
- **Accounts and security:** Argon2id passwords, opaque session/CSRF tokens,
  `HttpOnly`/`SameSite=Lax` cookies, CSRF/origin checks, database-backed rate
  limits, and owner-scoped jobs, searches, saved projects, comparisons, reports,
  and roadmaps.

## Current verification

- **Backend:** 244 unit tests and 75 PostgreSQL integration tests (319 total),
  Ruff clean, strict mypy clean (74 source files).
- **Frontend:** 88 Vitest tests across 6 files, ESLint clean, TypeScript clean,
  production `next build` passes.
- **Live discovery end-to-end:** `backend/tests/integration/test_live_discovery.py`
  covers `POST /search/discover` → worker source jobs → enrichment/embedding →
  poll job status → `POST /search` ranked results (using fake connectors, no
  outbound network). `test_ai_features.py` covers AI status, project improvement,
  and graceful disabled/invalid-output handling.

Boundaries: automated tests use mocked source transports and deterministic AI
stubs rather than live GitHub/arXiv/Hugging Face or hosted LLM calls; SMTP
delivery is tested with mocked transports. Docker Compose is provided and
config-validated in CI but was not executed on the development host (Docker was
not available there).

## Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS 4, lucide-react, Geist, Vitest |
| Backend | FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2 async, asyncpg, Alembic, argon2-cffi, httpx, structlog, Uvicorn |
| Database | PostgreSQL 16 + pgvector (`vector(384)` + HNSW index, GIN full-text `search_vector`) |
| Worker | Same Python codebase, separate process; claims `jobs` with `FOR UPDATE SKIP LOCKED`, leases/retries, runs connector, enrichment, and embedding handlers |
| Embeddings (optional runtime) | `sentence-transformers` (`BAAI/bge-small-en-v1.5`) via the `embeddings` extra; keyword ranking still works without it |
| AI providers (optional) | `disabled` by default; `ollama`, `openai_compatible`, and `gemini` supported server-side |
| Local tooling | Docker Compose, uv (Python 3.12), npm, optional `pgserver` local PostgreSQL fallback |

## Repository layout

```text
.
├── backend/
│   ├── alembic/             Async Alembic environment + 0001_initial_schema.py
│   ├── app/                 FastAPI app, core, models, schemas, services, connectors, db seed, worker, CLI
│   ├── tests/               Unit and PostgreSQL integration tests + offline connector fixtures
│   ├── Dockerfile           Python 3.12 slim, non-root runtime; optional INSTALL_EMBEDDINGS build arg
│   ├── pyproject.toml       Dependencies, tools, optional dev/localdb/embeddings extras
│   └── uv.lock              Locked backend dependencies
├── frontend/
│   ├── src/app/             App Router: landing, auth pages, workspace overview/profile/search/projects/saved/comparisons/roadmaps
│   ├── src/components/      Auth forms, NL search box, workspace shell, profile builder, search explorer, result cards, project sources, UI primitives
│   ├── src/lib/             Typed API client, NL search parser, discovery polling, search/source helpers, profile logic, validation, tests
│   ├── next.config.ts       `/api/v1/*` rewrite using server-only BACKEND_URL
│   └── package-lock.json    Locked frontend dependencies
├── docs/                    API, architecture, deployment, AI methodology, security, progress notes
├── infra/postgres/init/     PostgreSQL `vector` extension initialization
├── scripts/                 dev_bootstrap.ps1 and optional local_db.py
├── .github/workflows/ci.yml GitHub Actions CI (backend, frontend, Compose config)
├── docker-compose.yml       Local db + migrate + api + worker stack
└── .env.example             Compose environment defaults
```

## Quick start with Docker Compose

Prerequisites: Docker Desktop and Node.js 20.9+ with npm.

```powershell
# 1. Create local Compose environment values
Copy-Item .env.example .env

# Optional: include the sentence-transformers runtime in the image for semantic
# embeddings (larger image, slower first build). Without it, search still works
# with keyword ranking.
# (Set INSTALL_EMBEDDINGS=true in .env before the next step.)

# 2. Build and start PostgreSQL + pgvector, migrations/seed, API, and worker
docker compose up --build

# 3. In a second terminal, start the frontend
Set-Location frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

What the commands do:

- `.env` defaults work for local HTTP development on localhost:
  `COOKIE_SECURE=false`, `AUTH_DEV_LOG_TOKENS=true`, `EMAIL_PROVIDER=noop`,
  `AI_PROVIDER=disabled`.
- `docker compose up --build` builds the backend image and starts `db`,
  `migrate`, `api`, and `worker`. `db` enables `vector` on first initialization
  of its volume; the one-shot `migrate` service waits for a healthy database,
  runs `alembic upgrade head && python -m app.cli seed-taxonomy`, and exits;
  `api` and `worker` start only after `migrate` succeeds.
- `npm run dev` serves Next.js at `http://localhost:3000` and forwards
  `/api/v1/*` to `BACKEND_URL` (default `http://localhost:8000`).

Open `http://localhost:3000`, register an account, and try the example sentence
on the home page or `/workspace/search`. The worker must be running for live
discovery to complete. Interactive API docs are at `http://localhost:8000/docs`.

Useful checks:

```powershell
curl.exe http://localhost:8000/api/v1/health
curl.exe http://localhost:8000/api/v1/ready
curl.exe http://localhost:3000/api/v1/ready   # through the Next.js proxy
curl.exe http://localhost:8000/api/v1/taxonomies
docker compose logs migrate                   # migration + seed summary
docker compose logs -f api                    # auth.dev_token_issued logs in local dev
docker compose logs -f worker                 # worker lifecycle + DB/pgvector heartbeat
```

### Pre-fill the catalog (one command)

To populate projects without clicking through the UI first (for example to warm
the catalog for demos or offline browsing), run the `prefill` CLI inside the
running API container or from a local backend venv with `DATABASE_URL` set:

```powershell
# Docker Compose
docker compose exec api python -m app.cli prefill --limit 5

# Or local backend venv
Set-Location backend
.\.venv\Scripts\python.exe -m app.cli prefill --limit 5
```

`prefill` defaults to the queries `machine learning`, `computer vision`, `web
application`, and `data science`. Pass `--query` one or more times to customize:

```powershell
python -m app.cli prefill --query "medical image classification" --query "chatbot" --limit 3
```

It searches GitHub, arXiv, and Hugging Face models and datasets, enriches and
embeds the ingested projects, tolerates per-source failures, prints a JSON
summary, and exits non-zero only when every source failed and nothing was
ingested. Live source searches require outbound network access.

### Email delivery and verification

Registration creates an active account; email verification is optional for
signing in. Verification and password-reset links are delivered as follows:

- **Local development (default):** `AUTH_DEV_LOG_TOKENS=true` prints the raw
  verification/reset link tokens to the API logs as `auth.dev_token_issued`
  events. Use `docker compose logs -f api` and paste the token into
  `/verify-email` or `/reset-password`. This flag is refused when
  `APP_ENV=production`.
- **Production:** set `APP_ENV=production`, `EMAIL_PROVIDER=smtp`, and the SMTP
  settings below. **The backend refuses to start in production unless
  `EMAIL_PROVIDER=smtp` and `SMTP_HOST` are configured.** This fail-fast check
  keeps a misconfigured deployment from silently dropping verification and
  password-reset emails.

| Variable | Purpose | Example |
| --- | --- | --- |
| `EMAIL_PROVIDER` | `smtp` (required in production) or `noop` (local only) | `smtp` |
| `SMTP_HOST` | SMTP server hostname (required with `smtp`) | `smtp.gmail.com` |
| `SMTP_PORT` | SMTP port | `587` |
| `SMTP_USERNAME` | SMTP username (if your provider requires auth) | `apikey` or full address |
| `SMTP_PASSWORD` | SMTP password / API key (secret store only) | `********` |
| `SMTP_FROM_EMAIL` | Sender address | `no-reply@yourdomain.com` |
| `SMTP_USE_TLS` | Use STARTTLS on the SMTP connection | `true` |
| `APP_PUBLIC_URL` | Public frontend URL used to build links | `https://app.yourdomain.com` |

Set these in your platform's secret manager or `.env` (never commit real
credentials). `SMTP_USE_TLS=true` works with port 587 STARTTLS providers; use
your provider's documented port/settings otherwise.

In the UI, registration and password-reset screens tell the student what to do
next ("Check your email", check spam, sign in now, or open the verification
link). If an email isn't configured in a local setup, the screens mention that
the token is printed in the local server log instead.

### AI provider setup (optional)

AI features are off by default (`AI_PROVIDER=disabled`). In that state:

- `GET /api/v1/ai/status` returns `{available: false, ...}` with a friendly
  message.
- The UI hides "Generate AI summary" and "Improve this project" actions rather
  than showing dead buttons or raw errors.
- `POST /api/v1/comparisons/{id}/summary` and
  `POST /api/v1/projects/{id}/improve` return HTTP 503 `AI_DISABLED` with a
  friendly message if called directly.
- Search, comparisons, gap reports, and roadmaps remain fully available.

To turn AI on, configure **one** server-side provider in `.env` (or backend
environment):

**Option A — local Ollama (no hosted key needed):**

```dotenv
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2
```

For Ollama running on the host while the API runs in Docker, set
`OLLAMA_BASE_URL=http://host.docker.internal:11434` and make sure Ollama is
listening on an interface reachable from the container.

**Option B — OpenAI or any OpenAI-compatible endpoint:**

```dotenv
AI_PROVIDER=openai_compatible
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
OPENAI_API_KEY=your-key-from-secret-store
```

**Option C — Google Gemini:**

```dotenv
AI_PROVIDER=gemini
GEMINI_MODEL=gemini-2.0-flash
GEMINI_API_KEY=your-key-from-secret-store
```

After changing `.env`, restart `api` (and `worker` if needed). Check readiness
through the UI or `GET /api/v1/ai/status` (authenticated); it reports
`available: true` with the active provider/model when configured. AI output is
validated strictly: it must stay grounded in stored project data, may not
introduce URLs or links, and invalid provider output returns HTTP 502
`AI_INVALID_OUTPUT` with a friendly UI message. Optional tuning:
`AI_TIMEOUT_SECONDS`, `AI_MAX_RETRIES`, `AI_MAX_OUTPUT_TOKENS`,
`AI_MAX_CONTEXT_CHARS`.

### Embeddings runtime

The default embedding provider is local `sentence-transformers` with
`BAAI/bge-small-en-v1.5`, exposed as the optional `embeddings` extra:

```powershell
# Local backend venv
Set-Location backend
python -m uv sync --extra dev --extra embeddings
# or with pip inside an existing venv:
.\.venv\Scripts\pip.exe install -e ".[embeddings]"

# Then embed stored projects (first run downloads the model)
.\.venv\Scripts\python.exe -m app.cli embed --limit 100
```

For Docker Compose, set `INSTALL_EMBEDDINGS=true` in `.env` before
`docker compose up --build`; the backend image installs the extra and worker
embedding jobs can generate vectors. Without the runtime, search still returns
keyword-ranked results and embedding jobs report a clear error in the job
result; the student UI never displays `keyword-only fallback`, `EMBEDDING_*`
codes, or model names. `EMBEDDING_PROVIDER=hashing` is available for offline
tests/local demos and is refused in production. A CPU benchmark of the default
model is in [docs/live-eval-report.md](docs/live-eval-report.md).

### Local auth notes

- Browser auth requests must send an allowed `Origin` (local frontend origins
  are configured in Compose), and authenticated mutations send `X-CSRF-Token`
  matching the `projectscout_csrf` cookie. See [docs/api.md](docs/api.md) and
  [docs/security.md](docs/security.md).
- To reset local database data (destructive): `docker compose down -v`. The next
  `docker compose up --build` recreates the volume, extension, schema, and seed
  data. To re-run migrations/seed only: `docker compose run --rm migrate`.
- Optional local bootstrap without Docker is available with
  `powershell -ExecutionPolicy Bypass -File .\scripts\dev_bootstrap.ps1`.

## Quick start without Docker (optional fallback)

For machines without Docker, the backend has a `localdb` extra that runs
PostgreSQL 16 + pgvector through `pgserver` (local development only; requires
Python 3.12 and `uv`).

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
$env:COOKIE_SECURE = "false"
$env:AUTH_DEV_LOG_TOKENS = "true"

# Apply schema migrations and seed the standard branches/topics/skills lists
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.cli seed-taxonomy

# Confirm connectivity/pgvector, then start the API
.\.venv\Scripts\python.exe -m app.cli check-db
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# In another terminal (same DATABASE_URL): start the worker for live discovery
# .\.venv\Scripts\python.exe -m app.worker
# Optional: pre-fill projects with one command
# .\.venv\Scripts\python.exe -m app.cli prefill --limit 5
```

In a third terminal start the frontend:

```powershell
Set-Location frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

`local_db.py` creates the `vector` extension, stops PostgreSQL cleanly on
Ctrl+C, and preserves data in the chosen directory. A local `backend/.env` can
hold the same variables; see `backend/.env.example`. For semantic embeddings,
install the extra with
`.\.venv\Scripts\pip.exe install -e ".[embeddings]"` (or add
`--extra embeddings` to `uv sync`).

## Development checks

Run backend commands from `backend/` after
`python -m uv sync --extra dev` (add `--extra localdb` for the fallback above,
`--extra embeddings` for semantic embeddings). On macOS/Linux use `.venv/bin/...`
instead of `.venv\Scripts\...`.

| Command | What it verifies |
| --- | --- |
| `.\.venv\Scripts\ruff.exe check app tests` | Lint, import order, bugbears, async/pyupgrade rules. |
| `.\.venv\Scripts\mypy.exe app` | Strict static typing of the backend app (74 source files). |
| `.\.venv\Scripts\pytest.exe tests/unit -q` | Config, middleware, errors, security helpers, schemas, token/SMTP delivery, seed data, connector parsers/dedup, worker helpers, embedding providers, RRF/ranking, enrichment, AI validation, planning, search schema, and production config guards (244 tests; no database/network). |
| `$env:TEST_DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\pytest.exe tests/integration -q` | Migrations, FTS/vector queries, auth/CSRF/origin, profiles, connector cache/rates/dedup, worker, CLI, enrichment/embeddings, search, projects/saved/comparisons/AI summary, analysis reports/roadmaps, dashboard/job ownership, live discovery flow, cross-source dedup, `prefill` CLI, and AI status/improve (75 tests). |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\alembic.exe upgrade head` | Applies the schema migration. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\alembic.exe check` | Fails if ORM metadata and migrated schema differ. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli check-db` | CLI readiness JSON; exit code 0 only when database and pgvector are ready. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli seed-taxonomy` | Idempotent taxonomy seed; prints JSON counts. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli prefill --limit 5` | Live-search GitHub/arXiv/Hugging Face, enrich and embed new projects; prints JSON summary. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.cli fetch ... \| search ... \| enqueue ...` | Lower-level connector, enqueue, `enrich`, and `embed` commands; all print JSON. |
| `$env:DATABASE_URL="postgresql+asyncpg://..."; .\.venv\Scripts\python.exe -m app.worker` | Worker claims/retries jobs, runs connector/enrichment/embedding handlers, runs discovery post-processing, logs heartbeats. |

Integration tests require a dedicated migrated database (CI uses
`projectscout` on `pgvector/pgvector:pg16`); they clear dynamic tables between
tests.

Run frontend commands from `frontend/`:

| Command | What it verifies |
| --- | --- |
| `npm run lint` | ESLint with Next.js Core Web Vitals and TypeScript rules. |
| `npm run typecheck` | Generates Next.js route types (`next typegen`) and runs strict `tsc --noEmit`. |
| `npm run test` | Vitest unit tests (88 tests across 6 files) for the API client, validation, profile logic, search/source helpers, natural-language search parsing, and discovery polling; no backend needed. |
| `npm run build` | Production Next.js build. |
| `npm run start` | Serve the production build (run `npm run build` first). |

`BACKEND_URL` is compiled into Next.js rewrites at build time: set it in
`frontend/.env.local` (or the Vercel environment) before `npm run build`, and
rebuild after changing it.

## Implemented API

| Method | Path | Result |
| --- | --- | --- |
| `GET` | `/api/v1/health` (alias `/health`) | `200` with `status`, `service`, `version`, `environment`. |
| `GET` | `/api/v1/ready` (alias `/ready`) | `200` when PostgreSQL and `vector` are ready; otherwise `503`. |
| `POST` | `/api/v1/auth/register` | `202` generic message; creates an account when the email is available. |
| `POST` | `/api/v1/auth/login` | `200` user + session metadata; sets session and CSRF cookies. |
| `POST` | `/api/v1/auth/logout` | `204`; revokes the session, clears cookies. |
| `GET` | `/api/v1/auth/session` | `200` current user/session; `401` when unauthenticated. |
| `POST` | `/api/v1/auth/verify-email` | `200` `{"status": "verified", "verified_at": ...}`; `400 INVALID_TOKEN` otherwise. |
| `POST` | `/api/v1/auth/password-reset/request` | `202` generic message; sends a reset link/token via configured delivery. |
| `POST` | `/api/v1/auth/password-reset/confirm` | `200` `{"status": "password_reset"}`; revokes sessions. |
| `GET` | `/api/v1/taxonomies` | Seeded branches (with specializations/domains), domains, categories, skills, and constraint options. |
| `GET` | `/api/v1/branches` | Branch list with specializations and domains. |
| `GET/PUT` | `/api/v1/me/profile` | Read/update profile basics. |
| `PUT` | `/api/v1/me/skills` | Replace skill selections with proficiency. |
| `PUT` | `/api/v1/me/domains` | Replace topic interests. |
| `POST` | `/api/v1/search` | Authenticated + CSRF + rate limited. Ranked results with `match_reasons`, score breakdown, retrieval metadata, and project details. |
| `POST` | `/api/v1/search/discover` | Authenticated + CSRF + rate limited. Body `{query, limit?}` (limit 1–20, default 8); enqueues owner-scoped GitHub/arXiv/Hugging Face search jobs and returns `{query, jobs:[{id, source, job_type, status}]}` (HTTP 202). |
| `GET` | `/api/v1/search/{query_id}` | Owner-scoped replay of a persisted search. |
| `GET` | `/api/v1/jobs/{job_id}` | Owner-scoped background job status/result metadata; `404` for unknown or other users' jobs. |
| `GET` | `/api/v1/ai/status` | `{available, provider, model, message}` describing whether AI actions are available. |
| `GET` | `/api/v1/projects/{project_id}` | Full project detail with source facts, tags, estimates, sources, and saved/view state. |
| `POST` | `/api/v1/projects/{project_id}/views` | Record a project view. |
| `POST` | `/api/v1/projects/{project_id}/improve` | Optional grounded AI suggestions (`overview`, `suggested_features`, `improvements`, `suggested_technologies`); `503 AI_DISABLED` when off. |
| `GET/POST` | `/api/v1/saved-projects` | List or save projects; `DELETE /api/v1/saved-projects/{project_id}` removes one. |
| `GET/POST` | `/api/v1/comparisons` | List or create comparisons for 2–4 unique projects; `GET/DELETE /api/v1/comparisons/{id}`. |
| `POST` | `/api/v1/comparisons/{comparison_id}/summary` | Optional grounded AI summary (`503 AI_DISABLED` when off). |
| `GET/POST` | `/api/v1/analysis-reports` | List or generate gap/fit analysis reports; `GET/DELETE .../{report_id}`. |
| `GET/POST` | `/api/v1/roadmaps` | List or generate learning roadmaps; `GET/DELETE .../{roadmap_id}`. |
| `GET` | `/api/v1/me/dashboard` | Workspace counts and recent searches/project views. |
| `GET` | `/docs`, `/openapi.json` | Interactive docs and OpenAPI schema. |

Errors use `{"error": {"code", "message", "request_id", "details"?}}`, include
`X-Request-ID`, and rate-limit responses add `Retry-After`. Auth mutations
require an allowed `Origin`; authenticated mutations require `X-CSRF-Token`.
Full contracts are in [docs/api.md](docs/api.md).

## Configuration files

| File | Purpose |
| --- | --- |
| [`.env.example`](.env.example) | Compose defaults: PostgreSQL, API port, local auth flags, SMTP placeholders, optional `INSTALL_EMBEDDINGS`, source tokens, search/ranking overrides, AI provider settings (`AI_PROVIDER=disabled`). |
| [`backend/.env.example`](backend/.env.example) | Backend variables when running without Compose: `APP_ENV`, `DATABASE_URL`, CORS, session/TTLs, `COOKIE_SECURE`, `AUTH_DEV_LOG_TOKENS`, SMTP settings, source tokens, connector/worker settings, embedding/ranking settings, rate limits, and AI provider settings. |
| [`frontend/.env.example`](frontend/.env.example) | Server-only `BACKEND_URL`. Never prefix with `NEXT_PUBLIC_`. |

`.env` and `.env.local` files are gitignored. Do not commit real credentials or
API keys. Production refuses `AUTH_DEV_LOG_TOKENS=true`,
`COOKIE_SECURE=false`, and `EMBEDDING_PROVIDER=hashing`, and requires
`EMAIL_PROVIDER=smtp` with `SMTP_HOST`.

## Documentation

- [API design](docs/api.md) — request/response contracts and rate limits.
- [Architecture](docs/architecture.md) — system boundaries, request lifecycle, worker processing, and discovery flow.
- [Database design](docs/database.md) — schema, constraints, indexes, and seed data.
- [AI/ML methodology](docs/ai-ml-methodology.md) — embeddings, hybrid RRF retrieval, ranking, enrichment, AI provider seam, and grounded AI validation.
- [Evaluation](docs/evaluation.md) — test layers, golden-query fixture, and benchmark notes.
- [Security](docs/security.md) — auth/session/CSRF/rate-limit and AI grounding controls.
- [Deployment](docs/deployment.md) — Compose, Docker-less fallback, production configuration (SMTP, AI, embeddings), and checklists.
- [Progress](docs/progress.md) — original milestone record and verification notes.

## Product rules

- Never invent repositories, papers, datasets, or URLs. Source attribution and
  `retrieved_at` are preserved.
- Keep source facts, estimated difficulty/time, and AI-generated content
  separate.
- AI is optional, must stay grounded in stored project data, and never emits
  URLs/links.
- No nonfunctional buttons, fake results, or unlabeled mock data.
- No internal jargon on student-facing screens.
- No secrets in the frontend or git.
