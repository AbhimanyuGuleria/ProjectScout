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

## Final Verification Snapshot

- **Backend Ruff format/lint:** `118 files already formatted`; `All checks passed!`
- **Backend strict `mypy app`:** `Success: no issues found in 73 source files`
- **Backend unit + eval tests:** **`243 passed`**
- **Backend PostgreSQL integration tests:** **`68 passed`**
- **Total backend tests:** **`311 passed`**, `0 failed`
- **Frontend ESLint & TypeScript:** Passed (`0` errors)
- **Frontend Vitest unit tests:** **`66 passed`** (`4` files)
- **Frontend production build:** **`16/16` routes built**
- **Live local stack:** `http://localhost:3000` + `http://127.0.0.1:8000` (`29` OpenAPI paths, PostgreSQL 16 + `pgvector 0.6.2`)
- **Frontend live check:** landing page served `11 / 11 shipped` and updated
  Phase 1–11 status after rebuilding/restarting the production server.

Additional spot checks performed in this verification pass:

- Fixed the keyword-only degradation integration test to simulate a missing
  `sentence_transformers` module deterministically instead of assuming the
  optional runtime is absent from the host.
- Tightened `GET /api/v1/jobs/{job_id}` to return only jobs owned by the
  authenticated user (`404` for other users and system jobs with no owner);
  added an integration regression test and `user_id` support in `enqueue_job`.
- Removed stale “5 / 11 shipped / Phase 6 ahead” landing and workspace copy;
  the UI now reports all 11 phases live and lists the implemented Phase 6–11
  capabilities.

## Honest Environment Caveats

- Docker CLI is not installed on this local machine, so `docker compose up
  --build` and `frontend/Dockerfile` / `backend/Dockerfile` builds remain to be
  executed on a Docker-capable host or CI runner.
- The local backend venv has the optional `sentence-transformers` / `torch`
  runtime installed and a real CPU benchmark of `BAAI/bge-small-en-v1.5` is
  recorded in [live-eval-report.md](live-eval-report.md). The slim Compose image
  does not include that runtime by default; without it, searches degrade
  truthfully to `keyword_only` (`EMBEDDING_UNAVAILABLE`) and embedding jobs fail
  with stable `EMBEDDING_*` codes. Automated tests use the deterministic
  `hashing` provider and explicitly simulate the missing-runtime path.
- `AI_PROVIDER` defaults to `disabled` (HTTP `503 AI_DISABLED`); grounding,
  schema-validation, URL-rejection, and prompt-injection tests ran against
  deterministic stubs. No live Ollama/OpenAI-compatible/Gemini call is claimed.
- The SMTP delivery adapter is implemented and unit-tested with mocked
  transports; live SMTP delivery was not exercised here. Local development can
  use the dev-log token mode, which is refused in production.
- Connector behavior is verified with committed offline fixtures/mocked HTTP
  transports; live source endpoints are not exercised by CI. The local catalog
  benchmark report describes a separate 23-record live catalog evaluation.
- Phase 9’s golden-query fixture is synthetic and offline; human-judged
  relevance evaluation against real ingested source records is recommended
  before tuning ranking weights.
- Browser axe-core QA was run for the Phase 3 screens; later UI additions were
  verified by lint, typecheck, unit tests, and production build, not a new
  in-repo browser E2E/axe pass.
- Cross-source/fuzzy deduplication, retention cleanup, public HTTP/UI connector
  ingestion surfaces, and automated browser E2E/accessibility suites remain
  future work.

## Grounded Intelligence & Planning

- Deterministic comparison matrices separate source facts, derived tags, and
  heuristic estimates; optional AI narratives require strict schema validation
  and stored evidence IDs.
- Gap analysis classifies project requirements as `matched`, `missing`, or
  `uncertain` without assuming unlisted student skills.
- Five-phase learning roadmaps address missing skills first, label all
  hour/week ranges as heuristic estimates, include validation checkpoints, and
  generate zero external course URLs.
