# Phase 4 Progress and Verification

**Date:** 2026-12-30
**Phase:** 4 — Source connectors
**Status:** Complete for connector code, durable job worker, CLI, offline
fixtures/tests, and documentation. All verification used offline fixtures and a
local PostgreSQL 16 + pgvector instance; no live GitHub, arXiv, or Hugging Face
requests were made. Docker runtime/image build, the unchanged Phase 3 frontend
UI, live API smoke tests, and later-phase retrieval/ranking/AI features remain
outside or unverified in this phase.

Phase 1 is archived in [phase-1-progress.md](phase-1-progress.md) (commit
`a05f53c`), Phase 2 in [phase-2-progress.md](phase-2-progress.md) (commit
`eecabde`), and Phase 3 in [phase-3-progress.md](phase-3-progress.md) (commit
`cfbf55f`). Phase 4 changes the backend only; the frontend from Phase 3 is
unchanged.

## 1. Deliverables Checklist

- [x] **Connector foundation:** `app/connectors/base.py` defines validated
      normalized source records, stable `ConnectorError` codes, input/URL/limit
      checks, and a bounded `ConnectorHttpClient` restricted to allowlisted
      HTTPS source hosts (`api.github.com`, `export.arxiv.org`,
      `huggingface.co`). Redirects are not followed; requests use explicit
      timeouts, bounded retries with exponential backoff, `Retry-After`/
      `X-RateLimit-Reset` handling, and declared/actual response-size checks.
- [x] **GitHub REST connector:** `app/connectors/github.py` validates
      `owner`/`repo`, fetches repository metadata, searches repositories, and
      normalizes repository ID, source URL (restricted to
      `github.com`/`www.github.com`), description, language, SPDX/license,
      stars, forks, source timestamps, topics, default branch, and archive
      status. Optional `GITHUB_TOKEN` is sent only as a server-side bearer
      header.
- [x] **arXiv Atom connector:** `app/connectors/arxiv.py` validates arXiv IDs,
      fetches by ID list (at most 50), searches with `all:<query>`, parses Atom
      XML with the standard library, and normalizes title, summary, authors,
      categories, links, DOI, journal ref, comment, and published/updated
      timestamps. Versioned IDs share a canonical base `external_id` so
      `1706.03762v7` and `1706.03762` deduplicate to one project; the entry's
      source URL and attribution keep the version returned by the API. Empty
      feeds are valid and ingest nothing.
- [x] **Hugging Face Hub connector:** `app/connectors/huggingface.py` supports
      `model`, `dataset`, and `space` resource types, validates repo IDs, and
      fetches/searches models, datasets, and spaces. External IDs are
      `<resource>:<repo_id>` and source URLs are deterministically built as
      `https://huggingface.co/{models|datasets|spaces}/<repo_id>` after
      validation. Optional `HUGGINGFACE_TOKEN` is sent only as a server-side
      bearer header.
- [x] **Caching and source rate limits:** `app/services/connectors.py` caches
      source payloads in `connector_cache`, keyed by
      `(connector, resource, params_hash)` with canonical JSON parameter hashes
      and configurable TTL. Cache hits skip source rate-limit consumption and
      reuse the cached payload's `fetched_at` as `retrieved_at`; cached payloads
      are re-validated and malformed entries are evicted and refetched. Misses
      consume database-backed fixed-window buckets `connector:<source>` before
      calling the source, mapping `RATE_LIMITED` to retryable
      `CONNECTOR_RATE_LIMITED` with `retry_after_seconds`. Malformed source
      responses are not cached or ingested.
- [x] **Provenance and deduplication:** `ingest_records` upserts
      `Project`/`ProjectSource` under a per-source advisory transaction lock,
      keyed by unique `(source, external_id)`. Source-fact fields and
      provenance (`source_url`, `attribution`, `raw_payload`, source timestamps,
      and `retrieved_at`) are updated from the source response, while heuristic
      enrichment fields (`difficulty_*`, `estimated_duration`,
      `hardware_*`, `enrichment_method`, `enriched_at`) are never touched.
      API tokens are not stored in payloads, attribution, cache params, cache
      payloads, or CLI/worker results.
- [x] **Durable jobs and worker:** `app/services/jobs.py` enqueues jobs with
      optional unique idempotency keys, priority (`-100..100`), and attempt
      limits (`1..100`), returning the existing row for duplicate keys.
      `app/worker.py` claims jobs with `FOR UPDATE SKIP LOCKED`, honors
      `priority DESC, run_at ASC, created_at ASC`, leases jobs with
      `locked_at`/`locked_by`/`lease_expires_at`, recovers expired leases
      (re-queues while attempts remain; marks `WORKER_LEASE_EXPIRED` at max
      attempts), re-queues retryable connector/rate-limit failures with capped
      exponential backoff honoring `retry_after_seconds`, fails
      non-retryable/invalid/unsupported jobs terminally, and checks worker
      ownership when completing or failing. The worker loop logs lifecycle
      events and database/pgvector heartbeat status.
- [x] **Job handlers:** `github_fetch`, `github_search`, `arxiv_fetch`,
      `arxiv_search`, `huggingface_fetch`, and `huggingface_search` validate
      payload keys and dispatch through the same connector services used by
      the CLI, storing the JSON outcome in `jobs.result` or structured error
      fields on failure.
- [x] **CLI:** `python -m app.cli fetch github|arxiv|huggingface`,
      `search github|arxiv|huggingface`, and `enqueue` print JSON outcomes/errors
      and return non-zero on errors; `check-db` and `seed-taxonomy` are
      preserved.
- [x] **Offline fixtures:** committed fixtures under
      `backend/tests/fixtures/connectors/` cover GitHub repository/search,
      arXiv feed/empty feed, and Hugging Face model/search payloads. Tests inject
      `httpx.MockTransport` through `tests/connector_fixtures.py`; no live
      network calls occur in the test suite.
- [x] **Tests:** unit coverage for connector HTTP/validation/parsing, cache
      hashing, worker helpers, and new config validation; PostgreSQL integration
      coverage for provenance/dedup/enrichment preservation, cache hit/expiry/
      disabled/malformed eviction, source rate limits, arXiv version dedup,
      Hugging Face token redaction/resource separation, job idempotency,
      priority/`SKIP LOCKED` behavior, lease recovery, retry/backoff, terminal
      failures, worker handlers, and CLI JSON/error output.
- [x] **Configuration and docs:** Phase 4 settings added to `Settings` and
      `backend/.env.example` (optional source tokens, cache/HTTP/rate-limit and
      worker settings); Compose passes optional `GITHUB_TOKEN`/
      `HUGGINGFACE_TOKEN` placeholders; architecture, database, API, security,
      evaluation, deployment, README, and backend README updated. Phase 3
      progress archived as [phase-3-progress.md](phase-3-progress.md).
- [ ] **Live source API smoke tests** — not run; verification is offline and
      deterministic. Run a manual `fetch`/`search` against each source in a
      network-enabled environment before relying on live API behavior.
- [ ] **Public HTTP/UI exposure of the catalog** — not part of Phase 4; there
      are no HTTP endpoints or frontend screens for connector search/ingest yet.
- [ ] **Docker Compose runtime and image build** — still unverified locally
      because Docker is absent (carried from earlier phases).

## 2. Environment Used

| Item | Value |
| --- | --- |
| OS / shell | Windows, PowerShell |
| Repo | `C:\Users\DELL\Documents\ProjectScout` (git) |
| Backend | `.venv` Python **3.12.16**, `httpx` **0.29.0** added as a runtime dependency, FastAPI/SQLAlchemy/Alembic unchanged |
| Local database | `pgserver` PostgreSQL **16.2** + pgvector **0.6.2** at `postgresql+asyncpg://postgres:@127.0.0.1:5432/postgres` |
| Frontend | Unchanged Phase 3 Next.js **16.5.3**, Node **v26.3.1**, npm **11.16.0** |
| External source APIs | **Not contacted**; all connector tests use committed fixtures via `httpx.MockTransport` |
| Docker | **Not installed** (Compose runtime/image build still unverified locally) |

`uv` is not available in this environment, so `backend/uv.lock` was updated to
record `httpx` as a direct runtime dependency alongside `pyproject.toml`.
Existing `httpx 0.29.0` packages were already present in the virtualenv.

## 3. Verification Results

### Static checks and tests

| Check | Result |
| --- | --- |
| `.\.venv\Scripts\ruff.exe check .` | PASS — no lint findings across `app` and `tests`. |
| `.\.venv\Scripts\ruff.exe format --check .` | PASS — all files formatted. |
| `.\.venv\Scripts\mypy.exe app` | PASS — strict typing, **49 source files**, no issues. |
| `.\.venv\Scripts\pytest.exe tests\unit -q` | PASS — **165 passed** (Phase 2 had 64; Phase 4 adds connector HTTP/parser, cache-key, worker-helper, and config validation tests). |
| `$env:TEST_DATABASE_URL=...; .\.venv\Scripts\pytest.exe tests -q` | PASS — **216 passed** total: 165 unit + **51 integration** (Phase 4 adds 13 integration tests: 6 connector service/ingestion, 5 worker/jobs, 2 connector CLI). |
| `alembic check` (local pgserver DB) | PASS — “No new upgrade operations detected.” Phase 4 uses existing `jobs`, `connector_cache`, `projects`, and `project_sources` tables; no migration was added. |
| `python -m app.cli check-db` | PASS — `{"database": "ok", "pgvector": "ok", "pgvector_version": "0.6.2", "error": null}`. |
| Worker loop smoke on a fresh migrated/seeded temporary database | PASS — `run_worker(stop_event=...)` logged `worker.started` with `worker_id=phase4-smoke` and `worker.heartbeat database=ok pgvector_version=0.6.2` (immediate and after 5 s), then exited cleanly when stopped; temporary database dropped afterward. No source calls (no jobs queued). |
| `npm run lint` (unchanged frontend) | PASS. |
| `npm run typecheck` (unchanged frontend) | PASS. |
| `npm run test` (unchanged frontend) | PASS — **50 passed** in 3 files. |
| `BACKEND_URL=http://127.0.0.1:8000 npm run build` (unchanged frontend) | PASS — Next.js 16.5.3 production build, 11/11 static pages generated. |

### Offline connector and worker coverage

- **Fixtures:** GitHub repository/search JSON, arXiv Atom feed/empty feed XML,
  and Hugging Face model/search JSON are parsed through the real connector
  parsers and service/worker/CLI paths using mocked HTTP transports.
- **Connector HTTP safety:** unit tests verify host allowlisting, HTTPS
  requirement, redirect blocking, timeout/network/server-error retries with
  bounded sleeps, `429`/`403` rate-limit handling and `Retry-After`, JSON/XML
  error classification, oversized declared/actual response rejection, and URL
  validation (credentials, ports, schemes, host allowlists).
- **Parsers:** validation of repository refs, arXiv IDs/Atom entries and
  version base IDs, Hugging Face resource types/repo IDs, malformed payloads
  rejected with stable `CONNECTOR_*` codes, HF search normalization, and
  query/limit checks.
- **Ingestion/provenance:** first fetch creates one `Project` and one
  `ProjectSource`; cache hit reuses `retrieved_at`/`from_cache=true`; after TTL
  expiry a changed source payload updates source facts and provenance but leaves
  manually set enrichment fields intact; malformed responses create no rows or
  cache entries; arXiv versions dedupe; Hugging Face `model:`/`dataset:`
  external IDs keep resource types separate; backend tokens are absent from
  stored payloads, attribution, cache params, cache payloads, and serialized
  outcomes.
- **Rate limits:** per-source fixed windows mapped to
  `CONNECTOR_RATE_LIMITED` with `retry_after_seconds`; cache avoids consuming a
  bucket; disabled connector rate limits skip counters.
- **Jobs/worker:** idempotent enqueue returns the existing job; priority and
  future `run_at` are respected; a row locked in another transaction is skipped
  (`FOR UPDATE SKIP LOCKED`); expired leases are reclaimed or failed at max
  attempts; stale workers cannot complete/fail reclaimed jobs; retryable `503`
  re-queues with backoff and succeeds on the next attempt; verified result/error
  fields and terminal failures for invalid payload, unsupported type, max
  attempts, and network-free execution.
- **CLI:** `enqueue` JSON/idempotency/validation errors; `fetch`/`search` JSON
  for GitHub, arXiv, and Hugging Face, cache behavior through the CLI, invalid
  input error envelopes, and no request issued for rejected input.

## 4. Bugs and Adjustments Made During Verification

- **Cached payload validation:** cache reads now parse validated payloads and
  delete malformed cached rows before refetching, instead of trusting raw cached
  JSON; prevents corrupt cache entries from repeatedly breaking ingestion.
- **Search query normalization:** whitespace is normalized before checking for
  control characters so tab/newline separators are acceptable whitespace while
  other control characters are rejected.
- **Payload error classification:** invalid Hugging Face `id` values returned in
  source payloads are normalized to `CONNECTOR_INVALID_PAYLOAD` (matching other
  source payload validation errors) rather than leaking input validation codes.
- **arXiv metadata completeness:** the Atom `comment` field is captured in
  attribution/raw payload, and tests align expected PDF links with the actual
  Atom feed link (unversioned PDF URL).
- **CLI JSON errors:** validation error paths in `cli.py` now serialize the
  error object with `json.dumps` so all CLI failures emit valid JSON rather
  than Python dict representations.
- **Idempotent enqueue transaction order:** existing-row lookup on an
  idempotency conflict is committed before returning to avoid retaining an open
  transaction/session state.
- **Rate-limit parity test fixture:** malformed-payload integration coverage
  explicitly asserts the per-source `connector:github`, `connector:arxiv`, and
  `connector:huggingface` counters, confirming rate limits are consumed before
  payload validation and nothing is cached/ingested on failure.
- **Content-length unit fixture:** oversized-response unit tests configure the
  client's response-size limit explicitly so declared and actual size checks are
  exercised deterministically.

## 5. Environment Limitations and Remaining Limits

- **No live source smoke tests.** The implementation was verified only against
  committed fixtures/mocked responses, not the live GitHub, arXiv, or Hugging
  Face APIs. *Fix:* run one manual CLI `fetch`/`search` per source on a
  network-enabled host and compare parsed fields; keep live tests non-gating.
- **No public API or UI for connectors.** Connectors run via CLI (`fetch`/
  `search`/`enqueue`) and the worker; no HTTP endpoints or frontend screens
  expose catalog ingestion or search yet (planned Phases 5–6). The frontend
  remains the Phase 3 build.
- **Docker runtime/image build unverified.** Docker is absent locally; Compose
  YAML was updated with optional token placeholders but not executed. *Fix:* run
  `docker compose up --build` on a Docker-capable host and smoke-test
  `python -m app.cli enqueue`/worker execution.
- **Token-dependent API limits.** GitHub/Hugging Face have lower anonymous
  limits. Optional server-side tokens are supported, but no token validation,
  rotation, or per-installation GitHub App authentication exists yet.
- **Response-size enforcement is post-read.** Declared `Content-Length` is
  checked before reading, and the actual body size is checked after download;
  streaming byte-limited reads are not implemented yet. *Fix:* switch to
  streamed reads if larger/untrusted payloads become a concern.
- **No retention cleanup.** Expired `connector_cache` rows, finished jobs, and
  old rate-limit counters remain until a maintenance/cleanup job is added
  (already noted in Phase 2/3 progress). Cache reads ignore expired rows and
  upsert replaces expired keys.
- **No cross-source/fuzzy deduplication.** Deduplication is exact per-source
  identity (`(source, external_id)` plus arXiv version normalization); matching
  the same work across GitHub/arXiv/Hugging Face or fuzzy duplicate titles is
  future work.
- **Email delivery, remote CI execution, production security headers, browser
  E2E suite, retention cleanup** remain as documented in
  [phase-3-progress.md](phase-3-progress.md).
- **Deferred by roadmap:** retrieval/embeddings, hybrid search, ranking, saved
  projects, comparisons, AI providers, gap analysis, roadmaps, and their UIs are
  not implemented. They appear in the UI only as labelled, non-interactive
  “planned” items with no simulated results.

## 6. Phase 5 Entry Gate

Phase 5 (retrieval and ranking: local embeddings, pgvector + full-text RRF
retrieval, weighted ranker, score contributions, search API and UI) **must not
start until the user approves it**. The approved scope and exit criteria are in
[phase-0-plan.md](phase-0-plan.md); product rules (no invented sources,
preserved `retrieved_at`, separation of source facts, estimates, and AI content)
continue to apply.
