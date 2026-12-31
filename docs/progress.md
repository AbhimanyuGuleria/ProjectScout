# ProjectScout Progress and Verification (Phases 1–11 Complete)

**Date:** 2026-12-30
**Status:** All 11 roadmap phases are implemented and documented. Backend,
frontend, evaluation, deployment configs, and portfolio case study are present
locally and verified with the checks below.

## Phase Summary

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Environment & foundation (`a05f53c`) | Complete |
| 2 | Backend foundation: 30 tables, auth, CSRF, rate limits, profiles, taxonomy (`eecabde`) | Complete |
| 3 | Frontend foundation: design system, orbit, auth UI, workspace, profile builder (`cfbf55f`) | Complete |
| 4 | Source connectors (GitHub, arXiv, Hugging Face), caching, provenance, worker | Complete |
| 5 | Embeddings, hybrid pgvector + FTS RRF retrieval, 10-component ranker, Search UI | Complete |
| 6 | Project detail, views, saved projects, comparison matrix, grounded AI summary seam | Complete |
| 7 | Deterministic gap analysis reports and 5-phase evidence-grounded roadmaps | Complete |
| 8 | Live workspace dashboard (`GET /api/v1/me/dashboard`), Activity Hub, complete nav, enrichment CLI/worker | Complete |
| 9 | Golden-query evaluation suite, adversarial prompt-injection tests, full regression | Complete |
| 10 | `frontend/Dockerfile`, Compose AI/rate-limit env passthrough, production & security checklist | Complete |
| 11 | Portfolio engineering case study ([case-study.md](case-study.md)) and live local catalog benchmark ([live-eval-report.md](live-eval-report.md)) | Complete |

## Final Verification Snapshot (after gap-fix pass)

- **Backend Ruff lint:** `All checks passed!`
- **Backend strict `mypy app`:** `Success: no issues found in 74 source files`
- **Backend unit + eval tests:** **`244 passed`**
- **Backend PostgreSQL integration tests:** **`75 passed`**
- **Total backend tests:** **`319 passed`**, `0 failed`
- **Frontend ESLint & TypeScript:** Passed (`0` errors)
- **Frontend Vitest unit tests:** **`88 passed`** (`6` files)
- **Frontend production build:** **`16` routes built**
- **Phase 11 snapshot (historical):** `311` backend tests, `66` Vitest tests,
  `29` OpenAPI paths; landing/workspace copy was later moved to plain language
  with internal phase/status wording removed.

Changes verified in the gap-fix pass:

- `POST /api/v1/search/discover` queues owner-scoped GitHub/arXiv/Hugging Face
  search jobs; the worker enriches and embeds new projects; students poll
  `GET /api/v1/jobs/{job_id}` and then run ranked `POST /api/v1/search`. The
  flow is covered by `tests/integration/test_live_discovery.py`.
- One-command catalog pre-fill: `python -m app.cli prefill`, covered by an
  integration test.
- Natural-language search box with editable chips and optional refine filters,
  backed by `lib/nl-search.ts` and `lib/discovery.ts` with Vitest coverage.
- `GET /api/v1/ai/status` and `POST /api/v1/projects/{id}/improve`; the UI hides
  AI actions when disabled. Covered by `tests/integration/test_ai_features.py`.
- Production startup refuses `EMAIL_PROVIDER=noop`/missing `SMTP_HOST`; unit
  tests in `tests/unit/test_config.py` cover the guard.
- Cross-source/fuzzy deduplication merges matching URLs/titles without
  overwriting stored facts, covered by an integration test.
- Student-facing UI copy, error pages, route metadata, and landing anchors were
  passed in plain language; internal phase/status panels, query IDs, embedding
  model names, and jargon were removed from student screens.
- Fixed the keyword-only degradation integration test to simulate a missing
  `sentence_transformers` module deterministically instead of assuming the
  optional runtime is absent from the host.
- Tightened `GET /api/v1/jobs/{job_id}` to return only jobs owned by the
  authenticated user (`404` for other users and system jobs with no owner).

## Honest Environment Caveats

- Docker CLI is not installed on this local machine, so `docker compose up
  --build` and `frontend/Dockerfile` / `backend/Dockerfile` builds remain to be
  executed on a Docker-capable host or CI runner.
- The optional `sentence-transformers` runtime is declared as the `embeddings`
  extra (`pip install -e ".[embeddings]"` or Compose build arg
  `INSTALL_EMBEDDINGS=true`). The slim Compose image and default `uv sync` do
  not include it; without it, searches still work with keyword ranking
  (`retrieval.mode="keyword_only"`, internal `EMBEDDING_UNAVAILABLE`) and
  embedding jobs fail with stable `EMBEDDING_*` codes. Student-facing screens
  never show those codes or model names. Automated tests use the deterministic
  `hashing` provider and explicitly simulate the missing-runtime path. A real
  CPU benchmark of `BAAI/bge-small-en-v1.5` is recorded in
  [live-eval-report.md](live-eval-report.md).
- `AI_PROVIDER` defaults to `disabled` (UI hides AI actions; HTTP
  `503 AI_DISABLED`); grounding, schema-validation, URL-rejection, and
  prompt-injection tests ran against deterministic stubs. No live
  Ollama/OpenAI-compatible/Gemini call is claimed.
- The SMTP delivery adapter is implemented and unit-tested with mocked
  transports; live SMTP delivery was not exercised here. Local development can
  use the dev-log token mode, which is refused in production; production startup
  fails fast unless `EMAIL_PROVIDER=smtp` and `SMTP_HOST` are configured.
- Connector behavior is verified with committed offline fixtures/mocked HTTP
  transports; live source endpoints are not exercised by CI. The local catalog
  benchmark report describes a separate 23-record live catalog evaluation. The
  live-discovery integration test uses fake connectors and the `prefill` CLI
  test mocks connectors, so no test depends on outbound network access.
- Phase 9’s golden-query fixture is synthetic and offline; human-judged
  relevance evaluation against real ingested source records is recommended
  before tuning ranking weights.
- Browser axe-core QA was run for the Phase 3 screens; later UI additions were
  verified by lint, typecheck, unit tests, and production build, not a new
  in-repo browser E2E/axe pass.
- Later gap-fix work added live discovery (`POST /api/v1/search/discover` +
  owner-scoped job polling + worker enrichment/embedding), the natural-language
  search box, the `prefill` CLI, project improvement AI suggestions with
  `GET /api/v1/ai/status` gating, a production SMTP startup guard, the
  `embeddings` extra/`INSTALL_EMBEDDINGS` Docker build arg, and cross-source/
  fuzzy deduplication in connector upserts. Retention cleanup and automated
  in-repo browser E2E/accessibility suites remain future work.

## Grounded Intelligence & Planning

- Deterministic comparison matrices separate source facts, derived tags, and
  heuristic estimates; optional AI narratives require strict schema validation
  and stored evidence IDs.
- Gap analysis classifies project requirements as `matched`, `missing`, or
  `uncertain` without assuming unlisted student skills.
- Five-phase learning roadmaps address missing skills first, label all
  hour/week ranges as heuristic estimates, include validation checkpoints, and
  generate zero external course URLs.
