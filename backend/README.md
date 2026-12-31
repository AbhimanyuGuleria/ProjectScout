# ProjectScout Backend

FastAPI + SQLAlchemy 2 async + PostgreSQL 16 (`pgvector`) backend for
ProjectScout. It exposes **32 OpenAPI paths** plus durable background worker
handlers and CLI tools.

## Implemented API Surface

- **System:** `GET /health`, `GET /api/v1/health`, `GET /ready`, `GET /api/v1/ready`, `/docs`, `/openapi.json`
- **Taxonomy:** `GET /api/v1/taxonomies`, `GET /api/v1/branches`
- **Auth & sessions:** `POST /api/v1/auth/register`, `login`, `logout`, `verify-email`, `password-reset/request`, `password-reset/confirm`, `GET /api/v1/auth/session`
- **Profile & dashboard:** `GET/PUT /api/v1/me/profile`, `PUT /api/v1/me/skills`, `PUT /api/v1/me/domains`, `GET /api/v1/me/dashboard`
- **Search & live discovery:** `POST /api/v1/search/discover` (queues owner-scoped GitHub/arXiv/Hugging Face search jobs), `POST /api/v1/search` (hybrid pgvector + FTS RRF, 10-component ranker, plain-language `match_reasons`), `GET /api/v1/search/{query_id}` (owner-scoped replay)
- **Projects & saved:** `GET /api/v1/projects/{project_id}`, `POST /api/v1/projects/{project_id}/views`, `POST /api/v1/projects/{project_id}/improve` (optional grounded AI suggestions), `GET/POST /api/v1/saved-projects`, `DELETE /api/v1/saved-projects/{project_id}`
- **AI status:** `GET /api/v1/ai/status` (`{available, provider, model, message}`; `AI_PROVIDER=disabled` reports unavailable)
- **Comparisons & grounded AI:** `GET/POST /api/v1/comparisons`, `GET/DELETE /api/v1/comparisons/{comparison_id}`, `POST /api/v1/comparisons/{comparison_id}/summary` (`AI_PROVIDER=disabled` returns HTTP `503 AI_DISABLED`)
- **Gap analysis & roadmaps:** `GET/POST /api/v1/analysis-reports`, `GET/DELETE /api/v1/analysis-reports/{report_id}`, `GET/POST /api/v1/roadmaps`, `GET/DELETE /api/v1/roadmaps/{roadmap_id}`
- **Jobs:** `GET /api/v1/jobs/{job_id}` (owner-scoped authenticated status polling for discovery jobs)

## CLI & Worker

```text
python -m app.cli check-db
python -m app.cli seed-taxonomy
python -m app.cli prefill [--query QUERY ...] [--limit N]
python -m app.cli fetch github OWNER REPO | arxiv ID... | huggingface {model,dataset,space} REPO_ID
python -m app.cli search github|arxiv|huggingface QUERY [--limit N] [--resource ...]
python -m app.cli enrich [--project UUID ...] [--limit N] [--force]
python -m app.cli embed [--project UUID ...] [--limit N] [--force]
python -m app.cli enqueue JOB_TYPE [--payload JSON] [--idempotency-key KEY]
python -m app.worker
```

`prefill` is the one-command catalog pre-fill: it searches GitHub, arXiv, and
Hugging Face (models and datasets), enriches and embeds new projects, tolerates
per-source failures, and prints a JSON summary.

Worker job types: `github_fetch`, `github_search`, `arxiv_fetch`,
`arxiv_search`, `huggingface_fetch`, `huggingface_search`, `embed_project`,
`embedding_backfill`, `enrich_project`, and `enrichment_backfill`. Search jobs
run enrichment and embedding post-processing for newly ingested projects.

## Optional Runtime

- **Embeddings:** `pip install -e ".[embeddings]"` (or the Compose build arg
  `INSTALL_EMBEDDINGS=true`) installs `sentence-transformers` for semantic
  search. Without it, search still works with keyword ranking.
- **AI:** `AI_PROVIDER=disabled` by default. Configure one of `ollama`,
  `openai_compatible`, or `gemini` (see `.env.example` and the root README).
- **Email:** production (`APP_ENV=production`) refuses to start unless
  `EMAIL_PROVIDER=smtp` and `SMTP_HOST` are configured. Local development can
  log verification/reset tokens with `AUTH_DEV_LOG_TOKENS=true`.

## Checks

```powershell
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\python.exe -m pytest tests\unit -q
$env:TEST_DATABASE_URL = "postgresql+asyncpg://..."
.\.venv\Scripts\python.exe -m pytest tests\integration -q
```

See [../docs/progress.md](../docs/progress.md), [../docs/api.md](../docs/api.md),
and [../docs/case-study.md](../docs/case-study.md) for architecture, evaluation
metrics, and environment caveats.
