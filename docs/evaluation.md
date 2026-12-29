# Evaluation Approach

**Status:** Strategy baseline. Phase 1 established static checks, unit tests,
integration tests for PostgreSQL/pgvector, and a CI skeleton. Phase 2 added
migration round-trip/model-parity tests and database-backed integration coverage
for auth, sessions, CSRF/origin checks, rate limiting, profiles, taxonomy
seeding, and the CLI. Phase 3 adds ESLint, strict TypeScript, production build,
50 Vitest unit tests for the API client/validation/profile logic, and external
browser QA in desktop and mobile Chrome with axe-core accessibility scans.
Retrieval, ranking, connector, and AI evaluations are built in Phases 4–9.

## 1. Evaluation Goals

1. Prove that features work across unit, integration, and browser/proxy paths.
2. Measure retrieval and ranking quality with judged queries instead of
   intuition.
3. Verify that every displayed source link comes from stored source records and
   that AI output is schema-valid and evidence-grounded.
4. Keep CI deterministic and offline-safe (no live GitHub/arXiv/Hugging Face or
   LLM calls required).
5. Track latency, errors, and cost indicators without inventing metrics before
   measurements exist.

## 2. Test Layers

| Layer | Scope | Gate |
| --- | --- | --- |
| Backend unit | Config parsing and production guards, middleware/request IDs, error envelopes, readiness states, Argon2id/token/cookie helpers, request schemas, origin/client-IP dependencies, token delivery adapters, seed-data consistency; later: ranking math, RRF, explanation templates, URL rejection, disabled-provider behavior | Runs on every PR without a database. |
| Backend integration | PostgreSQL + pgvector extension, migration upgrade/downgrade/model-parity, constraint/index behavior, generated full-text search and pgvector queries, auth/session/verification/reset flows, CSRF/origin enforcement, rate limits, profile/skills/domains isolation, taxonomy APIs and idempotent seeding, CLI JSON output; later: connectors/retrieval/report flows | Runs on every PR with `pgvector/pgvector:pg16` service. |
| Connector fixtures | Parse recorded/synthetic source payloads for GitHub, arXiv, and Hugging Face; rate-limit/backoff handling; normalization; provenance and `retrieved_at`; deduplication | Offline; fixture files are committed. Optional live smoke tests are non-gating. |
| API/contract | Auth, validation, error codes, pagination, ownership checks, CSRF/cookie behavior (auth/profile covered in Phase 2; later resources added with their endpoints) | Integration/contract tests with isolated database state. |
| Frontend | ESLint, strict TypeScript, production build, 50 Vitest unit tests for the API client, validation, and profile logic, plus external desktop/mobile Chrome QA with axe-core scans. |
| End-to-end | Register/login, verify/reset (with email adapter test double), build profile, search, inspect evidence, save, compare, generate roadmap | Seeded dedicated test DB and stub AI/email adapters; no production data. |
| Evaluation harness | Retrieval/ranking metrics, AI grounding checks, prompt-injection fixtures | Scheduled and before releases; reports archived in docs. |
| Infrastructure | Compose config validation, Docker image build, health/readiness probes, migration run | CI and deployment checks (Compose runtime not yet executed locally; see progress). |

## 3. Verification Scope Through Phase 3

### Backend gates

- `ruff check .`, `ruff format --check .`, `mypy app` (strict), and
  `pytest tests/unit -q` without a database.
- `pytest tests/integration -q` with `TEST_DATABASE_URL` pointing at PostgreSQL
  16 + pgvector. The session fixture applies migrations and seeds taxonomy;
  migration round-trip tests create and drop isolated temporary databases.
- `alembic upgrade head`, `alembic check`, `alembic downgrade base`, and
  re-upgrade against a real database; plus `python -m app.cli check-db` and
  `python -m app.cli seed-taxonomy`.
- Deterministic and offline: tests use a low-cost Argon2 hasher for speed, a
  capturing token delivery adapter instead of email, and no external network
  calls.

### Phase 2 coverage summary

- **Schema/migrations:** upgrade → downgrade to base → upgrade on a temporary
  database; `alembic check` parity with ORM metadata; all 30 tables exist with
  `alembic_version`; invalid rows rejected for lowercase email, enums, negative
  counts, extra selections, non-HTTP(S) source URLs; generated `tsvector` full
  text query; pgvector `vector(384)` insert and cosine query.
- **Auth/session:** generic registration 202 and hashed single-use token;
  duplicate registration indistinguishable and no token issued; login with
  unverified email, hardened cookie flags, hashed session/CSRF storage; generic
  login failures; rehash on outdated hash; logout revocation and cookie
  clearing; verify-email single use/expiry/wrong type and cross-token
  invalidation; password-reset request generic/rotation/weak-password/reuse and
  session revocation; sliding idle and fixed absolute session expiry; disabled
  user rejection; unauthenticated access rejection.
- **CSRF and origin:** all authenticated mutations require a token matching the
  cookie and session; mismatched/forged/missing tokens rejected; untrusted
  `Origin` and `Sec-Fetch-Site: cross-site` rejected; CORS preflight allows
  `X-CSRF-Token` only for configured origins.
- **Rate limits:** per-account login limit, per-account isolation, register IP
  limit with persisted counters and `Retry-After`, password-reset per-account
  limit, verify-email IP limit applied before token validation, disable switch,
  trusted proxy hop resolution.
- **Profiles:** default empty overview; full/partial updates and explicit null
  clearing; branch-change specialization auto-clear; unknown/mismatched
  references rejected with no partial writes; branch removal rules; skills and
  domains replacement, validation, ordering, clearing, and cross-user
  isolation.
- **Taxonomy/seed/CLI:** canonical counts and ordering from public endpoints;
  branches endpoint parity; seed idempotency preserving all term IDs and
  profile references; seed restoring modified names and missing mappings; CLI
  `check-db` and `seed-taxonomy` JSON output.

Exact counts, commands, timings, and environment notes are recorded in
[progress.md](progress.md). The current CI workflow runs the same backend gates
against a `pgvector/pgvector:pg16` service container, plus frontend static
checks (ESLint, TypeScript, Vitest unit tests, production build) and
`docker compose config --quiet`.

### Phase 3 frontend coverage summary

- **Static gates:** ESLint (`next/core-web-vitals` + TypeScript + React Hooks
  rules), `next typegen && tsc --noEmit`, and the Next.js 16.5.3 production
  build (11 static routes, cache components and partial prefetching enabled).
- **Vitest unit tests (50):** API client URL/method/CSRF/error-envelope/
  session-expired behavior, form and password validation helpers, and profile
  draft/dirty/completeness logic.
- **External browser QA (desktop 1440×1000 and mobile 390×844 with touch):**
  landing orbit and live status, anonymous route guards with safe `next`
  targets, registration generic panel, login and cookie flags, profile basics/
  skills/domains saves, dirty tracking and Reset, reload persistence, overview
  completeness, email verification and password reset with dev-logged tokens
  (including single-use replay rejection and new-password login), 404 and
  remaining auth pages, mobile bottom navigation, sign-out revocation, plus
  axe-core scans with **0 violations** across 12 page states. Artifacts live
  outside the repository and are not committed.

## 4. Retrieval and Ranking Evaluation (Phase 5, expanded in Phase 9)

### Dataset construction

- Define a set of realistic student queries spanning branches, domains, and
  constraints (difficulty, duration, hardware, project type).
- Retrieve candidate projects from the real connectors. Human-review relevance
  judgments (for example 0–3 graded relevance) for each query-project pair.
- Store judgments and query definitions in versioned fixture files with notes
  on how they were created. Never fabricate relevance labels or results.
- Keep a held-out subset that is not used for weight tuning.

### Metrics

- **Retrieval:** Recall@k, Precision@k, Mean Reciprocal Rank (MRR), and
  nDCG@k for semantic-only, keyword-only, RRF, and final ranked lists.
- **Constraint behavior:** correctness of hard filter application and handling
  of missing preferences/evidence.
- **Stability:** deterministic ranking snapshot tests for fixed inputs; score
  contribution sums check against final scores.
- **Latency:** p50/p95 retrieval and ranking time at realistic catalog sizes.

### Comparisons

Compare at least:

1. keyword-only baseline,
2. semantic-only baseline,
3. RRF fusion before weighted ranking,
4. full weighted ranker.

Weight changes must be justified by held-out evaluation and recorded in the
methodology notes.

## 5. AI Grounding and Reliability Evaluation (Phases 6–9)

- **Schema validity:** percentage of generations passing strict Pydantic
  validation on the first attempt or within the bounded retry limit; release gate
  is 100% on the regression suite.
- **Evidence validity:** every referenced evidence ID exists and belongs to the
  context; no URL-like fields or links appear in AI output; target is 100% on
  regression fixtures.
- **Grounding/faithfulness:** rubric-based human review of sampled outputs
  checking whether claims are supported by cited records and whether facts,
  estimates, and suggestions are labelled correctly. LLM-as-judge may assist
  triage but is not the sole evidence.
- **Prompt injection resistance:** adversarial fixtures embedded in source text
  must not cause URL output, instruction leakage, or out-of-schema responses.
- **Disabled/degraded behavior:** AI-only endpoints return 503 when disabled;
  deterministic features still pass end-to-end tests.
- **Operational metrics:** latency, error rate, and (for hosted providers)
  token usage/cost per request type.

## 6. Connector Evaluation

- Fixture tests for normal, empty, malformed, rate-limited (`429`), and
  server-error responses from each source.
- Verify every normalized item retains source name, external ID, source URL,
  and `retrieved_at`, and that invalid/non-HTTP(S) URLs are rejected.
- Deduplication precision/recall on a labeled sample of overlapping records.
- Respectful API behavior: timeouts, bounded retries, caching, and no scraping or
  CAPTCHA bypass.

## 7. Frontend and UX Evaluation

- Static gates: lint, strict TypeScript, production build.
- Component tests for loading, empty, error, degraded, and ready states, plus
  planned auth/profile flows (Phase 3+).
- Accessibility checks (keyboard navigation, focus, labels, contrast).
- Browser verification of live readiness and auth/profile journeys through the
  same-origin proxy once browser flows exist.
- UI honesty checks: no dead buttons, no fabricated results, and all derived/AI
  content visibly labelled.

## 8. Reporting and Release Gates

Before a release that adds search or AI features:

- All unit, integration, and contract tests pass.
- Connector fixture and provenance tests pass.
- Ranking snapshots and held-out retrieval thresholds agreed in Phase 9 are met.
- AI regression suite has 100% schema/evidence validity and passes injection
  checks.
- Evaluation report lists dataset size, configuration, metrics, failures, and
  limitations. Reports never present unmeasured numbers.
