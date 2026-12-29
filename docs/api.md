# API Design

**Status:** Phase 1 endpoints are implemented. All other routes listed below are
planned for later phases and are not available yet.

## 1. Conventions

- **Base path:** `/api/v1` for versioned REST endpoints.
- **Format:** JSON request/response bodies; UTF-8.
- **Frontend path:** browser calls same-origin `/api/v1/*`; Next.js rewrites to
  `${BACKEND_URL}/api/v1/*`. Backend origin and secrets never reach the browser.
- **Validation:** Pydantic schemas at the boundary. Do not echo raw rejected
  input values, especially passwords or tokens.
- **Request ID:** clients may send `X-Request-ID` matching
  `[A-Za-z0-9._-]{1,64}`. Valid values are echoed; invalid or missing values are
  replaced with a generated 32-character hex ID. Responses always include
  `X-Request-ID` and `Vary`/CORS headers as applicable.
- **Errors:** uniform envelope:

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Not Found",
    "request_id": "c63a4b41323c434683a4b1ac6d996214",
    "details": []
  }
}
```

`details` is optional. Stable error codes include `BAD_REQUEST`,
`UNAUTHENTICATED`, `FORBIDDEN`, `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `CONFLICT`,
`VALIDATION_ERROR`, `RATE_LIMITED`, `SERVICE_UNAVAILABLE`, and
`INTERNAL_ERROR`.

- **Unexpected errors:** return HTTP 500 with
  `{"code": "INTERNAL_ERROR", "message": "An unexpected error occurred."}`.
  Stack traces and internal details are logged server-side only.
- **CORS:** only origins in `CORS_ORIGINS` are allowed; credentials are
  permitted. Normal browser traffic is same-origin via the Next.js rewrite.
- **Interactive docs:** `/docs` (Swagger UI) and `/openapi.json`; `/redoc` is
  disabled.
- **Probes:** `/health` and `/ready` are unversioned aliases for platform probes
  and are hidden from OpenAPI.

## 2. Implemented Phase 1 Endpoints

### `GET /api/v1/health` (alias: `GET /health`)

Liveness probe. HTTP 200 when the process is serving requests.

```json
{
  "status": "ok",
  "service": "ProjectScout API",
  "version": "0.1.0",
  "environment": "development"
}
```

### `GET /api/v1/ready` (alias: `GET /ready`)

Readiness probe. Checks `SELECT 1` and that the `vector` extension is installed.
HTTP 200 when both pass; HTTP 503 otherwise. The response model is the same in
both cases.

Ready:

```json
{
  "status": "ready",
  "checks": {
    "database": "ok",
    "pgvector": "ok"
  },
  "pgvector_version": "0.6.2",
  "detail": null
}
```

Not ready (example: extension missing):

```json
{
  "status": "not_ready",
  "checks": {
    "database": "ok",
    "pgvector": "unavailable"
  },
  "pgvector_version": null,
  "detail": "pgvector_missing"
}
```

`detail` values are `database_unavailable` or `pgvector_missing`. No
connection strings, credentials, or raw exception text are returned.

### Phase 1 verification targets

The frontend home page calls `/api/v1/health` and `/api/v1/ready` in the browser
and displays live states for the web app, API, and PostgreSQL + pgvector.

## 3. Planned API Surface (Phase 2+)

These routes are **design targets**, not implemented behavior. Final request and
response schemas will be added with their phases and exposed in OpenAPI.

### Auth and session (`/api/v1/auth/*`)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/auth/register` | Create account; issue verification token; never log passwords. |
| `POST` | `/auth/login` | Verify credentials; create server-side session and set `HttpOnly`, `Secure`, `SameSite=Lax` cookie. |
| `POST` | `/auth/logout` | Revoke current session and clear cookie. |
| `GET` | `/auth/session` | Return current authenticated user/session summary. |
| `POST` | `/auth/verify-email` | Consume single-use verification token. |
| `POST` | `/auth/password-reset/request` | Start password reset (always returns a generic response). |
| `POST` | `/auth/password-reset/confirm` | Consume single-use reset token and set new password. |

State-changing cookie-authenticated requests require CSRF protection. Tokens
are never returned in JSON or stored in browser storage.

### Profile and taxonomy

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/branches` | List branches with specializations and related domains. |
| `GET` | `/taxonomies` (or focused `/skills`, `/domains`, `/categories`) | List canonical taxonomy terms for profile and filters. |
| `GET` | `/me/profile` | Get own student profile, skills, and domains. |
| `PUT` | `/me/profile` | Update branch, specialization, goals, and constraints. |
| `PUT` | `/me/skills` | Replace/update own skill selections. |
| `PUT` | `/me/domains` | Replace/update own domain interests. |

### Search and projects

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/search` | Run hybrid retrieval, persist `search_queries` and `search_results`, return ranked results with score contributions and deterministic explanations. |
| `GET` | `/search/{query_id}` | Re-read a previous search and its results. |
| `GET` | `/projects/{project_id}` | Project detail with source records, attribution, `retrieved_at`, evidence tags, and derived fields labelled. |
| `POST` | `/projects/{project_id}/views` | Record a project view for the authenticated user (or accepted anonymous view policy). |

Search requests may include query text and optional filters/constraints
(branch, domains, technologies, difficulty, duration, hardware, project type).
Every result must carry evidence/source identifiers and score breakdowns.

### Saved projects, comparisons, and reports

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/saved-projects` | List own saved projects. |
| `POST` | `/saved-projects` | Save a project for the current user. |
| `DELETE` | `/saved-projects/{project_id}` | Remove a saved project. |
| `POST` | `/comparisons` | Create a comparison for a selected set of project IDs; return deterministic feature matrix. |
| `GET` | `/comparisons` | List own comparisons. |
| `GET` | `/comparisons/{comparison_id}` | Read comparison with projects, evidence, and optional generated summary status. |
| `POST` | `/comparisons/{comparison_id}/summary` | Request optional AI narrative; returns 503 when AI is disabled; output validated and evidence-referenced. |
| `POST` | `/analysis-reports` | Request gap/fit analysis report for a project (job-backed or synchronous per phase design). |
| `GET` | `/analysis-reports/{report_id}` | Read report status/content, provider metadata, and evidence references. |
| `POST` | `/roadmaps` | Request an evidence-grounded roadmap for a target project and constraints. |
| `GET` | `/roadmaps` | List own generated roadmaps. |
| `GET` | `/roadmaps/{roadmap_id}` | Read roadmap, status, and evidence references. |
| `GET` | `/jobs/{job_id}` | Poll status/result metadata for own job-backed operations. |

Long-running generation and connector work uses `jobs`. Endpoints that trigger
AI while no provider is configured return HTTP 503 with a stable error code;
non-AI features continue to work.

## 4. Pagination, Limits, and Rate Controls

- List endpoints use bounded `limit` and cursor or offset pagination defined
  with the endpoint in its phase.
- Request body sizes, string lengths, comparison set sizes, and query lengths
  are bounded by Pydantic validators.
- Sensitive endpoints (auth, search, AI generation) are rate-limited using
  `rate_limit_counters` and return HTTP 429 (`RATE_LIMITED`) with retry
  guidance.

## 5. Response Data Rules

- Source facts, heuristic estimates, and AI-generated content use distinct
  fields/objects so the frontend never has to guess their origin.
- Source responses include `source`, external identifier, source URL, and
  `retrieved_at`.
- AI-generated outputs never contain external URLs; they reference stored
  evidence IDs. The backend returns resolved evidence metadata only from stored
  records.
- Rankings expose component contributions used by deterministic explanation
  generation.
