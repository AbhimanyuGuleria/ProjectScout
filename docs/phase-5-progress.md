# Phase 5 Progress and Verification

**Date:** 2026-12-30
**Phase:** 5 — Retrieval and ranking
**Status:** Complete for local embeddings, hybrid retrieval, deterministic
ranking, search API, embedding worker jobs/CLI, search UI, tests, and
documentation. All verification used offline deterministic tests and a local
PostgreSQL 16 + pgvector 0.6.2 instance. Docker Compose, real
`sentence-transformers`/`torch` inference with `BAAI/bge-small-en-v1.5`, and live
source APIs were not exercised in this environment. Phase 5 changes are
uncommitted on top of `cfbf55f`.

Phase 1 is archived in [phase-1-progress.md](phase-1-progress.md) (commit
`a05f53c`), Phase 2 in [phase-2-progress.md](phase-2-progress.md) (commit
`eecabde`), Phase 3 in [phase-3-progress.md](phase-3-progress.md) (commit
`cfbf55f`), and Phase 4 in [phase-4-progress.md](phase-4-progress.md).

## 1. Deliverables Checklist

- [x] **Local embedding pipeline:** `app/services/embeddings.py` composes a
      deterministic project document (title, summary, description, language,
      sorted technologies/domains/categories, truncated by
      `EMBEDDING_MAX_DOCUMENT_CHARS`), hashes its content, and stores one active
      `vector(384)` row per project/config in `project_embeddings`.
      `BAAI/bge-small-en-v1.5` is loaded locally through optional
      `sentence-transformers` (query prefix per BGE guidance); vectors are
      validated as 384 finite values and L2-normalized. Provider/config
      versions distinguish document (`doc-v1`) and query (`query-v1`) formats.
      `embedding_provider=hashing` is a deterministic offline provider accepted
      only when `APP_ENV` is not `production`.
- [x] **Embedding backfill and jobs:**
      `python -m app.cli embed [--project UUID ...] [--limit N] [--force]`
      embeds stored projects and prints a JSON summary. The worker handles
      `embed_project` (`{project_id, force?}`) and `embedding_backfill`
      (`{project_ids?, limit?, force?}`) jobs; `EmbeddingError` maps to
      non-retryable worker failures with code/message preserved. Embedding
      jobs fail clearly with `EMBEDDING_DEPENDENCY_MISSING` when the ML runtime
      is unavailable; no fake vectors are generated.
- [x] **Hybrid retrieval:** `app/services/retrieval.py` runs pgvector cosine
      similarity over the active embedding configuration alongside PostgreSQL
      full-text search (`websearch_to_tsquery` + `ts_rank_cd` over the generated
      `search_vector`) and fuses both ranked lists with Reciprocal Rank Fusion
      (`SEARCH_RRF_K=60`, configurable candidate limits and pool size). Hard
      filters (`branch`, category, domains, technologies, difficulty, duration,
      hardware) are applied in SQL to both candidate sets before fusion.
      Missing query embeddings degrade truthfully to keyword-only retrieval with
      `retrieval.mode="keyword_only"`,
      `retrieval.degraded_reason="EMBEDDING_UNAVAILABLE"`, `embedding_model=null`,
      and a `missing_evidence` semantic component.
- [x] **Deterministic ten-component ranker:** `app/services/ranking.py`
      implements weighted scoring for semantic similarity, keyword coverage,
      branch fit, domain fit, technology fit, difficulty fit, duration fit,
      hardware fit, project type fit, and source quality/freshness. Default
      weights sum to 1.0 and can be partially overridden through
      `RANKING_WEIGHTS`; merged weights must sum to 1.0. Components without a
      stated preference (`no_preference`) or evidence (`missing_evidence`) are
      excluded and active weights are renormalized over `scored` components.
      Stored `score_contributions` include per-component status/score/weight/
      active weight/contribution, `active_weight_total`, missing/no-preference
      lists, keyword query/matched terms, and source quality facts.
      `explanation` is deterministic template text derived only from those
      components; no LLM is involved.
- [x] **Search API:** `POST /api/v1/search` requires an authenticated session,
      CSRF header, and allowed origin, and is rate limited per user
      (`30` requests / `60` seconds by default, bucket
      `search:user:<digest>`). It validates query length (trimmed 2–300),
      limit (1–50, default 10), and filters (max 20 domains, max 50
      technologies, duplicate IDs rejected; unknown taxonomy IDs return 422
      `VALIDATION_ERROR` with field details). Searches and ranked results are
      persisted in `search_queries`/`search_results` with snapshots and are
      replayed through `GET /api/v1/search/{query_id}`, which is owner-scoped
      (`404` for another user's query).
- [x] **Search UI:** `/workspace/search` (server `page.tsx` with metadata
      rendering the `SearchExplorer` client component) adds a full query form,
      hard-filter panel (branch/category/difficulty/duration/hardware selects
      and searchable domain/technology multi-selects with enforced limits), and
      result cards. Cards show rank, final score, deterministic explanation,
      expandable ten-component breakdown with contribution bars/statuses,
      keyword query/matched terms, source-facts/provenance records with
      validated `http(s)` source links and `retrieved_at`, and separately
      labelled derived tags and heuristic enrichment. Loading, empty, error,
      validation, keyboard/focus, and keyword-only degraded states are
      implemented. Workspace shell/overview/landing/status/footer copy now
      reflects Phases 1–5 live and marks Phase 6+ items as planned.
- [x] **Configuration and examples:** Phase 5 settings documented in
      `backend/.env.example`, root `.env.example`, and passed through
      `docker-compose.yml`. No secrets were added; optional source tokens remain
      server-side.
- [x] **Tests:** backend unit tests cover embedding providers/documents,
      RRF/retrieval helpers, ranking components/weights/explanations, search
      schemas, and worker helpers; PostgreSQL integration tests cover embedding
      persistence/backfill, hybrid RRF search and replay, hard filters,
      validation errors, ownership, auth/CSRF, rate limiting, worker embedding
      jobs, and CLI embedding. Frontend Vitest tests cover search helpers,
      score formatting, safe URLs, attribution filtering, and the search API
      client (including session-expiry handling).
- [x] **Documentation:** Phase 0 plan, README, architecture, database, API,
      AI/ML methodology, evaluation, security, deployment, and backend/frontend
      READMEs updated for the Phase 5 implemented surface.

## 2. Verification Evidence

All checks were run locally on Windows against the repository working tree:

| Check | Result |
| --- | --- |
| `ruff format --check .` | `91 files already formatted` |
| `ruff check .` | `All checks passed!` |
| `mypy app` (strict) | `Success: no issues found in 55 source files` |
| `pytest tests -q` (PostgreSQL integration enabled via `TEST_DATABASE_URL`) | `281 passed in 68.82s` (219 unit + 62 integration; includes Alembic parity check reporting `No new upgrade operations detected.`) |
| Frontend `npm run lint` | Passed (no ESLint errors) |
| Frontend `npm run typecheck` | Passed (`next typegen && tsc --noEmit`) |
| Frontend `npm run test` | `4` test files, `64` tests passed |
| Frontend `npm run build` | Passed; `/workspace/search` included in the built routes |

Search integration coverage in `backend/tests/integration/test_search.py` uses
the deterministic hashing provider to exercise real pgvector cosine retrieval and
PostgreSQL FTS fusion without network/model downloads; the keyword-only
degraded path is exercised by forcing embedding failure and verifying the
response contract and missing semantic evidence.

## 3. Environment Limitations (Honest Caveats)

- **Real BGE model runtime not exercised:** `sentence-transformers`, `torch`,
  and `numpy` are not installed in this environment. The `sentence_transformers`
  provider was verified structurally (import failure maps to
  `EMBEDDING_DEPENDENCY_MISSING`, query/document prefixes, validation/norm
  logic through unit tests), and the hashing provider was used for deterministic
  retrieval/ranking integration tests. Real `BAAI/bge-small-en-v1.5` inference
  quality and latency remain unverified until the optional ML runtime is
  installed. The slim backend/worker image does not include torch; Compose
  defaults to `sentence_transformers`, so searches there will honestly degrade
  to keyword-only until the runtime is added or `EMBEDDING_PROVIDER=hashing` is
  selected for local offline demos (never allowed in production).
- **Docker not installed locally:** Compose YAML and env passthrough were
  updated and reviewed, but image build/runtime was not executed; CI validates
  Compose config. Phase 5 needed no schema migration; the existing `0001`
  schema already provides the embedding and search tables.
- **No live source API runs:** search integration tests insert fixture projects
  directly; live ingestion from GitHub/arXiv/Hugging Face remains a manual,
  network-dependent check.
- **No browser E2E/axe suite committed:** the search UI was verified by
  typecheck, lint, unit tests, and production build only; automated browser QA
  was not rerun in this environment.
- **No Phase 6+ features:** project detail pages, saved projects, comparisons,
  AI summaries, gap analysis, and roadmaps remain unimplemented and are marked
  planned/non-interactive in the UI. Job polling endpoints/UI are still planned.
