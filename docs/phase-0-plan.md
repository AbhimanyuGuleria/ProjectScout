# Phase 0 Plan — ProjectScout

**Status:** Approved baseline for implementation. Phase 1 was authorized with
“approved start phase 1”; **Phases 1–11 are all implemented and verified
locally** (with the Docker runtime, live-source, live AI provider, and SMTP
delivery caveats in [progress.md](progress.md)). See
[case-study.md](case-study.md) for the portfolio summary and
[live-eval-report.md](live-eval-report.md) for the real local BGE benchmark.

This document records the product, architecture, scope, and delivery decisions
approved in Phase 0. Detailed designs live in the linked documents:

- [Architecture](architecture.md)
- [Database design](database.md)
- [API design](api.md)
- [AI/ML methodology](ai-ml-methodology.md)
- [Evaluation approach](evaluation.md)
- [Security model](security.md)
- [Deployment guide](deployment.md)
- [Current progress and verification](progress.md)
- [Phase 5 progress and verification (archived)](phase-5-progress.md)
- [Phase 4 progress and verification (archived)](phase-4-progress.md)
- [Phase 3 progress and verification (archived)](phase-3-progress.md)
- [Phase 2 progress and verification (archived)](phase-2-progress.md)
- [Phase 1 progress and verification (archived)](phase-1-progress.md)

## 1. Product Definition

**ProjectScout** is an AI-powered academic project discovery platform. It helps
students find real, attributable academic projects that fit their branch,
skills, interests, and practical constraints, understand why each result fits,
compare shortlisted options, and plan the learning needed to execute a project.

### Problem

- Academic project ideas are scattered across repositories, papers, and model
  hubs.
- Students struggle to judge recency, difficulty, required skills, hardware
  needs, and available evidence.
- Generic AI chat responses can invent repositories, papers, datasets, or links
  and rarely explain trade-offs against a student's profile.

### Product rules (non-negotiable)

1. **Never invent sources.** Repositories, papers, datasets, and URLs must come
   from retrieved source records. Source attribution and `retrieved_at` are
   preserved.
2. **Separate information types.** Source facts, heuristic estimates, and
   AI-generated content are stored and displayed distinctly.
3. **Explainable rankings.** Ranking scores are deterministic and contributions
   are available to generate explanations.
4. **No fake UI.** No nonfunctional buttons, fabricated results, or unlabeled
   mock data.
5. **No secrets in the frontend or git.** `.env.example` files contain only
   placeholders and local defaults.
6. **Ground AI output.** AI outputs are validated against Pydantic schemas,
   reference stored evidence IDs only, and contain no URL fields. The UI resolves
   links from the database.

## 2. Target Users and Core Journey

Primary users are undergraduate and postgraduate students choosing academic
projects, capstones, or research topics. Mentors and instructors may use the
same discovery workflow.

Core journey:

1. Create an account and student profile: academic branch, specialization,
   skills, domains, and constraints such as difficulty, duration, hardware, and
   project type.
2. Enter a project interest in natural language.
3. The platform retrieves candidates from verified source records using hybrid
   semantic and keyword search.
4. Candidates are ranked with a configurable, explainable weighted score.
5. The student inspects source evidence and score explanations, saves projects,
   and compares shortlisted options.
6. The student generates a gap analysis and learning roadmap grounded in their
   profile and the selected project's stored evidence.

## 3. MVP Scope

### In scope

- Email/password accounts with cookie-based sessions and student profiles.
- Taxonomy for academic branches, specializations, domains, categories, and
  skills.
- Source connectors for **GitHub REST**, **arXiv Atom API**, and **Hugging Face
  Hub API**.
- Normalized project catalog with provenance, deduplication, and derived
  taxonomy tags.
- Local embeddings using `BAAI/bge-small-en-v1.5` (384 dimensions) and hybrid
  retrieval using pgvector cosine similarity plus PostgreSQL full-text search,
  fused with Reciprocal Rank Fusion (RRF).
- Configurable weighted ranking across ten components with deterministic
  explanations.
- Saved projects, project views, side-by-side comparison, optional AI narrative
  summaries, gap analysis, and roadmap generation.
- Pluggable AI providers: Ollama (default, local, free), OpenAI-compatible,
  Gemini, and a disabled state that returns HTTP 503 for AI-only actions.
- Background worker using the PostgreSQL `jobs` table and
  `FOR UPDATE SKIP LOCKED`; no Redis or Celery.
- Next.js frontend that talks only to its own origin, with `/api/v1/*`
  forwarded to FastAPI.
- Docker Compose for local PostgreSQL + pgvector, API, and worker.
- Production deployment direction: Vercel frontend, Docker-hosted FastAPI, and
  managed PostgreSQL with pgvector.

### Out of scope for the MVP

- Kaggle connector (deferred to post-MVP priority work; requires a free account,
  token, and acceptance of Kaggle's terms).
- Web scraping, CAPTCHA bypass, or bypassing source API terms and rate limits.
- Inventing or generating source URLs, repositories, papers, or datasets.
- Automatic project submissions or outreach to maintainers.
- Native mobile apps, payments, or social features.
- Arbitrary URL fetching or open-ended web crawling.

## 4. Architecture Summary

ProjectScout is a **modular monolith** with two runtime processes sharing one
codebase and one PostgreSQL database:

- **Next.js frontend** (React, TypeScript, Tailwind CSS, shadcn/ui): browser
  origin and same-origin API proxy.
- **FastAPI API**: JSON API, auth, search, retrieval orchestration, comparison,
  reports, and readiness checks.
- **Worker**: claims jobs from PostgreSQL with `FOR UPDATE SKIP LOCKED`, runs
  connectors and other long tasks, and records outcomes.
- **PostgreSQL 16 + pgvector**: system of record, full-text search, vector
  index, and job queue.

See [architecture.md](architecture.md) and
[`diagrams/system-architecture.mmd`](diagrams/system-architecture.mmd).

## 5. Data, API, and AI Baseline

- The implemented schema covers 30 tables across identity/profile, taxonomy,
  projects and sources, search and personalization, and platform operations. See
  [database.md](database.md).
- API conventions and all implemented endpoints through Phase 11 are documented
  in [api.md](api.md); deferred surfaces are listed explicitly there.
- Retrieval and ranking weights:

| Component | Weight |
| --- | ---: |
| Semantic similarity | 0.28 |
| Keyword match | 0.08 |
| Academic branch fit | 0.14 |
| Domain fit | 0.10 |
| Technology fit | 0.14 |
| Difficulty fit | 0.07 |
| Duration fit | 0.05 |
| Hardware fit | 0.04 |
| Project type fit | 0.03 |
| Source quality and freshness | 0.07 |
| **Total** | **1.00** |

- Ranking explanations are generated deterministically from score
  contributions, not by an LLM.
- AI providers sit behind one interface. Structured output is validated by
  Pydantic, rejects URL fields, and uses evidence references resolved to links
  only by the UI. See [ai-ml-methodology.md](ai-ml-methodology.md).

## 6. Repository Structure

```text
ProjectScout/
├── backend/                 FastAPI app, worker, CLI, tests, Dockerfile, uv lockfile
├── frontend/                Next.js app (auth, workspace, profile, search, orbit/status), tests/checks, lockfile
├── docs/                    Approved plan, designs, diagrams, progress
├── infra/postgres/init/     PostgreSQL extension initialization for Compose
├── scripts/                 Developer bootstrap and optional local DB helper
├── .github/workflows/       GitHub Actions CI (backend, frontend, Compose config)
├── docker-compose.yml       Local db + api + worker topology
└── README.md                Setup and command reference
```

## 7. Delivery Roadmap

| Phase | Focus | Main deliverables / exit criteria |
| --- | --- | --- |
| **1** | Environment and foundation | Repository scaffolding, docs, FastAPI + Next.js foundations, PostgreSQL/pgvector Compose, CI skeleton, live readiness verification. |
| **2** | Backend foundation | SQLAlchemy models, Alembic migrations, auth/session cookies, profile and taxonomy services, error/rate-limit foundations, tests. |
| **3** | Frontend foundation | Design system, real auth screens, app shell, typed API client, honest loading/empty/error states. |
| **4** | Source connectors | GitHub, arXiv, and Hugging Face connectors; caching, rate limits, provenance, deduplication; job worker and fixtures. |
| **5** | Retrieval and ranking | Embedding pipeline, pgvector + full-text RRF retrieval, weighted ranker, score contributions, search API and UI. |
| **6** | Intelligence and comparison | Project detail pages, saved projects, comparison matrix, optional grounded AI summaries. |
| **7** | Gap analysis and roadmaps | Profile-to-project gap analysis, evidence-grounded roadmap generation, persistence, UI. |
| **8** | Dashboard and UX completion | Saved/history/roadmap/report views, responsive behavior, accessibility, complete states. |
| **9** | Testing and evaluation | Full test suite, connector fixtures, golden queries, retrieval/ranking evaluation, AI schema/grounding checks. |
| **10** | Deployment | Production images, Vercel + Docker API + managed PostgreSQL setup, migrations, secrets, observability, backups, security review. |
| **11** | Portfolio and case study | Architecture write-up, demo, evaluation evidence, truthful impact notes. |

Estimated effort for a solo developer: **8–12 weeks**, depending on connector
coverage, AI evaluation depth, and deployment hardening.

**Current authorization:** All phases 1–11 are complete and verified locally;
no phase work remains pending. See [progress.md](progress.md) for the final
verification snapshot and honest environment boundaries.

## 8. Quality, Security, and Risks

### Testing and evaluation

Each phase must leave working code, automated checks, and updated documentation.
The completed suites include deterministic embedding/retrieval/ranking unit and
PostgreSQL integration tests, connector fixtures/worker coverage, Phase 6–8
project/comparison/summary/planning/dashboard tests, Phase 9’s golden-query
fixture and adversarial AI grounding tests, and frontend lint/typecheck/unit/
build gates. See [evaluation.md](evaluation.md) and
[progress.md](progress.md).

### Security and privacy

Secrets stay on the server, auth cookies are `HttpOnly`, `Secure`, and
`SameSite=Lax`, AI providers receive only necessary context, and source text is
treated as untrusted input. See [security.md](security.md).

### Key risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Source APIs change or rate-limit requests | Connector adapters, caching, bounded retries, fixture-based parser tests, honest errors. |
| Weak ranking or noisy enrichment | Store score contributions and provenance; tune weights from evaluation instead of guessing; keep raw source facts separate. |
| AI hallucination or prompt injection | Provider interface, schema validation, no URL fields, evidence-ID-only citations, deterministic explanations, AI-disabled mode. |
| Scope creep across 30 tables and AI features | Phase gates, document what is live vs planned, no fake UI, defer Kaggle and non-MVP features. |
| Local environment differences | Docker Compose baseline, documented Python 3.12 requirement, optional Docker-less pgserver fallback for verification. |
| Attribution and licensing | Always retain source URL, source identity, and `retrieved_at`; avoid scraping and respect source terms. |
| Secrets leakage | `.env` ignored, placeholders only, server-only variables, no secrets in browser bundles. |

## 9. Approval Record

- Phase 0 plan presented in three parts: product/MVP/architecture/ER; API/AI
  pipeline/sources; repository structure/roadmap/risks/testing/approval.
- User approved starting Phase 1 with **“approved start phase 1”**.
- Phase 1 is implemented and verified per
  [phase-1-progress.md](phase-1-progress.md) (commit `a05f53c`).
- Phase 2 (backend foundation) is implemented and verified per
  [phase-2-progress.md](phase-2-progress.md) (commit `eecabde`).
- Phase 3 (frontend foundation) is implemented and verified per
  [phase-3-progress.md](phase-3-progress.md) (commit `cfbf55f`).
- Phase 4 (source connectors) is implemented and verified per
  [phase-4-progress.md](phase-4-progress.md).
- User said “continue” after Phase 4 completion, authorizing Phase 5. Phase 5
  (retrieval and ranking) is implemented and verified locally per
  [phase-5-progress.md](phase-5-progress.md).
- Subsequent user direction authorized completing the remaining roadmap work
  (Phases 6–11) and publishing the repository. Final status, verification
  evidence, and environment caveats are recorded in
  [progress.md](progress.md).
