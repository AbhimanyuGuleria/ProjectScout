# Security Model

**Status:** Phase 1 foundation controls, Phase 2 authentication, session,
CSRF, profile-isolation, and rate-limit controls, Phase 3 frontend API
client/auth UI controls, Phase 4 outbound connector/token/source-payload/
worker controls, and Phase 5 local embedding, search authorization/validation/
rate-limit, and safe source-link rendering controls are implemented and tested.
Controls for later features (AI, deployment hardening, project detail/catalog
pages, saved projects/comparisons) remain planned and are marked accordingly.

## 1. Security Principles

- Least privilege for processes, database roles, and API tokens.
- Secrets stay in server-side environment/secret stores; never in git, logs,
  frontend bundles, or error responses.
- Treat all external source text as untrusted input.
- Validate at boundaries with strict schemas; fail closed for auth and AI-only
  actions.
- Keep security behavior testable and documented.

## 2. Implemented Foundation Controls (Phase 1)

| Control | Implementation |
| --- | --- |
| Secret hygiene | `.env` and local env files are gitignored; only `.env.example` placeholders/local defaults are committed. Optional source tokens (`GITHUB_TOKEN`, `HUGGINGFACE_TOKEN`) exist only as server-side placeholders/settings; no AI API keys exist yet. Frontend uses only server-side `BACKEND_URL`. |
| Proxy boundary | Browser calls same-origin `/api/v1/*`; Next.js rewrites to FastAPI. Backend origin is not exposed via `NEXT_PUBLIC_*`. |
| Configuration validation | `DATABASE_URL` must be PostgreSQL; CORS origins and log levels are validated. `BACKEND_URL` must be an absolute HTTP(S) base URL without credentials/path/query/hash. |
| CORS | Explicit origin allowlist, credentials enabled, explicit method/header allowlist (`Content-Type`, `Authorization`, `X-Request-ID`, `X-CSRF-Token`). Same-origin proxy is the primary browser path. |
| Request IDs | Incoming `X-Request-ID` validated against a strict pattern, otherwise replaced; returned in responses and error bodies. |
| Error sanitization | Central handlers return a generic message for unhandled exceptions; validation errors include location, message, and type but omit raw input values; no stack traces or secrets in responses. |
| Logging | Structured request logs contain request metadata and exception type only; no request bodies, passwords, or session tokens. |
| Container user | Backend `Dockerfile` creates and runs as a non-root `projectscout` user. |
| Readiness disclosure | `/ready` returns only stable states/extension version, never connection strings or raw database errors. |
| Dependency hygiene | Backend `uv.lock` and frontend `package-lock.json` pin dependency trees; CI runs lint, types, tests, and builds. |

## 3. Implemented Authentication and Session Security (Phase 2)

| Control | Implementation |
| --- | --- |
| Password storage | Argon2id through `argon2-cffi` (`PasswordHasher` defaults `time_cost=3`, `memory_cost=65536` KiB, `parallelism=4`) with a unique random salt per password. Password hashes are never returned by the API or logged. |
| Password policy | New passwords (register, password-reset confirm) must be 12–128 characters and not whitespace-only. Login accepts legacy passwords up to 128 characters without re-applying the new minimum. |
| Timing and rehash | Unknown-account logins verify against a precomputed dummy Argon2id hash; wrong password, unknown email, and disabled account all return the same 401 response. Successful logins rehash when Argon2 parameters are outdated. |
| Session model | Server-side `auth_sessions` rows. Raw session tokens are 256-bit URL-safe random values; only their SHA-256 hashes are stored. No JWTs, no session tokens in JSON or browser storage. |
| Session expiry | Idle TTL defaults to 7 days and slides on authenticated requests (`expires_at = min(now + idle, absolute_expires_at)`); absolute TTL defaults to 30 days and never moves. Configuration rejects `SESSION_IDLE_TTL_SECONDS > SESSION_ABSOLUTE_TTL_SECONDS`. Expired, revoked, or disabled-user sessions return 401. |
| Revocation | Logout sets `revoked_at` and clears cookies. Password reset revokes all active sessions and all other pending reset tokens for the user. A disabled user (`status != active`) cannot log in or use existing sessions. |
| Cookies | `projectscout_session` is `HttpOnly`, `SameSite=Lax`, `Path=/`, host-only, with `Max-Age` equal to the absolute session TTL. `projectscout_csrf` carries the CSRF companion token (JS-readable, `SameSite=Lax`, same path/lifetime). Both set `Secure` when `COOKIE_SECURE=true` (the default). `COOKIE_SECURE=false` is rejected when `APP_ENV=production`. |
| CSRF | Every authenticated mutation (`POST /auth/logout`, `PUT /me/profile`, `PUT /me/skills`, `PUT /me/domains`, and Phase 5 `POST /search`) requires `X-CSRF-Token` equal to the `projectscout_csrf` cookie **and** whose SHA-256 hash matches `auth_sessions.csrf_token_hash` for the active session. Comparisons use `secrets.compare_digest`. Failures return 403 `FORBIDDEN`. |
| Origin checks | Auth endpoints (`register`, `login`, `verify-email`, password-reset request/confirm) and all CSRF-protected mutations reject an `Origin` not in `CORS_ORIGINS` (or equal to the request's own origin) and reject `Sec-Fetch-Site: cross-site` with 403. Production deployments must list the public frontend origin in `CORS_ORIGINS`. |
| One-time tokens | Verification and reset tokens are 256-bit URL-safe random values stored only as SHA-256 hashes in `auth_tokens` with a type, expiry (defaults 24 h / 1 h), and `consumed_at`. Consumption uses `SELECT ... FOR UPDATE`; tokens are single-use, type-checked, expiry-checked, and unknown/expired/used tokens return the same `INVALID_TOKEN` 400 response. Verifying an email consumes other pending verification tokens; confirming a reset consumes other pending reset tokens. Raw tokens are never returned in JSON. |
| Anti-enumeration | Registration always returns the same 202 message and hashes the password before attempting the insert, whether or not the email already exists. Password-reset requests always return the same 202 message. Login failures are uniform. Duplicate registration emits no token and does not reveal existence. |
| Rate limiting | Fixed-window counters in `rate_limit_counters` (PostgreSQL) for register, login (IP + account), verify-email, password reset request (IP + account), and reset confirm. Identifiers (IP, normalized email) are SHA-256-hashed in bucket keys. Increments commit even when a request is blocked; 429 responses include `Retry-After` and `details.retry_after_seconds`. |
| Client IP trust | `TRUSTED_PROXY_HOPS` defaults to `0`, ignoring `X-Forwarded-For` so clients cannot spoof rate-limit buckets. When set (0–5), the entry corresponding to the configured number of trusted proxies is used only if it parses as an IP address; otherwise the TCP peer address is used. |
| Dev token logging guard | `AUTH_DEV_LOG_TOKENS` defaults to `false` (no-op delivery). When explicitly enabled outside production, `LoggingTokenDelivery` logs raw verification/reset tokens for local development. `APP_ENV=production` with `AUTH_DEV_LOG_TOKENS=true` fails configuration validation. |
| Ownership | Profile, skill, and domain queries and replacements always filter by the authenticated `user_id`; requests cannot read or mutate another user's rows. Integration tests cover cross-user isolation. |
| Database guardrails | Lowercase-email check on `users`; HTTP(S)-only `project_sources.source_url`; constrained enum-like values, numeric ranges, confidence/score bounds, and positive rank/position checks; composite primary keys enforce unique per-user records. |

## 4. Phase 2 Security Limitations and Follow-ups

- **No email provider yet.** `NoopTokenDelivery` is the production default, so
  verification and password-reset tokens are not delivered to users until an
  email adapter is added. `AUTH_DEV_LOG_TOKENS` prints them only in non-production
  environments and is refused in production. Login and profile use do not
  require email verification in Phase 2.
- **No account management extras.** There is no account deletion endpoint, MFA,
  breached-password-list check, CAPTCHA, "log out all devices" UI, or email
  change flow yet. Password reset revokes all sessions.
- **No background retention cleanup.** Expired sessions/tokens and old
  rate-limit counter rows remain in the database until a cleanup job is added;
  expiry/consumption is always enforced at access time.
- **Fixed windows.** Counter windows are fixed (not sliding), so bursts at a
  window boundary are possible; limits are per-process-independent because they
  live in PostgreSQL. `RATE_LIMIT_ENABLED=false` is a test/development escape
  hatch and must not be used in production.
- **Trusted proxy configuration.** `TRUSTED_PROXY_HOPS` must match the real
  reverse-proxy topology. Leaving it at `0` behind a proxy limits all clients to
  one shared IP bucket; setting it too high lets clients spoof forwarded
  entries.
- **Frontend CSRF/security headers.** Phase 3 adds the auth UI, API client CSRF
  handling, `HttpOnly` session cookie handling, generic auth responses, and
  safe redirects. Edge security headers (CSP, `X-Content-Type-Options`,
  `Referrer-Policy`, frame restrictions, HSTS on HTTPS) remain deployment-phase
  work (Phase 10).
- **Container runtime.** Compose/Docker execution (including the `migrate`
  service) has not been run on the verification machine because Docker is
  absent; see [progress.md](progress.md).

## 5. Source Connector and Worker Security (Phase 4)

| Control | Implementation |
| --- | --- |
| Outbound host restriction / SSRF | `ConnectorHttpClient` only issues HTTPS `GET` requests to an allowlist: `api.github.com` (GitHub), `export.arxiv.org` (arXiv), and `huggingface.co` (Hugging Face). User input selects validated repository/paper/resource identifiers and search text; it cannot supply arbitrary URLs. Request URLs are re-validated for scheme, host, credentials, allowed ports, and length. |
| Redirects | Redirects are never followed (`follow_redirects=False`); any `3xx` response raises `CONNECTOR_REDIRECT_BLOCKED`. |
| Timeouts and bounded retries | Requests use explicit configured timeouts and a bounded retry count (`CONNECTOR_HTTP_MAX_RETRIES`) with capped exponential backoff. Only timeouts, transport errors, retryable `5xx` statuses, and rate-limit responses are retried. Retry-After and rate-limit reset waits are parsed and bounded by the configured cap. |
| Response size | Declared `Content-Length` is checked before reading, and the downloaded body size is checked against `CONNECTOR_HTTP_MAX_RESPONSE_BYTES`; oversized responses raise `CONNECTOR_RESPONSE_TOO_LARGE` and are not parsed, cached, or ingested. (Enforcement is currently post-read, not streamed.) |
| Source tokens | Optional `GITHUB_TOKEN` and `HUGGINGFACE_TOKEN` are `SecretStr` settings, trimmed and treated as unset when blank, sent only as server-side bearer headers to the matching source, and never exposed to the frontend, serialized into CLI/worker results, written to cache params/payloads, or stored in `attribution`/`raw_payload`. |
| Untrusted source content | JSON/XML responses are parsed and strictly validated into bounded normalized records: required text, length limits, typed timestamps, non-negative counts, valid enum/resource identifiers, JSON-serializable attribution/raw payloads, and HTTP(S) source URLs (with source-specific host allowlists where defined). Malformed payloads fail with stable `CONNECTOR_*` codes and are neither cached nor ingested. |
| Provenance and URL policy | Stored `source_url` values must be HTTP(S) URLs without credentials or disallowed ports and are validated per connector; GitHub source URLs are restricted to `github.com`/`www.github.com`, arXiv URLs to `arxiv.org`/`www.arxiv.org`, and Hugging Face URLs are constructed deterministically after repository ID validation. Attribution, raw payload, and payload fetch time (`retrieved_at`) are retained. |
| Cache and source rate limits | Raw source payloads are cached in PostgreSQL keyed by connector/resource/canonical parameter hash (never tokens); expired rows are ignored and malformed cached payloads are evicted and refetched. Per-source fixed-window counters in `rate_limit_counters` use `connector:<source>` buckets and are checked before outbound requests on cache misses. |
| Ingestion isolation | Upserts take a per-source-identity PostgreSQL advisory transaction lock, store/update only source-fact and provenance fields, and never overwrite heuristic enrichment fields. Duplicate records within a batch and across retries deduplicate on `(source, external_id)`. |
| Worker isolation | Workers claim with `FOR UPDATE SKIP LOCKED`, enforce bounded leases, recover expired leases safely, re-queue only retryable failures with bounded backoff, cap stored error code/message lengths, and require matching `locked_by` ownership to complete or fail a job. |
| Errors and logs | Connector/worker CLI errors serialize stable codes/messages and optional `retry_after_seconds`, not raw source bodies or tokens. Worker structured logs contain job metadata/status/error codes, not payloads or credentials. |

Phase 4 security limitations: live source API smoke tests were not run; tokens
are not validated or rotated automatically and GitHub App authentication is not
implemented; response-size enforcement happens after the body is read; CLI and
worker surfaces are operational/backend-only without end-user authentication or
public HTTP endpoints; no retention cleanup runs yet; deduplication is exact
per-source identity (no cross-source fuzzy matching). See
[progress.md](progress.md) for verification and limits.

## 6. Search, Embedding, and Ranking Security (Phase 5)

| Control | Implementation |
| --- | --- |
| Authorization and CSRF | Both `POST /api/v1/search` and `GET /api/v1/search/{query_id}` require an active authenticated session. `POST /search` is a mutation and requires the CSRF header and allowed origin. `GET /search/{query_id}` filters by `user_id = authenticated user`; other users' query IDs return 404 `NOT_FOUND` (not 403) so existence is not confirmed. |
| Input validation | `SearchRequest` uses `extra="forbid"`; query is trimmed to 2–300 characters; `limit` is an integer 1–50 (booleans rejected); `domain_ids` ≤ 20 and `technology_ids` ≤ 50 with duplicates rejected; filter UUIDs are validated against taxonomy tables and unknown IDs return 422 `VALIDATION_ERROR` with field-level details. |
| SQL safety | All filter conditions, vector parameters (query embedding), full-text queries, and fetch/order clauses use SQLAlchemy bound parameters; no request text is concatenated into SQL. Dynamic ordering is fixed in code (final score, RRF score, project UUID). |
| Search rate limiting | `POST /search` consumes a per-user fixed-window bucket in `rate_limit_counters` keyed `search:user:<SHA-256 user digest>` (default 30 requests / 60 seconds). Blocked requests return 429 `RATE_LIMITED` with `Retry-After` and `details.retry_after_seconds`. `RATE_LIMIT_ENABLED=false` is tests/local-only. |
| Owner-scoped persistence | `search_queries` stores the authenticated owner, trimmed query text, normalized filters, and embedding model key; `search_results` stores rank/score/contributions/explanation. Reads always join through the owner-scoped query and replay stored score snapshots rather than re-scoring for another user. |
| Local embeddings | Embeddings are generated locally from stored project text; query and project text is not sent to any external inference API. The default BGE provider may download model weights from Hugging Face Hub on first load (server-side), then performs inference locally. `EMBEDDING_PROVIDER=hashing` is deterministic offline-only and refused when `APP_ENV=production`. |
| Failure handling | Embedding failures are converted to `EmbeddingError` with stable codes and bounded messages; retrieval degrades to keyword-only with an honest `degraded_reason` rather than failing open or fabricating semantic scores. Worker embedding failures preserve only code/message/retryable fields. |
| Untrusted text and links | Project titles/summaries are rendered as escaped React text. External source links are rendered only from stored `source_url` values after client-side `new URL` validation requiring `http:`/`https:`, with `target="_blank"` and `rel="noopener noreferrer nofollow"`. Attribution payload display is limited to primitive/string-array values; nested raw payloads are not rendered. |

Phase 5 security limitations: real BGE weights download/inference and local
model-cache handling were not exercised because the optional ML runtime is
absent; no search-results retention cleanup exists yet; real-browser QA/axe was
not rerun on `/workspace/search`; search quality is not a security boundary and
needs the evaluation work in [evaluation.md](evaluation.md).

## 7. Input, API, and Database Security

- Pydantic models validate request bodies, query parameters, path parameters,
  and (later) AI output. Request models use `extra="forbid"`, bounded lengths,
  bounded collections, and numeric ranges. Auth endpoints are upload-free JSON.
- SQLAlchemy uses parameter binding; no user input is concatenated into SQL.
  Dynamic sort/filter fields will come from allowlists.
- Query text, collection counts, and pagination limits are bounded (Phase 5
  search limits above; comparisons will have a maximum project count).
- Rate limits apply to auth and search now, and will extend to AI and expensive
  write endpoints; HTTP 429 includes retry guidance.
- Database constraints enforce uniqueness, foreign keys, allowed enum-like
  values, ranges, and HTTP(S) URL schemes. Schema changes run through reviewed
  Alembic migrations; the application never creates tables at startup.
- Production should run migrations with a controlled privileged release step,
  then run API/worker with a least-privilege application role (no superuser).
  Enabling `vector` and creating indexes requires appropriate privileges at
  migration time.

## 8. AI and Future Outbound Security (Planned)

- **Future outbound calls:** connector calls implemented in Phase 4 are
  restricted to allowlisted HTTPS source hosts with no redirects, timeouts,
  bounded retries, caching, and server-side credential handling. Any future
  outbound integration must follow the same pattern and never fetch arbitrary
  user-supplied URLs (SSRF protection). No scraping or CAPTCHA bypass.
- **Source URLs:** only `http`/`https` URLs from connector responses are stored;
  the Phase 5 search UI renders stored source links with `http(s)` validation,
  `rel="noopener noreferrer nofollow"`, and the source label/external ID shown
  alongside the URL. Later project/catalog screens must use the same rules.
- **Prompt injection:** source text is untrusted data. Prompts delimit excerpts,
  restrict output to strict schemas, disable tools/browsing, and reject URL
  fields. Regression fixtures include adversarial source text.
- **Output handling:** AI output is validated before storage/display; evidence
  IDs are verified against stored records; invalid output is rejected or
  retried within a small bound. The UI never renders unvalidated HTML from
  models.
- **Provider data minimization:** only context needed for the task is sent.
  Ollama is the local default; hosted providers (OpenAI-compatible, Gemini) are
  opt-in and configured server-side. Secrets are never included in prompts or
  logs.
- **Vector/search data:** embeddings are derived from public project text, not
  user secrets. User query text is stored only as needed for history and
  personalization.

## 9. Frontend Security (Phase 3; Search Added in Phase 5; Headers Planned)

- **Implemented in Phase 3:**
  - The API client (`frontend/src/lib/api.ts`) calls only same-origin
    `/api/v1/*` with `credentials: "include"`; backend origin and secrets stay
    server-side (`BACKEND_URL` is never `NEXT_PUBLIC_`).
  - The client reads the JS-readable `projectscout_csrf` cookie and sends it as
    `X-CSRF-Token` on authenticated mutations; the `HttpOnly`
    `projectscout_session` cookie is never readable by JavaScript, and no auth
    token is stored in `localStorage`/`sessionStorage`.
  - `AuthProvider` bootstraps from `GET /api/v1/auth/session` and clears state
    on 401/session-expired events; workspace route guards are UX-only and the
    backend remains the authority for every request.
  - React escapes rendered content by default; no `dangerouslySetInnerHTML` is
    used. Auth screens do not log credentials, use generic server responses for
    registration/reset, validate and display only generic token errors, and
    sanitize `next` redirect targets to same-origin paths.
  - External links are rendered with safe `rel` attributes
    (`noopener noreferrer nofollow`) and new-tab behavior. Phase 5 search
    result cards render only stored project source URLs after `http(s)`
    validation; unsafe schemes or invalid URLs are shown as plain text, never
    clickable. Search API 401 responses also dispatch the session-expired event.
- **Planned for the deployment phase:**
  - Security headers at the edge (CSP, `X-Content-Type-Options`,
    `Referrer-Policy`, frame restrictions, HSTS on HTTPS).
  - External links open with `noopener noreferrer`; source domain is visible.

## 10. Operations and Supply Chain

- Production secrets come from the hosting platform's secret manager; different
  credentials per environment; rotation supported.
- `APP_ENV=production` disables debug, uses JSON logs, and is enforced against
  `AUTH_DEV_LOG_TOKENS=true` and `COOKIE_SECURE=false`. Pair production with TLS
  termination at the platform/proxy.
- Health endpoints are intentionally unauthenticated but reveal no sensitive
  data. Restrict management/metrics endpoints separately if added.
- CI uses least-privilege `permissions: contents: read`; dependencies are pinned
  via lockfiles. Periodic dependency and container scanning are recommended
  before deployment.
- Backups and point-in-time recovery are configured on managed PostgreSQL before
  production use; restoration is tested, not assumed.
- Log retention limits exposure of request metadata and PII. Auth events log
  user IDs and reason codes; raw tokens appear only through the explicit
  non-production `LoggingTokenDelivery`.

## 11. Incident and Vulnerability Handling

- Do not open public issues containing secrets or exploitable details; use the
  repository host's private security advisory channel for the maintainers.
- If a credential leaks, revoke/rotate it immediately, review logs, and remove it
  from history where applicable. If a reset or verification token leaks, use
  password reset (revokes sessions) and reissue tokens as appropriate.
- Security-relevant failures (auth bypass, CSRF bypass, cross-user data access,
  URL fabrication reaching the UI, prompt-injection success, secret exposure)
  are release blockers with regression tests.

## 12. Remaining Feature Gaps

Phase 5 provides authenticated search API/UI over stored projects, local
embeddings, and deterministic ranking, but there are still no project detail
pages, saved projects/comparisons, AI provider calls, email delivery, job
polling endpoints, retention cleanup, or edge security headers. Controls for
those features must be implemented and tested in their respective phases
before those features ship.
