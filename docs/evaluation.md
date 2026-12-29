# Evaluation Approach

**Status:** Strategy baseline. Phase 1 establishes static checks, unit tests,
integration tests for PostgreSQL/pgvector, and a CI skeleton. Retrieval, ranking,
connector, and AI evaluations are built in Phases 4–9.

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
| Backend unit | Config parsing, middleware/request IDs, error envelopes, readiness states, ranking math, RRF, explanation templates, schema validators, URL rejection, disabled-provider behavior | Runs on every PR without a database. |
| Backend integration | PostgreSQL + pgvector extension, migrations, constraint/index behavior, pgvector cosine query, full-text retrieval, repository/service flows | Runs on every PR with `pgvector/pgvector:pg16` service. |
| Connector fixtures | Parse recorded/synthetic source payloads for GitHub, arXiv, and Hugging Face; rate-limit/backoff handling; normalization; provenance and `retrieved_at`; deduplication | Offline; fixture files are committed. Optional live smoke tests are non-gating. |
| API/contract | Auth, validation, error codes, pagination, ownership checks, CSRF/cookie behavior | Integration/contract tests with isolated database state. |
| Frontend | ESLint, TypeScript, production build, component/unit tests, accessibility checks, end-to-end critical journeys | Every PR once frontend tests exist. |
| End-to-end | Register/login, build profile, search, inspect evidence, save, compare, generate roadmap | Seeded dedicated test DB and stub AI provider; no production data. |
| Evaluation harness | Retrieval/ranking metrics, AI grounding checks, prompt-injection fixtures | Scheduled and before releases; reports archived in docs. |
| Infrastructure | Compose config validation, Docker image build, health/readiness probes, migration run | CI and deployment checks. |

## 3. Phase 1 Verification Scope

Phase 1 runs:

- Backend: `ruff check`, `ruff format --check`, `mypy app`, pytest unit tests,
  pytest integration tests when `TEST_DATABASE_URL` is set, and `check-db` CLI.
- Frontend: `npm run lint`, `npm run typecheck` (`next typegen && tsc --noEmit`),
  `npm run build`.
- Live local integration: FastAPI and built Next.js server against local
  PostgreSQL 16 + pgvector; `/api/v1/health` and `/api/v1/ready` verified
  directly and through the Next.js `/api/v1` proxy; browser rendering verified
  with a headless browser.
- CI workflow: backend checks with a pgvector service container, frontend
  checks, and `docker compose config --quiet`.

Recorded Phase 1 results and environment limitations are in
[progress.md](progress.md).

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
- Component tests for loading, empty, error, degraded, and ready states.
- Accessibility checks (keyboard navigation, focus, labels, contrast).
- Browser verification of live readiness through the same-origin proxy.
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
