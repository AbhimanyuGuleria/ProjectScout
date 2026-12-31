# Evaluation Approach

**Status:** All 11 roadmap phases are implemented. Verification now combines
static checks, backend unit tests, PostgreSQL 16 + pgvector integration tests,
offline connector fixtures, the Phase 9 golden-query fixture, adversarial AI
grounding/URL-injection tests, an external Phase 3 browser axe-core QA record,
and frontend lint/typecheck/Vitest/production-build gates.

Current gate totals: **244 backend unit tests + 75 PostgreSQL integration
tests = 319 backend tests**; **88 Vitest unit tests across 6 files**; Ruff
lint, strict mypy (`74` source files), frontend ESLint/strict TypeScript, and a
**16-route** Next.js production build all pass. Integration tests use the
deterministic hashing embedding provider, mocked connector HTTP transports,
mocked SMTP transports, and stub AI providers; live source/LLM/SMTP calls are
not part of CI. Coverage includes the live-discovery flow (`POST /search/discover`
→ worker source jobs → enrich/embed → ranked `POST /search`), cross-source
deduplication, the `prefill` CLI, AI status/project-improvement validation, and
production email config guards. A separate real local CPU BGE benchmark on 23
ingested records is recorded in [live-eval-report.md](live-eval-report.md).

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
| Backend unit | Config parsing and production guards, middleware/request IDs, error envelopes, readiness states, Argon2id/token/cookie helpers, request schemas, origin/client-IP dependencies, token delivery (including mocked SMTP), seed-data consistency, connector HTTP/URL safety and parsers, cache hashing/worker helpers, embedding providers/document composition, RRF/ranking math, explanation templates, search schemas, enrichment, comparisons/AI validation, planning, golden-query evaluation | Runs on every PR without a database (243 tests). |
| Backend integration | PostgreSQL + pgvector extension, migration upgrade/downgrade/model-parity, constraint/index behavior, generated full-text search and pgvector queries, auth/session/verification/reset flows, CSRF/origin enforcement, rate limits, profile/skills/domains isolation, taxonomy APIs and idempotent seeding, connector cache/provenance/dedup/errors, job worker claiming/leases/retries, connector CLI JSON output, enrichment/embedding backfill and jobs, hybrid RRF search/filter/validation/ownership/persistence, Phase 6 every project/saved/comparison/AI-summary flow, Phase 7 reports/roadmaps, Phase 8 dashboard and owner-scoped job polling | Runs on every PR with `pgvector/pgvector:pg16` service (68 tests). |
| Connector fixtures | Committed JSON/XML payloads for GitHub repository/search, arXiv feed/empty feed, and Hugging Face model/search; mocked HTTP transports exercise parsing, validation, rate-limit/backoff, provenance/`retrieved_at`, and deduplication without live network calls | Offline; fixture files are committed. Optional live smoke tests are non-gating and not run in CI. |
| API/contract | Auth, validation, error codes, ownership checks, CSRF/cookie behavior, search/project/saved/comparison/summary/report/roadmap/dashboard/job contracts and evidence labels | Integration/contract tests with isolated database state. |
| Frontend | ESLint, strict TypeScript, production build, 88 Vitest unit tests for the API client, validation, profile logic, search/source helpers, natural-language search parsing, and discovery polling, plus external desktop/mobile Chrome QA with axe-core scans for Phase 3 screens (later screens verified by static gates/unit tests/build, browser QA not rerun). | Runs on every PR; browser QA is external and not yet an in-repo gate. |
| End-to-end | Integration journeys cover register/login, verify/reset with capturing delivery, profile, search/replay, project detail/views, save, compare, grounded stub AI summary, reports/roadmaps, dashboard, and job polling | Seeded dedicated test DB and stub AI/capturing delivery adapters; no production data. |
| Evaluation harness | Golden-query retrieval/ranking metrics, AI grounding/URL-rejection checks, prompt-injection fixtures | Runs in unit tests and before releases; reports/results archived in docs. |
| Infrastructure | Compose config validation, Docker image build, health/readiness probes, migration run | CI and deployment checks (Compose runtime not yet executed locally; see progress). |

## 3. Verification Scope Through Phase 11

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
  capturing token delivery adapter instead of email, committed connector
  fixtures with `httpx.MockTransport`, and no external network calls.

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

### Phase 4 connector and worker coverage summary

- **Offline fixtures and parsers:** committed GitHub repository/search JSON,
  arXiv Atom feed/empty feed XML, and Hugging Face model/search JSON are parsed
  through the real connector code; malformed, empty, invalid-ID, disallowed-URL,
  and invalid-timestamp payloads are rejected with stable `CONNECTOR_*` error
  codes.
- **Outbound HTTP safety (unit):** host allowlisting, HTTPS requirement,
  redirect blocking, timeout/network/5xx retry behavior with bounded injected
  sleeps, `429`/`403` rate-limit classification and `Retry-After` handling,
  JSON/XML error classification, oversized declared/actual responses, and URL
  validation.
- **Cache, rate limits, provenance (integration):** cache hit/miss/expiry/
  disabled behavior; malformed cached payload eviction/refetch; per-source
  rate-limit consumption and `CONNECTOR_RATE_LIMITED` retry guidance; source
  facts and `retrieved_at` updates while preserving heuristic enrichment;
  malformed source responses not cached or ingested; arXiv version dedup;
  Hugging Face resource-type separation and token redaction.
- **Jobs and worker (integration):** idempotent enqueue, priority and future
  `run_at`, skip-locked contention, lease expiry recovery/exhaustion, retryable
  `503` retry-then-success, terminal failures, handler payload validation, and
  ownership checks preventing a stale worker from completing/failing a
  reclaimed job.
- **CLI (integration):** JSON success and error envelopes for `enqueue`,
  `fetch` (GitHub/arXiv/Hugging Face), and `search` (GitHub/arXiv/Hugging
  Face), cache reuse, validation failures, and no outbound request for rejected
  input.
- **Live sources:** not contacted. These gates prove deterministic offline
  behavior against fixtures, not current live API schemas.

### Phase 5 retrieval and ranking coverage summary

- **Embeddings (unit/integration):** deterministic document composition and
  truncation, SHA-256 content hashes, 384-dimensional finite L2-normalized
  vectors, invalid-vector/dependency-missing model errors, hashing provider
  determinism, config-key versioning, production rejection of hashing,
  skip-unchanged/content-hash and force re-embed behavior, backfill limits and
  summaries, `embed_project`/`embedding_backfill` worker jobs, and `embed` CLI
  JSON output.
- **Retrieval (unit/integration):** RRF score/rank/tie ordering with `k`,
  SQL hard filters (branch/category/domain/technology/difficulty/duration/
  hardware) applied to both retrievers, hybrid candidate merging, active-model
  isolation, and honest keyword-only degradation when query embedding fails
  (`degraded_reason="EMBEDDING_UNAVAILABLE"`, semantic component
  `missing_evidence`).
- **Ranking (unit/integration):** every component's scored/no-preference/
  missing-evidence paths; partial weight override merging and sum validation;
  active-weight renormalization; final score equals sum of contributions;
  clamped bounds; source-quality/tier/recency math; deterministic explanations;
  keyword query/matched term evidence; deterministic tie ordering.
- **Search API (integration):** authenticated/CSRF/origin enforcement, query
  trim/length and limit bounds, filter duplicate/invalid-ID 422 details,
  persisted `search_queries`/`search_results` with replay via owner-scoped
  `GET /search/{query_id}`, `404` for other users or unknown IDs, and per-user
  `429` rate limits with `Retry-After`.
- **Frontend (unit):** search request/filter draft round-trips, limits,
  validation, filter-chip labels/fallbacks, component ordering/contribution
  normalization, retrieval-mode descriptions, attribution filtering, safe
  `http(s)` link validation, and `api.search.run/get` transport/CSRF/
  session-expiry behavior.
- **Live benchmark note:** a later Phase 11 benchmark on 23 real ingested
  records measured cached `BAAI/bge-small-en-v1.5` CPU latency and top results
  versus hashing ([live-eval-report.md](live-eval-report.md)); the missing-ML
  runtime path is now simulated deterministically in an integration test.
- **Still not measured comprehensively:** human-judged relevance judgments on a
  real ingested catalog, held-out Recall@k/precision/MRR/nDCG tuning,
  catalog-scale latency, and browser E2E/axe checks for the Phase 5–8 UI.

## 4. Retrieval and Ranking Evaluation (Phase 5 contracts + Phase 9 fixture)

Phase 5 implements deterministic contract/unit/integration checks: RRF and
ranking math, component status/renormalization invariants, explanation
templates, hard-filter correctness, degraded-mode behavior, and search
persistence/replay. Phase 9 adds an offline golden-query fixture
(`backend/tests/fixtures/eval/golden_queries.json`, 5 queries / 6 projects)
under `projectscout/hashing-embedding-v1`, with `test_evaluation.py` checking
`keyword_mrr=1.000`, `vector_mrr=1.000`, `rrf_mrr=1.000`, `rrf_ndcg@3=1.000`,
`rrf_recall@3=1.000`, and `rrf_precision@3=0.533`. This is a synthetic
regression baseline, not a human-judged live-catalog evaluation; the dataset
and metric design below remain the template for broader evaluation.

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

## 5. AI Grounding and Reliability Evaluation (Phase 6 seam + Phase 9 tests)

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

Implemented automated evidence: unit/integration tests use deterministic stub
providers for valid summaries, disabled `503 AI_DISABLED`, malformed/URL/
ungrounded-output rejection (`AI_INVALID_OUTPUT`), provider failure mapping,
stored failed status, and strict schema validation; adversarial
prompt-injection and URL-injection fixtures are in `test_comparisons_and_ai.py`
and `test_evaluation.py`. Live Ollama/OpenAI-compatible/Gemini calls and
rubric-based human faithfulness review were not run here and remain pre-launch
checks when AI is enabled.

## 6. Connector Evaluation

Implemented and covered through Phase 4:

- Fixture tests for normal, empty, malformed, rate-limited (`429`/`403`), and
  server-error responses using mocked HTTP transports.
- Normalized records retain source name, external ID, source URL, attribution,
  raw payload, and `retrieved_at`; invalid/non-HTTP(S) URLs and disallowed
  source hosts are rejected.
- Exact per-source deduplication distinguishes Hugging Face resource types and
  merges arXiv version suffixes to the canonical base ID; repeated fetches
  update source facts without touching enrichment fields.
- Respectful API behavior: allowlisted HTTPS hosts, timeouts, bounded retries/
  backoff, PostgreSQL caching, per-source fixed-window limits, and no scraping
  or CAPTCHA bypass.

Not yet measured:

- Deduplication precision/recall on a labeled sample of overlapping real
  records. Cross-source/fuzzy duplicate detection is implemented (normalized URL
  and high-similarity normalized-title merging plus exact per-source identity)
  and covered by deterministic fixtures, but real-world overlap precision/
  recall has not been measured.
- Automated live source smoke checks are non-gating and not run in CI. The
  local catalog benchmark ingested real records through the connectors, but
  validate live API schemas manually in a network-enabled environment before
  relying on them.

## 7. Frontend and UX Evaluation

- Static gates: lint, strict TypeScript, production build.
- Unit coverage (88 tests / 6 files) of API client transport/CSRF/session
  expiry, validation, profile draft/completeness, search/source helpers,
  natural-language search parsing, discovery polling/timeout/partial failure,
  attribution/link safety, and link-rendering rules.
- Accessibility checks (keyboard navigation, focus, labels, contrast) were run
  manually with axe-core on Phase 3 screens; later Phase 5–8 UI additions were
  not rerun through browser QA in this verification pass.
- Browser verification of live readiness and auth/profile journeys was done
  through the same-origin proxy for Phase 3. Phases 5–8 search/project/saved/
  comparison/roadmap/dashboard screens were verified by lint, strict
  TypeScript, unit tests, and production build, plus live HTTP/HTML checks for
  updated landing/workspace copy.
- UI honesty checks: no dead buttons, no fabricated results, and all derived/AI
  content visibly labelled.

## 8. Reporting and Release Gates

Before a release that changes search/ranking or enables AI:

- All unit, integration, and contract tests pass, including the golden-query
  regression fixture and connector fixture/provenance tests.
- Held-out human-judged retrieval thresholds (when available) are met; ranking
  weight changes are justified against held-out data rather than the synthetic
  fixture alone.
- AI regression suite has 100% schema/evidence validity and passes URL/
  prompt-injection checks against the enabled provider; live-provider smoke and
  human faithfulness sampling are completed.
- Evaluation report lists dataset size, configuration, metrics, failures, and
  limitations. Reports never present unmeasured numbers.
