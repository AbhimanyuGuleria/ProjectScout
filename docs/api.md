# API Design

**Status:** System, authentication/session, taxonomy, and profile endpoints are
implemented (Phases 1–2) and consumed by the frontend through same-origin
`/api/v1/*` rewrites. Phase 4 adds connector fetch/search/enqueue CLI commands
and worker job handling. Phase 5 adds authenticated `POST /search` and
`GET /search/{query_id}`, embedding CLI/worker jobs, and the `/workspace/search`
UI. Project detail pages, saved items, comparisons, reports, roadmaps, and job
polling remain planned for later phases and are not available yet. Implemented
request/response schemas are published at `/openapi.json` and `/docs`.

## 1. Conventions

- **Base path:** `/api/v1` for versioned REST endpoints.
- **Format:** JSON request/response bodies; UTF-8.
- **Frontend path:** browser calls same-origin `/api/v1/*`; Next.js rewrites to
  `${BACKEND_URL}/api/v1/*`. Backend origin and secrets never reach the browser.
- **Validation:** Pydantic schemas at the boundary with `extra="forbid"` on
  request bodies. Raw rejected input values (passwords, tokens, emails) are
  never echoed in error responses.
- **Request ID:** clients may send `X-Request-ID` matching
  `[A-Za-z0-9._-]{1,64}`. Valid values are echoed; invalid or missing values are
  replaced with a generated 32-character hex ID. Responses always include
  `X-Request-ID` and `Vary`/CORS headers as applicable.
- **Errors:** uniform envelope:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed.",
    "request_id": "c63a4b41323c434683a4b1ac6d996214",
    "details": [
      {
        "location": ["body", "password"],
        "message": "Password must be at least 12 characters long.",
        "type": "value_error"
      }
    ]
  }
}
```

`details` is omitted when empty. Stable error codes include `BAD_REQUEST`,
`UNAUTHENTICATED`, `INVALID_TOKEN` (HTTP 400), `FORBIDDEN`, `NOT_FOUND`,
`METHOD_NOT_ALLOWED`, `CONFLICT`, `VALIDATION_ERROR`, `RATE_LIMITED`,
`SERVICE_UNAVAILABLE`, and `INTERNAL_ERROR`.

- **Rate-limit errors:** HTTP 429 (`RATE_LIMITED`) includes a `Retry-After`
  header (seconds) and `details.retry_after_seconds`.
- **Unexpected errors:** return HTTP 500 with
  `{"code": "INTERNAL_ERROR", "message": "An unexpected error occurred."}`.
  Stack traces and internal details are logged server-side only.
- **CORS:** only origins in `CORS_ORIGINS` are allowed; credentials are
  permitted. Normal browser traffic is same-origin via the Next.js rewrite.
  `CORS_ORIGINS` must also include the public frontend origin because browsers
  send an `Origin` header on same-origin `POST`/`PUT` requests, which the
  backend's origin checks validate.
- **Interactive docs:** `/docs` (Swagger UI) and `/openapi.json`; `/redoc` is
  disabled.
- **Probes:** `/health` and `/ready` are unversioned aliases for platform probes
  and are hidden from OpenAPI.

## 2. System Endpoints (Phase 1)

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

## 3. Authentication and Sessions (Phase 2)

Base path: `/api/v1/auth`. All auth mutation endpoints (`register`, `login`,
`verify-email`, `logout`, `password-reset/request`, `password-reset/confirm`)
validate the `Origin` header against `CORS_ORIGINS` (or the request's own
origin) and reject `Sec-Fetch-Site: cross-site` with HTTP 403 (`FORBIDDEN`,
message `Origin is not allowed.`). None of these endpoints return raw session or
one-time tokens in JSON.

Password policy for new passwords (`register` and `password-reset/confirm`):
12–128 characters, not whitespace-only. Email addresses are normalized to
trimmed lowercase. Login accepts any password up to 128 characters so existing
accounts remain able to sign in after policy changes.

### `POST /api/v1/auth/register`

Creates an account when the email is available and issues a single-use email
verification token (24-hour default TTL). Unless rate limited, it returns HTTP
202 with the same body whether the email is new, already registered, or
disabled, preventing account enumeration:

```json
{
  "message": "Registration received. If this email is not already registered, an account has been created and you can sign in."
}
```

New accounts start `active`; login is allowed before email verification. The
password is Argon2id-hashed before the insert attempt, so duplicate requests do
work comparable to new registrations. No token is created for duplicate emails.
The raw verification token is handed only to the server-side token delivery
adapter (see [Token delivery](#token-delivery)). Rate limited per client IP.

### `POST /api/v1/auth/login`

Request: `{"email": "...", "password": "..."}`. On success returns HTTP 200 and
sets the session and CSRF cookies:

```json
{
  "user": {
    "id": "…",
    "email": "student@example.com",
    "status": "active",
    "email_verified_at": null,
    "created_at": "…"
  },
  "session": {
    "created_at": "…",
    "last_seen_at": "…",
    "expires_at": "…",
    "absolute_expires_at": "…"
  }
}
```

- A new server-side session row is created; the raw session and CSRF tokens are
  sent only as cookies.
- Failures for unknown email, wrong password, or disabled account all return
  HTTP 401 `UNAUTHENTICATED` with `Invalid email or password.` Unknown accounts
  still verify against a dummy Argon2id hash to equalize timing.
- If the stored hash uses outdated Argon2 parameters (or the hasher
  configuration changed), a successful login rehashes the password.
- Disabled users and accounts whose sessions are revoked are rejected.
- Rate limited per client IP and per normalized account email.

### `POST /api/v1/auth/logout`

Authenticated mutation. Requires a valid session cookie, matching CSRF header,
and allowed origin. Revokes the current session (`revoked_at`), clears both
cookies, and returns HTTP 204 with an empty body.

### `GET /api/v1/auth/session`

Returns HTTP 200 with the same `SessionResponse` shape as login, or HTTP 401
`UNAUTHENTICATED` (`Authentication required.`) when the session cookie is
missing, unknown, revoked, idle/absolute-expired, or belongs to a disabled user.

Each authenticated request updates `last_seen_at` and slides `expires_at` to
`min(now + SESSION_IDLE_TTL_SECONDS, absolute_expires_at)`; the absolute
expiry never moves. Defaults: idle 7 days, absolute 30 days.

### `POST /api/v1/auth/verify-email`

Request: `{"token": "..."}`. Consumes a single-use email verification token and
returns HTTP 200:

```json
{
  "status": "verified",
  "verified_at": "2027-01-01T12:00:00Z"
}
```

Unknown, expired, already consumed, or wrong-type tokens (within the 20–512
character input bounds), as well as disabled users, return HTTP 400
`INVALID_TOKEN` with `This token is invalid or has expired.` A missing token or
one outside the bounds returns HTTP 422 `VALIDATION_ERROR`. Tokens are locked
with `FOR UPDATE` during consumption. Successful verification also marks any
other pending verification tokens for that user as consumed. Rate limited per
client IP.

### `POST /api/v1/auth/password-reset/request`

Request: `{"email": "..."}`. Unless rate limited, it returns HTTP 202 with:

```json
{
  "message": "If an account exists for that email, password reset instructions have been issued."
}
```

For an active account, existing unconsumed reset tokens are invalidated and a
new single-use reset token (1-hour default TTL) is delivered through the token
delivery adapter. Unknown or disabled accounts do not receive a token. Rate
limited per client IP and per normalized account email.

### `POST /api/v1/auth/password-reset/confirm`

Request: `{"token": "...", "new_password": "..."}`. On success sets the new
Argon2id password hash, consumes the reset token and any other pending reset
tokens for the user, revokes **all** active sessions for that user, and returns
HTTP 200:

```json
{
  "status": "password_reset"
}
```

Unknown/expired/used/wrong-type tokens (within the 20–512 character token
bounds) return HTTP 400 `INVALID_TOKEN`; malformed input, out-of-bounds tokens,
or weak new passwords return HTTP 422 `VALIDATION_ERROR`. The user is not
automatically logged in. Rate limited per client IP.

### Cookies, CSRF, and origin checks

| Cookie | Flags | Purpose |
| --- | --- | --- |
| `projectscout_session` | `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` when `COOKIE_SECURE=true`, `Max-Age=SESSION_ABSOLUTE_TTL_SECONDS` | Opaque 256-bit session token; stored SHA-256-hashed in `auth_sessions.token_hash`. |
| `projectscout_csrf` | Not `HttpOnly` (readable by frontend JS), `SameSite=Lax`, `Path=/`, `Secure` when `COOKIE_SECURE=true`, same `Max-Age` | CSRF companion token; its SHA-256 hash is stored on the session row. |

- Every authenticated mutation (`POST /auth/logout`, `PUT /me/profile`,
  `PUT /me/skills`, `PUT /me/domains`) requires an `X-CSRF-Token` header that
  matches both the `projectscout_csrf` cookie and the active session's stored
  CSRF hash. Failures return HTTP 403 `FORBIDDEN` (`CSRF validation failed.`).
- Unauthenticated requests to protected routes return HTTP 401
  `UNAUTHENTICATED`; a missing/invalid CSRF token on an authenticated mutation
  returns HTTP 403.
- Cookies are host-only (no `Domain` attribute), so through the Next.js rewrite
  they remain first-party cookies on the frontend origin.
- `COOKIE_SECURE=false` is only for local plain-HTTP development. Configuration
  refuses `COOKIE_SECURE=false` and `AUTH_DEV_LOG_TOKENS=true` when
  `APP_ENV=production`.

### Token delivery

No email provider is wired in Phase 2. `NoopTokenDelivery` is the default and
discards verification/reset tokens. Setting `AUTH_DEV_LOG_TOKENS=true` (local
development only; rejected in production) switches to `LoggingTokenDelivery`,
which emits a structured `auth.dev_token_issued` log event with the raw token,
type, email, and expiry so local flows can be completed. Integration tests
inject a capturing adapter. In production, email verification and password
reset cannot be completed by end users until an email delivery adapter is
added; login and profile features do not depend on delivery.

## 4. Taxonomy Endpoints (Phase 2)

Both endpoints are public (no authentication or CSRF).

### `GET /api/v1/taxonomies`

Returns all canonical taxonomy terms ordered by their seed `sort_order` (then
name), plus the enum options accepted by profile endpoints:

```json
{
  "branches": [
    {
      "id": "…",
      "slug": "computer-science",
      "name": "Computer Science",
      "description": "…",
      "specializations": [
        {"id": "…", "slug": "artificial-intelligence-ml", "name": "…", "description": "…"}
      ],
      "domains": [
        {"id": "…", "slug": "machine-learning", "name": "…", "description": "…"}
      ]
    }
  ],
  "domains": [{"id": "…", "slug": "…", "name": "…", "description": "…"}],
  "categories": [{"id": "…", "slug": "…", "name": "…", "description": "…"}],
  "skills": [{"id": "…", "slug": "…", "name": "…", "description": "…"}],
  "constraint_options": {
    "study_levels": ["undergraduate", "postgraduate", "other"],
    "difficulty_levels": ["beginner", "intermediate", "advanced"],
    "duration_buckets": ["up_to_1_month", "1_to_3_months", "3_plus_months"],
    "hardware_levels": ["none", "basic", "gpu", "specialized"],
    "skill_proficiencies": ["beginner", "intermediate", "advanced"]
  }
}
```

The example is abbreviated; seeded counts are 8 branches, 34 specializations,
29 domains, 8 categories, and 60 skills. `description` is nullable.

### `GET /api/v1/branches`

Returns the same ordered array as `taxonomies.branches` (a JSON list of branch
objects with `specializations` and `domains`).

## 5. Profile Endpoints (Phase 2)

Base path: `/api/v1/me`. All require an authenticated session; mutations
require CSRF and an allowed origin. All queries are scoped to the authenticated
user's ID, so one user cannot read or modify another user's selections.

### `GET /api/v1/me/profile`

Returns HTTP 200 with:

```json
{
  "profile": null,
  "skills": [],
  "domains": []
}
```

before any profile row exists, or with `profile: null` and any saved skills or
domains if those were selected first. Once a profile exists, `profile` contains `user_id`, `academic_branch_id`,
`specialization_id`, `study_level`, `learning_goals`, `preferred_difficulty`,
`available_duration`, `available_hardware`, `preferred_category_id`,
`weekly_hours`, `created_at`, and `updated_at`. `skills` items are
`{skill_id, skill: {id, slug, name, description}, proficiency}` ordered by
skill `sort_order`/name; `domains` items are
`{id, slug, name, description}` ordered by domain `sort_order`/name.

### `PUT /api/v1/me/profile`

Creates or updates the profile and returns the updated overview with HTTP 200.

- **Partial semantics:** only fields present in the JSON body are changed;
  omitted fields stay unchanged, and an explicit `null` clears that field.
- **Fields:** `academic_branch_id`, `specialization_id`, `preferred_category_id`
  (UUIDs), `study_level`, `preferred_difficulty`, `available_duration`,
  `available_hardware` (enum values from `constraint_options`),
  `learning_goals` (trimmed; empty/whitespace becomes `null`; max 1000 chars),
  and `weekly_hours` (integer 1–80). Unknown fields are rejected (422).
- **Specialization consistency:** a specialization must belong to the selected
  branch. If `academic_branch_id` is changed (or cleared) without explicitly
  naming `specialization_id`, a specialization that no longer belongs to the
  branch is automatically cleared. If `specialization_id` is explicitly
  supplied, it must exist and match the resulting branch; otherwise HTTP 422
  `VALIDATION_ERROR` is returned with `details[0].location = ["body", field]`
  and one of:
  - `Unknown academic branch.`
  - `Unknown specialization.`
  - `Unknown project category.`
  - `Select an academic branch before selecting a specialization.`
  - `Specialization does not belong to the selected academic branch.`
- A rejected request rolls back all fields. A concurrent first-creation race
  returns HTTP 409 `CONFLICT` (`The profile was modified by another request.
  Please retry.`).

### `PUT /api/v1/me/skills`

Replaces the current user's skill selections with the submitted set (an empty
list clears them):

```json
{
  "skills": [
    {"skill_id": "…", "proficiency": "advanced"},
    {"skill_id": "…"}
  ]
}
```

`proficiency` defaults to `intermediate`; at most 50 selections; duplicate
skill IDs are rejected (422). Unknown skill IDs return HTTP 422
`VALIDATION_ERROR` with `location = ["body", "skills"]` and
`One or more selected skills do not exist.`, leaving prior selections
unchanged. Response: `{"skills": [...]}` in canonical order.

### `PUT /api/v1/me/domains`

Replaces the current user's domain interests with `{"domain_ids": ["…", "…"]}`
(empty list clears them). At most 30 IDs; duplicates rejected (422). Unknown IDs
return HTTP 422 with `location = ["body", "domain_ids"]` and
`One or more selected domains do not exist.`, leaving prior selections
unchanged. Response: `{"domains": [...]}` in canonical order.

## 6. Search Endpoints (Phase 5)

Both search endpoints require an authenticated session. They are consumed by
`/workspace/search` and return the same response shape.

### `POST /api/v1/search`

Requires an authenticated session plus the CSRF header and allowed `Origin`
(authenticated mutation rules). Runs the retrieval/ranking pipeline and persists
the query and ranked result snapshots in `search_queries` and `search_results`.

Request body (`extra="forbid"`):

```json
{
  "query": "vision transformer image classification",
  "limit": 10,
  "filters": {
    "branch_id": null,
    "category_id": null,
    "domain_ids": [],
    "technology_ids": [],
    "difficulty": "advanced",
    "duration": null,
    "hardware": null
  }
}
```

- `query`: trimmed string, 2–300 characters.
- `limit`: integer 1–50, default 10 (booleans rejected).
- `filters`: all fields optional. `branch_id` and `category_id` are taxonomy
  UUIDs; `domain_ids` (max 20) and `technology_ids` (max 50) are UUID lists that
  must not contain duplicates; `difficulty`, `duration`, and `hardware` use the
  seeded constraint enum values. Unknown taxonomy IDs return HTTP 422
  `VALIDATION_ERROR` with field-level `details`. Hard filters exclude
  non-matching projects in SQL before retrieval fusion; soft preferences come
  from the user's saved profile.
- No filters object is required; omitting it applies no hard filters.

Response (`SearchResponse`):

- `query_id`, `query`, `filters`, `created_at`.
- `embedding_model`: active embedding config identifier when semantic retrieval
  ran, otherwise `null`.
- `retrieval`: `{mode: "hybrid" | "keyword_only", degraded_reason}`. Embedding
  failures (for example missing local model runtime with
  `EMBEDDING_DEPENDENCY_MISSING`) degrade truthfully to
  `{"mode": "keyword_only", "degraded_reason": "EMBEDDING_UNAVAILABLE"}`.
- `results`: ordered by `rank_position` with `id`, `final_score`,
  `score_contributions` (ten component scores/weights/contributions, statuses,
  active weight total, keyword query/matched terms, source facts), deterministic
  `explanation`, and `project` (source facts, sources with `retrieved_at`,
  derived tags, and heuristic enrichment kept distinct).

Rate limit: per authenticated user, `SEARCH_RATE_LIMIT_REQUESTS=30` per
`SEARCH_RATE_LIMIT_WINDOW_SECONDS=60` fixed window (bucket
`search:user:<user-id digest>`), returning HTTP 429 `RATE_LIMITED` with
`Retry-After`. A disabled rate-limit setting (`RATE_LIMIT_ENABLED=false`) skips
the check (tests/local tuning only).

### `GET /api/v1/search/{query_id}`

Returns a persisted search response for its owner. Requires authentication; a
missing query or a query owned by another user returns HTTP 404 `NOT_FOUND`.
`retrieval` is derived from the stored embedding model identifier. Stored rank
order, final scores, score contributions, and explanations are returned as
snapshots, while project/source/tag/enrichment payloads are rehydrated from the
current stored rows.

## 7. Implemented Rate Limits (Phases 2 and 5)

Fixed-window counters live in `rate_limit_counters` in PostgreSQL, so limits are
shared across API instances. Auth defaults use a 15-minute window
(`AUTH_RATE_LIMIT_WINDOW_SECONDS=900`):

| Endpoint | Bucket(s) | Default limit per window |
| --- | --- | --- |
| `POST /auth/register` | client IP | `REGISTER_RATE_LIMIT_IP=20` |
| `POST /auth/login` | client IP + normalized account email | `LOGIN_RATE_LIMIT_IP=60`, `LOGIN_RATE_LIMIT_ACCOUNT=10` |
| `POST /auth/verify-email` | client IP | `VERIFY_EMAIL_RATE_LIMIT_IP=30` |
| `POST /auth/password-reset/request` | client IP + normalized account email | `PASSWORD_RESET_RATE_LIMIT_IP=20`, `PASSWORD_RESET_RATE_LIMIT_ACCOUNT=5` |
| `POST /auth/password-reset/confirm` | client IP | `PASSWORD_RESET_CONFIRM_RATE_LIMIT_IP=20` |
| `POST /search` | authenticated user | `SEARCH_RATE_LIMIT_REQUESTS=30` per `SEARCH_RATE_LIMIT_WINDOW_SECONDS=60` |

Identifiers are SHA-256-hashed into bucket keys. Counters are incremented and
committed before returning HTTP 429 so blocked attempts remain limited.
`RATE_LIMIT_ENABLED=false` disables checks (intended for tests/local tuning,
not production). The client IP is the TCP peer address unless
`TRUSTED_PROXY_HOPS` (0–5) is configured, in which case the corresponding
entry from `X-Forwarded-For` is used when it parses as an IP address.

## 8. Connector and Embedding CLI / Worker Surface (Not HTTP)

These commands operate on the backend database and source APIs; they are not
exposed through FastAPI and have no browser/UI surface yet. All commands print
JSON to stdout and return a non-zero exit code on failure.

```text
python -m app.cli fetch github OWNER REPO
python -m app.cli fetch arxiv ID [ID ...]
python -m app.cli fetch huggingface {model,dataset,space} REPO_ID

python -m app.cli search github QUERY [--limit N]
python -m app.cli search arxiv QUERY [--limit N]
python -m app.cli search huggingface QUERY [--resource {model,dataset,space}] [--limit N]

python -m app.cli enqueue JOB_TYPE [--payload JSON_OBJECT]
    [--idempotency-key KEY] [--priority N] [--max-attempts N]

python -m app.cli embed [--project UUID ...] [--limit N] [--force]
```

- **Fetch/search behavior:** each command validates its inputs, uses the
  PostgreSQL payload cache when enabled, consumes the source's rate-limit bucket
  on a cache miss, calls only the source's allowlisted HTTPS API host, parses
  and validates the response, and upserts normalized records into
  `projects`/`project_sources` without modifying enrichment fields.
- **Success output:** fetch/search print a `ConnectorOutcome` JSON object:
  `source`, `resource`, `params`, `retrieved_at`, `from_cache`, `count`, and
  `records` (each with `project_id`, `project_source_id`, `source`,
  `external_id`, `source_url`, and `created`). `retrieved_at` is the payload
  fetch time and is preserved from the cached row on a cache hit. Search
  `limit` defaults to 10 (validated range 1..50); arXiv fetch accepts 1..50 IDs.
- **Enqueue output:** `enqueue` prints the job representation (`id`, `job_type`,
  `status`, `payload`, `priority`, `attempts`, `max_attempts`,
  `idempotency_key`, timestamps/lease fields, `result`, error fields) plus a
  boolean `created`. Reusing an idempotency key returns the existing job with
  `created: false`. Payload keys are validated by the worker when the job runs.
- **Errors:** expected failures print
  `{"error": {"code": "...", "message": "...", "details": ...?}}`. Connector
  errors use stable `CONNECTOR_*` codes (`CONNECTOR_INVALID_INPUT`,
  `CONNECTOR_INVALID_URL`, `CONNECTOR_INVALID_PAYLOAD`,
  `CONNECTOR_INVALID_JSON`, `CONNECTOR_NOT_FOUND`, `CONNECTOR_FORBIDDEN`,
  `CONNECTOR_RATE_LIMITED` with optional `details.retry_after_seconds`,
  `CONNECTOR_TIMEOUT`, `CONNECTOR_NETWORK_ERROR`,
  `CONNECTOR_RESPONSE_TOO_LARGE`, `CONNECTOR_REDIRECT_BLOCKED`,
  `CONNECTOR_HTTP_ERROR`); enqueue validation failures use `VALIDATION_ERROR`.
- **Embedding backfill (`embed`):** embeds selected projects (`--project`
  repeatable) or up to `--limit` projects (default 100) using the configured
  local provider, skipping current embeddings unless `--force` is set. Prints a
  JSON summary (embedded/skipped/failed counts and outcomes) and exits non-zero
  on failure. Embedding errors expose stable codes such as
  `EMBEDDING_DEPENDENCY_MISSING`, `EMBEDDING_MODEL_LOAD_FAILED`,
  `EMBEDDING_ENCODE_FAILED`, and `EMBEDDING_INVALID_VECTOR`; no placeholder
  vectors are written.
- **Worker job types:** `github_fetch`, `github_search`, `arxiv_fetch`,
  `arxiv_search`, `huggingface_fetch`, and `huggingface_search` (Phase 4), plus
  `embed_project` (`{project_id, force?}`) and `embedding_backfill`
  (`{project_ids?, limit?, force?}`) (Phase 5). Payload contracts are listed in
  [architecture.md](architecture.md#6-background-processing). The worker stores
  the same outcome/error JSON in the job result/error fields; `EmbeddingError`
  maps to a worker failure preserving code, message, and retry classification.
- **No public polling API yet:** `GET /jobs/{job_id}` remains planned; inspect
  jobs directly in PostgreSQL or via CLI output for now.

## 9. Planned API Surface (Later Phases)

These routes are **design targets**, not implemented behavior. Final request and
response schemas will be added with their phases and exposed in OpenAPI.

### Projects

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/projects/{project_id}` | Project detail with source records, attribution, `retrieved_at`, evidence tags, and derived fields labelled. |
| `POST` | `/projects/{project_id}/views` | Record a project view for the authenticated user (or accepted anonymous view policy). |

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

## 10. Pagination, Limits, and Rate Controls

- List endpoints use bounded `limit` and cursor or offset pagination defined
  with the endpoint in its phase (`POST /search` accepts `limit` 1–50, default
  10).
- Request body sizes, string lengths, comparison set sizes, and query lengths
  are bounded by Pydantic validators (for example profile limits and search
  limits above).
- Sensitive endpoints (auth and search now; AI generation later) are rate
  limited using `rate_limit_counters` and return HTTP 429 (`RATE_LIMITED`) with
  retry guidance.

## 11. Response Data Rules

- Source facts, heuristic estimates, and AI-generated content use distinct
  fields/objects so the frontend never has to guess their origin.
- Source responses include `source`, external identifier, source URL, and
  `retrieved_at`.
- AI-generated outputs never contain external URLs; they reference stored
  evidence IDs. The backend returns resolved evidence metadata only from stored
  records.
- Rankings expose component contributions used by deterministic explanation
  generation.
