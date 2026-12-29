# ProjectScout Backend

FastAPI service for ProjectScout. Phase 1 provides the application foundation;
Phase 2 adds the database schema/migrations, taxonomy seed, cookie auth,
profiles, and rate limits.

## Implemented surface

- `GET /health`, `GET /api/v1/health` — liveness
- `GET /ready`, `GET /api/v1/ready` — PostgreSQL + pgvector readiness
- `GET /api/v1/taxonomies`, `GET /api/v1/branches` — seeded canonical taxonomy
- `POST /api/v1/auth/register`, `login`, `logout`, `verify-email`,
  `password-reset/request`, `password-reset/confirm` — auth/session flows
- `GET /api/v1/auth/session` — current session/user
- `GET/PUT /api/v1/me/profile`, `PUT /api/v1/me/skills`,
  `PUT /api/v1/me/domains` — authenticated student profile
- `/docs`, `/openapi.json` — OpenAPI documentation
- `python -m app.cli check-db` — database/pgvector connectivity check
- `python -m app.cli seed-taxonomy` — idempotent canonical taxonomy seed
- `python -m app.worker` — worker skeleton (database heartbeat only; no job
  handlers registered yet)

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

See the repository root `README.md` for setup commands,
[docs/api.md](../docs/api.md) for contracts, and
[docs/progress.md](../docs/progress.md) for Phase 2 verification results.
