# Phase 2 Progress and Verification (Archived)

**Date:** 2026-12-29
**Phase:** 2 — Backend foundation
**Status:** Complete for code, migrations, tests, and documentation. Compose
runtime/image build and email delivery remain documented environment/scope
limits.

> Archived record. Phase 3 is implemented and verified in
> [progress.md](progress.md). Phase 1 is archived in
> [phase-1-progress.md](phase-1-progress.md) (commit `a05f53c`).

## 1. Deliverables Checklist

- [x] **Dependencies:** Alembic as a runtime dependency; `argon2-cffi`,
      `email-validator`, and `pgvector` added; `dev` extra includes `httpx`;
      `backend/uv.lock` updated (56 packages resolved).
- [x] **SQLAlchemy models:** all 30 tables across
      `identity`, `taxonomy`, `projects`, `personalization`, and `operations`
      model modules; shared naming convention, UUID/timestamp mixins,
      `StrEnum` vocabularies stored as `VARCHAR` with generated `CHECK`
      constraints.
- [x] **Alembic migrations:** async environment (`backend/alembic/env.py`) and
      reversible revision `0001_initial_schema` creating all 30 tables,
      35 `CHECK` constraints, HNSW cosine index on
      `project_embeddings.embedding`, GIN index on generated
      `projects.search_vector`, hash index on `project_sources.source_url`, and
      supporting unique/foreign-key/index definitions. No tables are created at
      application startup.
- [x] **Taxonomy seed:** canonical definitions in `app/db/seed_data.py`,
      idempotent `seed_taxonomy` in `app/db/seed.py`, and
      `python -m app.cli seed-taxonomy` CLI. Seeds 8 academic branches,
      34 specializations, 29 domains, 8 categories, 60 skills, 53
      branch-domain mappings, and 96 specialization-domain mappings.
- [x] **Security helpers:** Argon2id password hashing (`t=3`, `m=65536 KiB`,
      `p=4`), constant-time verification wrapper, rehash support, opaque 256-bit
      token generation, SHA-256 token/identifier hashing, and auth cookie
      helpers.
- [x] **Token delivery seam:** `NoopTokenDelivery` default,
      `LoggingTokenDelivery` for non-production development, and configurable
      production guards (`AUTH_DEV_LOG_TOKENS=true` and `COOKIE_SECURE=false`
      are both refused when `APP_ENV=production`). No email provider yet.
- [x] **Auth/session service and endpoints:** anti-enumeration registration
      (202 generic), login (Argon2id + dummy hash timing + rehash + session
      cookies), logout revocation, session lookup with sliding idle / fixed
      absolute expiry, single-use email verification, generic password-reset
      request, and reset confirmation that revokes all sessions.
- [x] **CSRF and origin enforcement:** `X-CSRF-Token` must match the
      `projectscout_csrf` cookie and the active session's stored CSRF hash for
      authenticated mutations; auth mutations and CSRF-protected routes reject
      disallowed `Origin` values and `Sec-Fetch-Site: cross-site`.
- [x] **Rate limits:** PostgreSQL `rate_limit_counters` fixed-window limiter for
      register/login/verify/reset flows with hashed IP/account bucket keys,
      committed increments, `429 RATE_LIMITED`, `Retry-After`, and
      `details.retry_after_seconds`; configurable `TRUSTED_PROXY_HOPS`.
- [x] **Taxonomy/profile services and endpoints:** public
      `GET /api/v1/taxonomies` and `GET /api/v1/branches`; authenticated
      `GET/PUT /api/v1/me/profile`, `PUT /api/v1/me/skills`,
      `PUT /api/v1/me/domains` with partial updates, branch/specialization
      consistency (auto-clear on branch change), validation, and per-user
      scoping.
- [x] **Tests:** 64 backend unit tests and 38 PostgreSQL integration tests
      covering migrations, schema constraints/FTS/pgvector, auth/session/token
      flows, CSRF/origin, rate limits, profiles, taxonomy, seed idempotency,
      and CLI.
- [x] **Infrastructure:** Compose `migrate` one-shot service
      (`alembic upgrade head && python -m app.cli seed-taxonomy`) with `api`
      and `worker` depending on its successful completion; backend `Dockerfile`
      copies `alembic.ini` and `alembic/`; `.env.example` and
      `backend/.env.example` document Phase 2 settings; `dev_bootstrap.ps1`
      next-step text updated.
- [x] **Documentation:** [database.md](database.md), [api.md](api.md),
      [security.md](security.md), [architecture.md](architecture.md),
      [deployment.md](deployment.md), [evaluation.md](evaluation.md),
      [phase-0-plan.md](phase-0-plan.md), `README.md`, and
      `backend/README.md` updated to separate implemented Phase 2 behavior from
      later-phase plans.
- [ ] **Compose runtime and image build** on a Docker-capable host — **not
      verified locally** because Docker CLI/daemon is absent. See
      [Section 4](#4-environment-limitations).
- [ ] **Email delivery provider** — out of Phase 2 scope; production email
      verification and password reset cannot reach users until an adapter is
      added.

## 2. Environment Used

| Item | Value |
| --- | --- |
| OS / shell | Windows, PowerShell |
| Backend | `.venv` Python **3.12.16**; `uv 0.14.0` via `python -m uv`; 56 packages resolved |
| Local database | `pgserver 0.1.4` (optional `localdb` extra) bundling **PostgreSQL 16.2** with **pgvector 0.6.2**, data directory under `D:\Temp` to conserve C: space |
| Docker | **Not installed** (no Compose runtime or image build) |
| Frontend re-check | Node `v26.3.1`, npm `11.16.0` (existing Phase 1 app, unchanged) |

## 3. Verification Results

### Backend static checks and tests

| Check | Result |
| --- | --- |
| `python -m uv lock --check` (from `backend/`) | PASS — lockfile up to date (56 packages resolved, exit 0). |
| `.\.venv\Scripts\ruff.exe check .` | PASS — all checks passed. |
| `.\.venv\Scripts\ruff.exe format --check .` | PASS — 65 files already formatted. |
| `.\.venv\Scripts\mypy.exe app` | PASS — no issues in 42 source files (strict). |
| `.\.venv\Scripts\python.exe -m pytest tests\unit -q` | PASS — **64 passed** in 9.87 s, no database required. |
| `TEST_DATABASE_URL=... python -m pytest tests\integration -q` | PASS — **38 passed** in 73.02 s against live PostgreSQL 16.2 + pgvector 0.6.2. |

Integration coverage includes:

- **Migrations/schema:** upgrade → downgrade to base → upgrade on an isolated
  temporary database; all 30 tables plus `alembic_version`; `CHECK`/unique/range
  enforcement; generated English `tsvector` query; `vector(384)` insert and
  cosine query; model/migration parity.
- **Auth/session/tokens:** generic 202 registration; duplicate registration
  without token issuance; login before verification; hardened cookie flags and
  hashed session/CSRF storage; uniform login failures; rehash of outdated
  password hashes; logout revocation and cookie clearing; email verification
  single-use/expiry/wrong-type and sibling-token consumption; reset request
  generic response/rotation/weak-password/enforcement and session revocation;
  sliding idle expiry and fixed absolute expiry; disabled-user rejection.
- **CSRF/origin:** missing, mismatched, or forged CSRF tokens rejected on every
  authenticated mutation; disallowed `Origin` and `Sec-Fetch-Site: cross-site`
  rejected; CORS preflight allows `X-CSRF-Token` only for configured origins.
- **Rate limits:** per-account login limit and account isolation; register IP
  limit with persisted counters, `Retry-After`, and counter commit on blocked
  requests; password-reset per-account limit; verify-email IP limit applied
  before token validation; disable switch; trusted proxy hop resolution.
- **Profiles/taxonomy:** empty overview; full/partial updates and explicit-null
  clearing; branch-change specialization auto-clear; unknown/mismatched
  taxonomy rejections without partial writes; skills/domains replacement,
  ordering, limits, clearing, and cross-user isolation; public taxonomy counts
  and ordering; branch endpoint parity; seed rerun preserving IDs and restoring
  modified names/missing mappings; CLI JSON output.

### Live database and CLI checks

| Check | Result |
| --- | --- |
| `DATABASE_URL=... alembic current` | PASS — `0001_initial_schema (head)`. |
| `DATABASE_URL=... alembic check` | PASS — `No new upgrade operations detected.` (exit 0). |
| Catalog inspection | 31 base tables (30 application + `alembic_version`), 35 `CHECK` constraints. |
| `DATABASE_URL=... python -m app.cli check-db` | PASS — `{"database": "ok", "pgvector": "ok", "pgvector_version": "0.6.2", "error": null}`. |
| `DATABASE_URL=... python -m app.cli seed-taxonomy` (run twice) | PASS — both runs printed identical counts: `branches=8, specializations=34, domains=29, categories=8, skills=60, branch_domains=53, specialization_domains=96`. |

### Real HTTP smoke test (Uvicorn + pgserver)

Started `uvicorn app.main:app` on `127.0.0.1:8765` with `APP_ENV=development`,
`COOKIE_SECURE=false`, `AUTH_DEV_LOG_TOKENS=true`, and the local database URL,
then exercised the network path with an HTTP client:

| Step | Result |
| --- | --- |
| `GET /api/v1/health`, `/api/v1/ready`, `/api/v1/taxonomies` | `200`, `ready` with pgvector `0.6.2`, 8 branches. |
| `POST /api/v1/auth/register` with allowed `Origin` | `202`, generic message; no token in response body; API log emitted `auth.dev_token_issued` and `auth.registered`. |
| `POST /api/v1/auth/login` with same account | `200`; two `Set-Cookie` headers — `projectscout_session` `HttpOnly` + `SameSite=lax`, `projectscout_csrf` JS-readable; no token in JSON. |
| `GET /api/v1/auth/session` | `200` with matching user. |
| `PUT /api/v1/me/profile` without CSRF header | `403`. |
| `PUT /api/v1/me/profile` with CSRF header, selected branch/specialization, goals, weekly hours | `200`; trimmed goals and matching specialization returned. |
| `POST /api/v1/auth/logout` with CSRF header | `204`. |
| `GET /api/v1/auth/session` after logout | `401`. |

The smoke-created user was removed by the subsequent integration-suite cleanup
(final `users=0`).

### Frontend, infrastructure, and configuration

| Check | Result |
| --- | --- |
| `frontend`: `npm run lint`, `npm run typecheck`, `npm run build` | PASS — no frontend source changed in Phase 2; Next.js 16.5.3 production build succeeds. The UI is still the Phase 1 live status page. |
| `docker-compose.yml` and `.github/workflows/ci.yml` YAML parse | PASS — Compose services `api`, `db`, `migrate`, `worker`; workflow jobs `backend`, `compose`, `frontend`. Syntax/parse only, not Compose execution. |
| `scripts/dev_bootstrap.ps1` PowerShell parser check | PASS — no parse errors after updating next-step guidance. |
| Production configuration guards | Unit tests pass: `AUTH_DEV_LOG_TOKENS=true` and `COOKIE_SECURE=false` each raise validation errors when `APP_ENV=production`; idle TTL above absolute TTL rejected; rate limits must be positive; trusted proxy hops bounded `0..5`. |

## 4. Environment Limitations

- **Docker is absent on the verification machine.** Therefore these were not
  executed locally: `docker compose up --build`, backend image build, pulling
  `pgvector/pgvector:pg16`, the `migrate` service inside a container, container
  health checks, volume initialization, and containerized API/worker startup.
  Compose YAML was parsed and reviewed; `api`/`worker` depend on `migrate`
  completing successfully, and CI includes `docker compose config --quiet`.
  Run `docker compose up --build` on a Docker-capable host and check
  `docker compose logs migrate` before relying on the Compose path.
- **GitHub Actions has not been observed running** (no remote/push in this
  environment); the workflow YAML parses and its backend commands match the
  local commands above. Integration tests create/drop temporary databases and
  require a database user with `CREATEDB` (the `pgvector/pgvector:pg16` service
  superuser has it).
- **Different local PostgreSQL build:** verification used bundled PostgreSQL
  16.2 / pgvector 0.6.2 rather than the `pgvector/pgvector:pg16` image. Schema,
  extension, and vector-index behavior are exercised on a real PostgreSQL 16 +
  pgvector server, but the exact image is unverified locally.
- **No email provider:** `NoopTokenDelivery` is the production default, so
  verification and reset tokens are discarded unless an email adapter is added
  later. `AUTH_DEV_LOG_TOKENS=true` is local-development-only and refused in
  production.
- **No retention cleanup:** expired sessions/tokens and old rate-limit rows
  remain in the database until a cleanup job is added; expiry is enforced on
  every use.
- **Frontend scope:** no auth/profile UI, API client CSRF handling, or browser
  verification of auth journeys exists yet (Phase 3). The Phase 1 status page
  remains the only UI.

## 5. Bugs and Adjustments Made During Verification

- The token-delivery unit test initially captured no `INFO` event because the
  test logging configuration filters lower levels at the structlog wrapper;
  fixed by temporarily using an unfiltered bound-logger wrapper around the
  capture, keeping application logging unchanged.
- The migration integration test initially used nested transactions when
  checking that invalid SQL statements fail; replaced with explicit
  `async with engine.begin()` blocks so PostgreSQL transaction-abort behavior is
  exercised correctly.
- Integration cleanup using `TRUNCATE` took roughly three seconds per call on
  the Windows `pgserver` instance; switched to cascading `DELETE` helpers
  (`clear_dynamic_tables`), keeping tests fast and isolated.
- Added the missing production guard refusing `COOKIE_SECURE=false` when
  `APP_ENV=production` (with unit coverage) to match the security documentation.
- Updated stale Phase 1 wording in `app/worker.py` and the migration docstring
  so they describe Phase 2 schema/taxonomy work accurately.

## 6. Phase 3 Entry Gate (Satisfied)

Phase 3 (frontend foundation: design system, real auth/profile screens against
the implemented API, app shell, typed API client with cookie/CSRF handling, and
honest loading/empty/error states) was gated on user approval. That approval was
given and Phase 3 is recorded in [progress.md](progress.md). The Phase 2 API
contracts in [api.md](api.md) and security rules in [security.md](security.md)
remain the reference for frontend and later-phase work.
