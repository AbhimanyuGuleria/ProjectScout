# Security Model

**Status:** Phase 1 foundation controls, Phase 2 authentication, session,
CSRF, profile-isolation, and rate-limit controls, and Phase 3 frontend API
client/auth UI controls are implemented and tested. Controls for later features
(connectors, AI, deployment hardening) remain planned and are marked
accordingly.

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
| Secret hygiene | `.env` and local env files are gitignored; only `.env.example` placeholders/local defaults are committed. No source/AI API keys exist yet. Frontend uses only server-side `BACKEND_URL`. |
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
| CSRF | Every authenticated mutation (`POST /auth/logout`, `PUT /me/profile`, `PUT /me/skills`, `PUT /me/domains`) requires `X-CSRF-Token` equal to the `projectscout_csrf` cookie **and** whose SHA-256 hash matches `auth_sessions.csrf_token_hash` for the active session. Comparisons use `secrets.compare_digest`. Failures return 403 `FORBIDDEN`. |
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

## 5. Input, API, and Database Security

- Pydantic models validate request bodies, query parameters, path parameters,
  and (later) AI output. Request models use `extra="forbid"`, bounded lengths,
  bounded collections, and numeric ranges. Auth endpoints are upload-free JSON.
- SQLAlchemy uses parameter binding; no user input is concatenated into SQL.
  Dynamic sort/filter fields will come from allowlists.
- Pagination and search query lengths will be bounded; comparisons have a
  maximum project count.
- Rate limits apply to auth now, and will extend to search, AI, and expensive
  write endpoints; HTTP 429 includes retry guidance.
- Database constraints enforce uniqueness, foreign keys, allowed enum-like
  values, ranges, and HTTP(S) URL schemes. Schema changes run through reviewed
  Alembic migrations; the application never creates tables at startup.
- Production should run migrations with a controlled privileged release step,
  then run API/worker with a least-privilege application role (no superuser).
  Enabling `vector` and creating indexes requires appropriate privileges at
  migration time.

## 6. Outbound and AI Security (Later Phases, Planned)

- **Connectors:** call only allowlisted public API hosts over HTTPS with
  timeouts, bounded retries, caching, and credential handling per source. Never
  fetch arbitrary user-supplied URLs (SSRF protection). No scraping or CAPTCHA
  bypass.
- **Source URLs:** only `http`/`https` URLs from connector responses are stored;
  the UI renders them with safe attributes (`rel="noopener noreferrer nofollow"`).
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

## 7. Frontend Security (Implemented in Phase 3; Headers Planned)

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
  - External links are rendered with safe `rel` attributes when introduced;
    there are no external project links yet because no catalog exists.
- **Planned for the deployment phase:**
  - Security headers at the edge (CSP, `X-Content-Type-Options`,
    `Referrer-Policy`, frame restrictions, HSTS on HTTPS).
  - External links open with `noopener noreferrer`; source domain is visible.

## 8. Operations and Supply Chain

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

## 9. Incident and Vulnerability Handling

- Do not open public issues containing secrets or exploitable details; use the
  repository host's private security advisory channel for the maintainers.
- If a credential leaks, revoke/rotate it immediately, review logs, and remove it
  from history where applicable. If a reset or verification token leaks, use
  password reset (revokes sessions) and reissue tokens as appropriate.
- Security-relevant failures (auth bypass, CSRF bypass, cross-user data access,
  URL fabrication reaching the UI, prompt-injection success, secret exposure)
  are release blockers with regression tests.

## 10. Remaining Feature Gaps

Phase 3 still has no connectors, project catalog data, search, AI provider
calls, or email delivery, and production security headers are not yet set at
the edge. Controls for those features must be implemented and tested in their
respective phases before those features ship.
