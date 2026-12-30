# ProjectScout Backend

FastAPI + SQLAlchemy 2 async + PostgreSQL 16 (`pgvector`) backend for
ProjectScout. All **11 roadmap phases** are implemented, exposing **30 OpenAPI
paths** plus durable background worker handlers and CLI tools.

## Implemented API Surface

- **System:** `GET /health`, `GET /api/v1/health`, `GET /ready`, `GET /api/v1/ready`, `/docs`, `/openapi.json`
- **Taxonomy:** `GET /api/v1/taxonomies`, `GET /api/v1/branches`
- **Auth & sessions:** `POST /api/v1/auth/register`, `login`, `logout`, `verify-email`, `password-reset/request`, `password-reset/confirm`, `GET /api/v1/auth/session`
- **Profile & dashboard:** `GET/PUT /api/v1/me/profile`, `PUT /api/v1/me/skills`, `PUT /api/v1/me/domains`, `GET /api/v1/me/dashboard`
- **Search & ranking:** `POST /api/v1/search`, `GET /api/v1/search/{query_id}` (hybrid pgvector + FTS RRF, deterministic 10-component ranker, honest `keyword_only` degradation)
- **Projects & saved:** `GET /api/v1/projects/{project_id}`, `POST /api/v1/projects/{project_id}/views`, `GET/POST /api/v1/saved-projects`, `DELETE /api/v1/saved-projects/{project_id}`
- **Comparisons & grounded AI:** `GET/POST /api/v1/comparisons`, `GET/DELETE /api/v1/comparisons/{comparison_id}`, `POST /api/v1/comparisons/{comparison_id}/summary` (`AI_PROVIDER=disabled` returns HTTP `503 AI_DISABLED`)
- **Gap analysis & roadmaps:** `GET/POST /api/v1/analysis-reports`, `GET/DELETE /api/v1/analysis-reports/{report_id}`, `GET/POST /api/v1/roadmaps`, `GET/DELETE /api/v1/roadmaps/{roadmap_id}`
- **Jobs:** `GET /api/v1/jobs/{job_id}` (authenticated status polling)

## CLI & Worker

```text
python -m app.cli check-db
python -m app.cli seed-taxonomy
python -m app.cli fetch github OWNER REPO | arxiv ID... | huggingface {model,dataset,space} REPO_ID
python -m app.cli search github|arxiv|huggingface QUERY [--limit N] [--resource ...]
python -m app.cli enrich [--project UUID ...] [--limit N] [--force]
python -m app.cli embed [--project UUID ...] [--limit N] [--force]
python -m app.cli enqueue JOB_TYPE [--payload JSON] [--idempotency-key KEY]
python -m app.worker
```

Worker job types: `github_fetch`, `github_search`, `arxiv_fetch`,
`arxiv_search`, `huggingface_fetch`, `huggingface_search`, `embed_project`,
`embedding_backfill`, `enrich_project`, and `enrichment_backfill`.

## Checks

```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\python.exe -m pytest tests\unit -q
$env:TEST_DATABASE_URL = "postgresql+asyncpg://..."
.\.venv\Scripts\python.exe -m pytest tests\integration -q
```

See [../docs/progress.md](../docs/progress.md), [../docs/api.md](../docs/api.md),
and [../docs/case-study.md](../docs/case-study.md) for architecture, evaluation
metrics, and environment caveats.
