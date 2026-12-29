# Security Model

**Status:** Phase 1 controls are implemented; later-phase controls are planned.
Items marked “planned” are requirements for the phase that introduces the
feature, not current behavior.

## 1. Security Principles

- Least privilege for processes, database roles, and API tokens.
- Secrets stay in server-side environment/secret stores; never in git, logs,
  frontend bundles, or error responses.
- Treat all external source text as untrusted input.
- Validate at boundaries with strict schemas; fail closed for auth and AI-only
  actions.
- Keep security behavior testable and documented.

## 2. Implemented in Phase 1

| Control | Implementation |
| --- | --- |
| Secret hygiene | `.env` and local env files are gitignored; only `.env.example` placeholders are committed. No API keys exist in Phase 1. Frontend uses only server-side `BACKEND_URL`. |
| Proxy boundary | Browser calls same-origin `/api/v1/*`; Next.js rewrites to FastAPI. Backend origin is not exposed via `NEXT_PUBLIC_*`. |
| Configuration validation | `DATABASE_URL` must be PostgreSQL; URL credentials in frontend config are rejected. CORS origins and log levels are validated. `BACKEND_URL` must be an absolute HTTP(S) base URL without credentials/path/query/hash. |
| CORS | Explicit origin allowlist, credentials enabled, explicit method/header allowlist. Same-origin proxy is the primary browser path. |
| Request IDs | Incoming `X-Request-ID` validated against a strict pattern, otherwise replaced; returned in responses and error bodies. |
| Error sanitization | Central handlers return a generic message for unhandled exceptions; validation errors omit raw inputs; no stack traces or secrets in responses. |
| Logging | Structured logs include request metadata and exception type only; no request bodies, tokens, or passwords. |
| Container user | Backend `Dockerfile` creates and runs as a non-root `projectscout` user. |
| Readiness disclosure | `/ready` returns only stable states/extension version, never connection strings or raw database errors. |
| Dependency hygiene | Backend `uv.lock` and frontend `package-lock.json` pin dependency trees; CI runs lint, types, tests, and builds. |

## 3. Authentication and Session Security (Phase 2, planned)

- **Passwords:** memory-hard hashing (Argon2id preferred) with unique salts;
  never reversible encryption, never logged, never returned. Enforce sensible
  minimum length and breached-password checks where feasible.
- **Sessions:** random high-entropy session identifiers stored hashed
  server-side in `auth_sessions`; configurable idle/absolute expiry; rotation on
  privilege changes; revocation on logout and password reset.
- **Cookies:** session cookie set with `HttpOnly`, `Secure`, and
  `SameSite=Lax`; scoped path; no session tokens in `localStorage` or response
  JSON.
- **CSRF:** state-changing requests authenticated by cookies require a CSRF
  token (for example double-submit or synchronizer token, using the
  `X-CSRF-Token` header already allowed by CORS) and strict origin checks.
- **Email/reset tokens:** random, single-use, expiring, stored hashed in
  `auth_tokens`; reset request responses do not reveal whether an email exists.
- **Enumeration and brute force:** generic login/reset errors, per-account and
  per-IP rate limits using `rate_limit_counters`, and audit-friendly logs without
  credentials.
- **Authorization:** every user-owned resource query filters by authenticated
  user ID; ownership is checked on reads and writes. Deny by default for admin
  or internal operations.

## 4. Input, API, and Database Security

- Pydantic models validate request bodies, query parameters, path parameters,
  and AI output. Bounded lengths, collections, numeric ranges, and upload-free
  JSON APIs reduce abuse surface.
- SQLAlchemy uses parameter binding; no user input is concatenated into SQL.
  Dynamic sort/filter fields come from allowlists.
- Pagination and search query lengths are bounded; comparisons have a maximum
  project count.
- Rate limits apply to auth, search, AI, and expensive write endpoints; HTTP 429
  includes retry guidance.
- Database constraints enforce uniqueness, foreign keys, and allowed enum-like
  values. The application connects with a least-privilege role (no superuser in
  production).
- Database migrations run as a controlled release step, not automatically on
  every request.

## 5. Outbound and AI Security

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

## 6. Frontend Security (Phases 3+, planned unless noted)

- Same-origin API calls only; no backend secrets in browser bundles. Phase 1
  already enforces server-only `BACKEND_URL`.
- React escaping by default; avoid `dangerouslySetInnerHTML` for source or AI
  content. If rich rendering is ever required, sanitize server-side first.
- Security headers at the edge (CSP, `X-Content-Type-Options`,
  `Referrer-Policy`, frame restrictions, HSTS on HTTPS) in the deployment phase.
- Auth screens never log credentials or expose whether an email is registered.
- External links open with `noopener noreferrer`; source domain is visible.

## 7. Operations and Supply Chain

- Production secrets come from the hosting platform's secret manager; different
  credentials per environment; rotation supported.
- `APP_ENV=production` disables debug, uses JSON logs, and should be paired with
  TLS termination at the platform/proxy.
- Health endpoints are intentionally unauthenticated but reveal no sensitive
  data. Restrict management/metrics endpoints separately if added.
- CI uses least-privilege `permissions: contents: read`; dependencies are pinned
  via lockfiles. Periodic dependency and container scanning are recommended
  before deployment.
- Backups and point-in-time recovery are configured on managed PostgreSQL before
  production use; restoration is tested, not assumed.
- Log retention limits exposure of request metadata and PII.

## 8. Incident and Vulnerability Handling

- Do not open public issues containing secrets or exploitable details; use the
  repository host's private security advisory channel for the maintainers.
- If a credential leaks, revoke/rotate it immediately, review logs, and remove it
  from history where applicable.
- Security-relevant failures (auth bypass, URL fabrication reaching the UI,
  prompt-injection success, secret exposure) are release blockers with regression
  tests.

## 9. Phase 1 Gaps

Phase 1 intentionally has no authentication, user data, connectors, or AI
provider calls. Controls for those features must be implemented and tested in
their respective phases before those features ship.
