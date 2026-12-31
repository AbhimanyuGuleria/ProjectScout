# API Design

**Status:** All 11 roadmap phases are implemented. The versioned API covers
system probes, authentication/sessions, taxonomy, profiles, hybrid search,
project detail and views, saved projects, comparison matrices with an optional
grounded AI summary seam, deterministic gap reports and roadmaps, the workspace
dashboard, and owner-scoped job polling. Connector fetch/search, enrichment,
and embedding ingestion remain CLI/worker surfaces rather than HTTP routes.
Implemented request/response schemas are published at `/openapi.json` (29
paths) and `/docs`; the browser consumes them through same-origin `/api/v1/*`
rewrites.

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

- Every authenticated mutation (including `POST /auth/logout`,
  `PUT /me/profile`, `PUT /me/skills`, `PUT /me/domains`, `POST /search`,
  project view/save actions, comparisons and summaries, and report/roadmap
  create/delete actions) requires an `X-CSRF-Token` header that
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

Token delivery is a server-side adapter seam. `AUTH_DEV_LOG_TOKENS=true`
(local development only; rejected in production) emits a structured
`auth.dev_token_issued` log event with the raw token, type, email, and expiry
so local flows can be completed. Otherwise `EMAIL_PROVIDER=smtp` configures
`SmtpTokenDelivery` (STARTTLS-capable `smtplib` in a worker thread) using
`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`,
`SMTP_FROM_EMAIL`, `SMTP_USE_TLS`, and `APP_PUBLIC_URL`; unit tests cover the
adapter with mocked transports, while live SMTP delivery is not exercised
automatically. Disabled delivery (`EMAIL_PROVIDER=noop`) discards tokens
(`NoopTokenDelivery`). Integration tests inject a capturing adapter. Login and
profile features do not depend on delivery.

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

## 6. Search Endpoints

All endpoints here require an authenticated session. `POST /search/discover`
queues live source discovery; `POST /search` runs ranked search over stored
projects; `GET /search/{query_id}` replays an owned search.

### `POST /api/v1/search/discover`

Requires an authenticated session plus the CSRF header and allowed `Origin`.
Queues live source search jobs for the caller before ranked search runs. The
frontend calls this, polls the returned jobs through `GET /api/v1/jobs/{job_id}`,
then calls `POST /api/v1/search`.

Request body (`extra="forbid"`):

```json
{"query": "medical image classification", "limit": 8}
```

- `query`: trimmed string, 2–300 characters.
- `limit`: integer 1–20, default 8 (per source).

Response (`202`, `DiscoveryResponse`):

```json
{
  "query": "medical image classification",
  "jobs": [
    {"id": "…", "source": "github", "job_type": "github_search", "status": "queued"},
    {"id": "…", "source": "arxiv", "job_type": "arxiv_search", "status": "queued"},
    {"id": "…", "source": "huggingface", "job_type": "huggingface_search", "status": "queued"}
  ]
}
```

Each job is owned by the authenticated user, has priority 10, and uses an
hourly idempotency key per source/query/limit so repeated clicks in the same
hour reuse the queued job. When the worker finishes a source job it enriches
and embeds the newly ingested projects (best-effort; details recorded in the
job `result.enrichment` / `result.embeddings`). Rate limit: same per-user
`search` bucket as `POST /search`.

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
  `explanation`, plain-language `match_reasons` (why this project matches the
  student), and `project` (source facts, sources with `retrieved_at`, derived
  tags, and heuristic enrichment kept distinct).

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

## 7. Project Detail, Saved Projects, Comparisons, and Grounded AI (Phase 6)

All endpoints below require an authenticated session and return `404 NOT_FOUND`
when a project or owned resource does not exist. Mutations also require the
CSRF header and allowed `Origin`.

### `GET /api/v1/projects/{project_id}`

Returns `ProjectDetailRead`: `project` (the same separated source facts,
provenance links with `retrieved_at`, derived tags, and heuristic enrichment
shape used in search results), `is_saved`, `saved_at`, `view_count`,
`last_viewed_at` (scoped to the current user), and `evidence_ids` containing
the project UUID plus stored source UUIDs. Unknown projects return `404`.

### `POST /api/v1/projects/{project_id}/views`

Records a view for the authenticated user and returns HTTP `201` with
`{id, project_id, viewed_at}`. Unknown projects return `404`. Rate limited per
user (`PROJECT_VIEW_RATE_LIMIT_REQUESTS=120` per
`PROJECT_VIEW_RATE_LIMIT_WINDOW_SECONDS=60`).

### `POST /api/v1/projects/{project_id}/improve`

Requests optional grounded AI suggestions for an owned/stored project
("Improve this project"). Returns `{project_id, content: {overview,
suggested_features, improvements, suggested_technologies}, provider, model,
generated_at}`. The prompt includes only stored project fields (title,
description, tags, sources metadata) with no user PII; output is validated
strictly (no URL keys/text, bounded lengths) and any provider/URL failure
returns `502 AI_INVALID_OUTPUT`. When AI is disabled returns `503 AI_DISABLED`
with a friendly message before consuming the summary rate limit. Rate limit:
`SUMMARY_RATE_LIMIT_REQUESTS` per `SUMMARY_RATE_LIMIT_WINDOW_SECONDS`.

### `GET /api/v1/ai/status`

Requires authentication. Returns `{available, provider, model, message}`.
`available` is `false` when `AI_PROVIDER=disabled` (or provider config is
incomplete), so the UI can hide AI buttons and show the friendly `message`
rather than a raw error.

### Saved projects

| Method | Path | Behavior |
| --- | --- | --- |
| `GET` | `/api/v1/saved-projects` | Owner-scoped list newest first: `{items: [{project_id, created_at, project}], total}`. |
| `POST` | `/api/v1/saved-projects` | Body `{"project_id": "uuid"}` (`extra="forbid"`); returns HTTP `201` with `SavedProjectRead`. Saving is idempotent; unknown projects return `404`. |
| `DELETE` | `/api/v1/saved-projects/{project_id}` | Idempotently removes the saved project and returns HTTP `204`. |

### Comparisons

| Method | Path | Behavior |
| --- | --- | --- |
| `GET` | `/api/v1/comparisons` | Owner-scoped list newest first: `{items: [{id, title, project_ids, project_titles, summary_status, created_at, updated_at}], total}`. |
| `POST` | `/api/v1/comparisons` | Body `{"project_ids": ["uuid", ...], "title": "optional"}`: 2–4 unique project UUIDs, `title` trimmed to max 160 chars (blank becomes `null`), unknown keys rejected. Returns HTTP `201` with `ComparisonDetailRead`. Rate limited per user (`COMPARISON_RATE_LIMIT_REQUESTS=30` per 60 s). Unknown project IDs return `422 VALIDATION_ERROR` with `details[0].location = ["body", "project_ids"]`. |
| `GET` | `/api/v1/comparisons/{comparison_id}` | Reads an owned comparison (`404` for other users). |
| `DELETE` | `/api/v1/comparisons/{comparison_id}` | Deletes an owned comparison and returns HTTP `204`. |
| `POST` | `/api/v1/comparisons/{comparison_id}/summary` | Requests the optional grounded AI narrative for an owned comparison. |

A comparison detail contains `id`, `title`, ordered `projects`, a `matrix` of
rows labelled `source_fact`, `derived_tag`, or `heuristic_estimate` (cells
carry `display`, `items`, `missing`, and optional `confidence`), an `evidence`
registry (`id`, `kind`, `project_id`, `label`, optional `source`/`source_url`/
`retrieved_at`), a `summary` block, and timestamps. Deterministic matrices work
without any AI provider.

`POST /comparisons/{comparison_id}/summary` returns `503 AI_DISABLED` when
`AI_PROVIDER=disabled` (the default) before consuming the summary rate limit;
the deterministic matrix remains readable. When a provider is configured the
request is rate limited per user (`SUMMARY_RATE_LIMIT_REQUESTS=10` per
`SUMMARY_RATE_LIMIT_WINDOW_SECONDS=3600`), sends only stored project/evidence
context wrapped as untrusted data, and strictly validates the returned JSON:
no URL/link keys or URL text, bounded prose/list lengths, project IDs and
evidence IDs must belong to this comparison. Stable AI errors are
`AI_PROVIDER_TIMEOUT` (`504`), `AI_PROVIDER_UNAVAILABLE` (`503`), and
`AI_INVALID_OUTPUT` (`502`). A failed attempt is recorded as
`summary.status="failed"` with error metadata; a completed attempt is stored
with provider/model/prompt/schema versions and evidence references.

## 8. Gap Analysis Reports and Roadmaps (Phase 7)

These endpoints are deterministic and owner-scoped; no AI provider is required.
They require an authenticated session and CSRF/origin checks on mutations.

### Analysis reports (`/api/v1/analysis-reports`)

| Method | Path | Behavior |
| --- | --- | --- |
| `GET` | `/api/v1/analysis-reports` | Owner-scoped list newest first with report type, status, fit score, and matched/missing/uncertain counts. |
| `POST` | `/api/v1/analysis-reports` | Body `{"project_id": "uuid", "report_type": "fit"|"gap"|"combined", "include_ai_narrative": false}` (`report_type` defaults to `combined`, `extra="forbid"`). Returns HTTP `201`. Unknown projects return `404`. |
| `GET` | `/api/v1/analysis-reports/{report_id}` | Reads an owned report with content, evidence references, and deterministic provider metadata (`deterministic` / `rule-engine-v1`); `404` otherwise. |
| `DELETE` | `/api/v1/analysis-reports/{report_id}` | Deletes an owned report and returns HTTP `204`. |

Report content classifies project requirements as `matched`, `missing`, or
`uncertain` with rationales and evidence IDs, never assuming unlisted skills.
If `include_ai_narrative=true`, deterministic analysis still completes and the
content marks `ai_status="unavailable"` with an explanatory error; no AI call
is made by this endpoint.

### Roadmaps (`/api/v1/roadmaps`)

| Method | Path | Behavior |
| --- | --- | --- |
| `GET` | `/api/v1/roadmaps` | Owner-scoped list newest first with project title, status, estimated hours, and milestone count. |
| `POST` | `/api/v1/roadmaps` | Body `{"project_id": "uuid", "weekly_hours": 1..80?, "target_duration": DurationBucket?, "include_ai_narrative": false}` (`extra="forbid"`; booleans rejected for `weekly_hours`). Falls back to the saved profile's weekly hours (or 10) and duration. Returns HTTP `201`. Unknown projects return `404`. |
| `GET` | `/api/v1/roadmaps/{roadmap_id}` | Reads an owned roadmap with heuristic milestones, evidence references, and deterministic metadata; `404` otherwise. |
| `DELETE` | `/api/v1/roadmaps/{roadmap_id}` | Deletes an owned roadmap and returns HTTP `204`. |

Roadmap content is an ordered five-milestone plan across `prerequisites`,
`foundation`, `implementation`, `validation`, and `wrap_up`, with missing
skills addressed first, heuristic hours/weeks labelled as estimates,
validation checkpoints, evidence gaps, and no external course links. If
`include_ai_narrative=true`, the same explicit `ai_status="unavailable"`
marker is returned.

## 9. Workspace Dashboard and Job Polling (Phase 8)

### `GET /api/v1/me/dashboard`

Requires authentication. Returns live owner-scoped data:

```json
{
  "counts": {
    "saved_projects": 0,
    "comparisons": 0,
    "analysis_reports": 0,
    "roadmaps": 0,
    "searches": 0,
    "project_views": 0
  },
  "recent_searches": [
    {"id": "…", "query_text": "…", "embedding_model": "…", "created_at": "…"}
  ],
  "recent_views": [
    {"project_id": "…", "project_title": "…", "viewed_at": "…"}
  ]
}
```

`recent_searches` and `recent_views` each contain at most the five most recent
items for the authenticated user.

### `GET /api/v1/jobs/{job_id}`

Requires authentication. Returns job metadata (`id`, `job_type`, `status`,
`payload`, `priority`, `attempts`, `max_attempts`, `idempotency_key`,
timestamps/lease fields, `result`, and error fields) only when the job's
`user_id` belongs to the current user. Jobs owned by another user, system jobs
with no owner, and unknown IDs return `404 NOT_FOUND`. Discovery jobs created by
`POST /search/discover` are owned by the caller and polled here; operators can
also enqueue jobs with the CLI/worker surface described below.

## 10. Implemented Rate Limits (Phases 2, 5, and 6)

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
| `POST /search`, `POST /search/discover` | authenticated user (shared `search` bucket) | `SEARCH_RATE_LIMIT_REQUESTS=30` per `SEARCH_RATE_LIMIT_WINDOW_SECONDS=60` |
| `POST /projects/{id}/views` | authenticated user | `PROJECT_VIEW_RATE_LIMIT_REQUESTS=120` per `PROJECT_VIEW_RATE_LIMIT_WINDOW_SECONDS=60` |
| `POST /comparisons` | authenticated user | `COMPARISON_RATE_LIMIT_REQUESTS=30` per `COMPARISON_RATE_LIMIT_WINDOW_SECONDS=60` |
| `POST /comparisons/{id}/summary` | authenticated user (after AI-enabled check) | `SUMMARY_RATE_LIMIT_REQUESTS=10` per `SUMMARY_RATE_LIMIT_WINDOW_SECONDS=3600` |

Per-user buckets use `scope:user:<digest>` keys (`project_view`, `comparison`,
`comparison_summary`, `search`). Reports and roadmaps currently have no
dedicated rate limit; their inputs are bounded and deterministic.

Identifiers are SHA-256-hashed into bucket keys. Counters are incremented and
committed before returning HTTP 429 so blocked attempts remain limited.
`RATE_LIMIT_ENABLED=false` disables checks (intended for tests/local tuning,
not production). The client IP is the TCP peer address unless
`TRUSTED_PROXY_HOPS` (0–5) is configured, in which case the corresponding
entry from `X-Forwarded-For` is used when it parses as an IP address.

## 11. Connector, Enrichment, and Embedding CLI / Worker Surface

The student UI triggers live source search through `POST /search/discover` and
worker jobs. The CLI commands below remain for operators, local debugging, and
one-command catalog pre-fill. All commands print JSON to stdout and return a
non-zero exit code on failure.

```text
python -m app.cli prefill [--query QUERY ...] [--limit N]

python -m app.cli fetch github OWNER REPO
python -m app.cli fetch arxiv ID [ID ...]
python -m app.cli fetch huggingface {model,dataset,space} REPO_ID

python -m app.cli search github QUERY [--limit N]
python -m app.cli search arxiv QUERY [--limit N]
python -m app.cli search huggingface QUERY [--resource {model,dataset,space}] [--limit N]

python -m app.cli enqueue JOB_TYPE [--payload JSON_OBJECT]
    [--idempotency-key KEY] [--priority N] [--max-attempts N]

python -m app.cli enrich [--project UUID ...] [--limit N] [--force]
python -m app.cli embed [--project UUID ...] [--limit N] [--force]
```

- **Fetch/search behavior:** each command validates its inputs, uses the
  PostgreSQL payload cache when enabled, consumes the source's rate-limit bucket
  on a cache miss, calls only the source's allowlisted HTTPS API host, parses
  and validates the response, and upserts normalized records into
  `projects`/`project_sources` without modifying enrichment fields.
- **Deduplication:** upserts merge by normalized source URL or high-similarity
  normalized title across sources (`SequenceMatcher >= 0.92` on titles of at
  least 8 characters, or exact normalized match of at least 4 characters). A
  merged source is attached as a new `project_sources` row without overwriting
  stored project facts; results report `created: false`.
- **Pre-fill (`prefill`):** runs GitHub/arXiv/Hugging Face model+dataset
  searches for the given queries (defaults: `machine learning`,
  `computer vision`, `web application`, `data science`; default limit 5),
  catches per-call errors, then runs enrichment and embedding backfill for the
  ingested project IDs. Prints a JSON summary; exits non-zero only if every
  source errored and nothing was ingested.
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
- **Enrichment (`enrich`):** runs deterministic rule-based enrichment/tagging
  (`rule-v1`) for selected projects or up to `--limit` projects (default 100),
  skipping already-enriched records unless `--force` is set; prints a JSON
  summary. Derived technologies/domains/categories keep provenance separate from
  source facts.
- **Worker job types:** `github_fetch`, `github_search`, `arxiv_fetch`,
  `arxiv_search`, `huggingface_fetch`, and `huggingface_search` (Phase 4),
  `embed_project` (`{project_id, force?}`) and `embedding_backfill`
  (`{project_ids?, limit?, force?}`) (Phase 5), plus `enrich_project`
  (`{project_id, force?}`) and `enrichment_backfill`
  (`{project_ids?, limit?, force?}`) (Phase 8). Payload contracts are listed in
  [architecture.md](architecture.md#6-background-processing). The worker stores
  the same outcome/error JSON in the job result/error fields; `EmbeddingError`
  maps to a worker failure preserving code, message, and retry classification.
- **Job polling:** authenticated `GET /jobs/{job_id}` exposes owner-scoped job
  status/result metadata (see section 9). Jobs enqueued from the CLI have no
  owning user and therefore return `404` through this endpoint.

## 12. API Boundaries and Deferred Surfaces

All planned MVP HTTP routes from the original design are implemented; there are
no placeholder or design-target routes left in the API surface. Remaining
operational boundaries are deliberate:

- Live discovery is exposed through `POST /search/discover` plus the worker;
  lower-level connector fetch/search/enqueue commands remain CLI-only.
- Gap reports and roadmaps are synchronous deterministic computations; they are
  not job-backed, and `include_ai_narrative` currently reports
  `ai_status="unavailable"` rather than calling a provider.
- The optional grounded AI seam is wired into comparison summaries and project
  improvement suggestions, with `AI_PROVIDER=disabled` as the default returning
  `503 AI_DISABLED` while `GET /ai/status` reports availability.
- Retention cleanup remains future work; cross-source/fuzzy deduplication is
  implemented in connector upserts.

## 13. Pagination, Limits, and Rate Controls

- List endpoints use bounded `limit` and cursor or offset pagination defined
  with the endpoint in its phase (`POST /search` accepts `limit` 1–50, default
  10).
- Request body sizes, string lengths, comparison set sizes, and query lengths
  are bounded by Pydantic validators (for example profile limits and search
  limits above).
- Sensitive endpoints (auth, search, project views, comparison creation, and
  AI summary generation) are rate limited using `rate_limit_counters` and
  return HTTP 429 (`RATE_LIMITED`) with retry guidance.

## 14. Response Data Rules

- Source facts, heuristic estimates, and AI-generated content use distinct
  fields/objects so the frontend never has to guess their origin.
- Source responses include `source`, external identifier, source URL, and
  `retrieved_at`.
- AI-generated outputs never contain external URLs; they reference stored
  evidence IDs. The backend returns resolved evidence metadata only from stored
  records.
- Rankings expose component contributions used by deterministic explanation
  generation.
