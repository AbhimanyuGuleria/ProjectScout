# ProjectScout — Engineering Case Study

**Subtitle:** Find the right academic project. Know why it fits.

## 1. Problem

Students selecting academic capstones, research projects, or portfolio builds
face fragmented discovery across GitHub, arXiv, and Hugging Face. Generic AI
chat recommendations frequently invent repositories, papers, datasets, or URLs,
rarely explain trade-offs against a student's skills and hardware constraints,
and blur verified source facts with guesses.

## 2. Core Design Principles

1. **Never invent sources.** Every repository, paper, model, dataset, and URL
   originates from stored `project_sources` rows with `retrieved_at` preserved.
2. **Separate information layers.** Source facts, derived taxonomy tags,
   heuristic estimates, and AI-generated prose are stored and rendered
   distinctly.
3. **Deterministic core, optional AI.** Hybrid retrieval, 10-component ranking,
   explanations, comparison matrices, gap analysis, and roadmaps all function
   without an LLM (`AI_PROVIDER=disabled` by default).
4. **Grounded AI only.** Strict Pydantic schemas (`extra="forbid"`) recursively
   forbid URL/link keys, reject `http://` / `https://` / `www.` prose URLs, and
   verify every cited UUID against PostgreSQL evidence rows.

## 3. Architecture

ProjectScout is a **modular monolith** backed by **PostgreSQL 16 + pgvector**:

- **Frontend:** Next.js 16 (App Router, Turbopack), React 19, TypeScript,
  Tailwind CSS 4. Talks only to same-origin `/api/v1/*`, rewritten server-side
  to FastAPI (`BACKEND_URL`).
- **Backend API:** FastAPI, SQLAlchemy 2 async, asyncpg, Pydantic v2,
  Argon2id, structlog. Exposes **29 versioned OpenAPI paths** covering system
  health/readiness, auth/sessions, taxonomy, profiles, hybrid search, projects,
  saved items, comparisons, gap analysis reports, roadmaps, dashboard summary,
  and owner-scoped job polling.
- **Background Worker:** Same codebase claiming durable jobs from PostgreSQL
  via `FOR UPDATE SKIP LOCKED` with lease recovery and exponential backoff (no
  Redis/Celery).
- **Database:** 30 normalized tables, 35 `CHECK` constraints, generated
  `tsvector` GIN full-text index, and `vector(384)` HNSW cosine index.

## 4. Key Technical Decisions

### Security & Auth
- Argon2id password hashing with timing-equalized dummy verification on login
  and anti-enumeration `202` responses for registration/reset requests.
- Opaque 256-bit session and CSRF tokens stored SHA-256-hashed server-side;
  sliding idle (7d) and fixed absolute (30d) expiry; host-only `HttpOnly`
  `SameSite=Lax` cookies; `X-CSRF-Token` + `Origin` + `Sec-Fetch-Site` checks.
- PostgreSQL-backed fixed-window rate limits across auth, search, views,
  comparisons, summaries, and per-source connector calls.
- Fail-closed production config validation refusing `COOKIE_SECURE=false`,
  `AUTH_DEV_LOG_TOKENS=true`, and `EMBEDDING_PROVIDER=hashing`.

### Source Provenance & Connectors
- Allowlisted HTTPS client (`api.github.com`, `export.arxiv.org`,
  `huggingface.co`) blocking redirects, enforcing timeouts/size limits/backoff,
  and caching payloads in PostgreSQL `connector_cache`.
- arXiv version IDs (`v1`, `v7`) deduplicate to the canonical base ID while
  preserving retrieved attribution; connector refreshes never overwrite
  heuristic enrichment columns.

### Retrieval & Deterministic Ranking
- Hybrid search fuses pgvector cosine similarity (`vector(384)`) with PostgreSQL
  full-text search (`websearch_to_tsquery` + `ts_rank_cd`) via Reciprocal Rank
  Fusion (`k=60`), applying hard filters in SQL to both candidate sets before
  fusion.
- Missing query embeddings degrade truthfully to `keyword_only`
  (`EMBEDDING_UNAVAILABLE`) with zero fabricated semantic scores.
- Ten-component weighted ranker renormalizes active weights across `scored`
  components, excluding `no_preference` and `missing_evidence` instead of
  penalizing missing data, and generates template explanations purely from
  stored contributions.

### Grounded Intelligence & Planning
- Deterministic comparison matrices separate source facts, derived tags, and
  heuristic estimates; optional AI narratives require strict schema validation
  and stored evidence IDs.
- Gap analysis classifies project requirements as `matched`, `missing`, or
  `uncertain` without assuming unlisted student skills.
- Five-phase learning roadmaps address missing skills first, label all
  hour/week ranges as heuristic estimates, include validation checkpoints, and
  generate zero external course URLs.

## 5. Verification Evidence (2026-12-30)

| Suite | Result |
| --- | --- |
| Backend Ruff lint & format | `All checks passed!` |
| Backend strict `mypy app` | `Success: no issues found in 73 source files` |
| Backend unit + eval tests (`pytest tests/unit -q`) | **`243 passed`** |
| Backend PostgreSQL integration tests (`pytest tests/integration -q`) | **`68 passed`** |
| Frontend ESLint + strict TypeScript | Passed (0 errors) |
| Frontend Vitest unit tests | **`66 passed`** (4 files) |
| Frontend production build (`next build`) | **`16/16` routes built** |

Offline synthetic regression fixture (`backend/tests/fixtures/eval/golden_queries.json`,
`projectscout/hashing-embedding-v1`, 5 queries / 6 projects):
`keyword_mrr=1.000`, `vector_mrr=1.000`, `rrf_mrr=1.000`, `rrf_ndcg@3=1.000`,
`rrf_recall@3=1.000`, `rrf_precision@3=0.533`.

## 6. Honest Limitations & Future Work

- **Docker runtime not executed locally:** Docker CLI is unavailable on the
  development host; Compose config and Dockerfiles are reviewed and ready for
  verification in CI / Docker-capable environments.
- **ML runtime and benchmark:** the local backend venv now has
  `sentence-transformers` / `torch` installed, and a real `BAAI/bge-small-en-v1.5`
  CPU benchmark against the hashing baseline is recorded in
  [live-eval-report.md](live-eval-report.md). The slim Docker image does not
  bundle that runtime by default, and automated tests still use deterministic
  hashing/stub paths.
- **Live LLM providers not exercised locally:** `AI_PROVIDER=disabled` is the
  default; grounding and prompt-injection tests ran against deterministic stubs.
- **SMTP delivery:** an SMTP adapter and local dev-log token mode are
  implemented; live SMTP delivery was not exercised here and production still
  needs real SMTP/transactional email credentials.
- **Live catalog evaluation:** the Phase 9 golden-query fixture is synthetic
  and offline; human-judged relevance evaluation on real ingested GitHub/arXiv/
  Hugging Face records is the next empirical step before tuning weights (the
  live-report benchmark used 23 real records but not full human relevance
  judgments).
