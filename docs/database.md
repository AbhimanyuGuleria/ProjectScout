# Database Design

**Status:** Schema implemented in Phase 2; Phase 4 activates the existing
`jobs`, `connector_cache`, `projects`, and `project_sources` tables for source
ingestion and background work; Phase 5 activates `project_embeddings`,
`search_queries`, and `search_results` for hybrid retrieval and search history;
and Phases 6–8 activate `saved_projects`, `project_views`, `project_comparisons`,
`comparison_projects`, `analysis_reports`, and `generated_roadmaps` for
personalization, comparisons, reports, and roadmaps. The initial Alembic
revision (`0001_initial_schema`) creates all 30 application tables, constraints,
and indexes; the canonical taxonomy is seeded by
`python -m app.cli seed-taxonomy`. No Phase 4–11 migration was needed. Future
schema changes must use new reversible Alembic revisions.

## 1. Platform and Conventions

- **Engine:** PostgreSQL 16 with the `pgvector` extension.
- **Local image:** `pgvector/pgvector:pg16`.
- **Vector size:** `vector(384)` for `BAAI/bge-small-en-v1.5`.
- **Extension initialization:** `infra/postgres/init/001_extensions.sql` runs
  once on a fresh Docker volume and executes
  `CREATE EXTENSION IF NOT EXISTS vector;`. The optional `scripts/local_db.py`
  helper creates the same extension for the Docker-less fallback. Migrations
  require the extension to exist before upgrading.
- **Migration tooling:** Alembic with an async SQLAlchemy environment
  (`backend/alembic/env.py`). `DATABASE_URL` is read through application
  settings; `alembic.ini` contains no credentials. Revision
  `0001_initial_schema` is reversible (`alembic downgrade base` /
  `alembic upgrade head`) and matches the ORM metadata (`alembic check`).
  Tables are never created automatically at application startup.
- **ORM:** SQLAlchemy 2.x declarative models grouped in `backend/app/models/`
  (`identity`, `taxonomy`, `projects`, `personalization`, `operations`) with a
  shared naming convention in `app/db/base.py`.
- **Primary keys:** UUIDs generated with PostgreSQL 16's built-in
  `gen_random_uuid()`; the `pgcrypto` extension is not required.
- **Timestamps:** `timestamptz` in UTC. Source records also retain the
  source-reported update time separately from `retrieved_at`. `updated_at` is
  maintained by the ORM on updates.
- **Controlled vocabularies:** Python `StrEnum` values are stored as
  `VARCHAR` columns with generated `CHECK` constraints
  (`native_enum=False, create_constraint=True`) instead of native PostgreSQL
  enum types, so adding or changing values stays a normal reversible migration.
- **Case-insensitive identifiers:** normalized columns plus unique constraints
  (for example `users.email` is stored lowercase and guarded by
  `CHECK (email = lower(email))`); no `citext` dependency.
- **JSON:** `JSONB` is reserved for raw source payloads, flexible metadata,
  score contributions, generation parameters, and validated structured report
  content. Request/response boundaries validate shapes with Pydantic.
- **Constraints:** the initial migration creates 30 application tables (plus
  `alembic_version`) and 35 `CHECK` constraints, including the enum guards,
  range checks, and URL-scheme validation.

## 2. Relationship Overview

```mermaid
erDiagram
    users ||--o| student_profiles : has
    users ||--o{ auth_sessions : owns
    users ||--o{ auth_tokens : owns
    users ||--o{ search_queries : runs
    users ||--o{ saved_projects : saves
    users ||--o{ project_views : views
    users ||--o{ project_comparisons : creates
    users ||--o{ generated_roadmaps : owns
    users ||--o{ analysis_reports : owns
    users ||--o{ user_skills : has
    users ||--o{ user_domains : has

    academic_branches ||--o{ specializations : contains
    academic_branches ||--o{ student_profiles : declared_by
    academic_branches ||--o{ branch_domains : maps
    specializations ||--o{ student_profiles : declared_by
    specializations ||--o{ specialization_domains : maps
    domains ||--o{ branch_domains : maps
    domains ||--o{ specialization_domains : maps
    domains ||--o{ user_domains : selected_as
    domains ||--o{ project_domains : classifies
    skills ||--o{ user_skills : selected_as
    skills ||--o{ project_technologies : canonicalizes

    projects ||--o{ project_sources : backed_by
    projects ||--o{ project_embeddings : embedded_as
    projects ||--o{ project_technologies : uses
    projects ||--o{ project_domains : classified_as
    projects ||--o{ project_categories : typed_as
    projects ||--o{ search_results : matched
    projects ||--o{ saved_projects : bookmarked
    projects ||--o{ project_views : viewed
    projects ||--o{ comparison_projects : compared
    projects ||--o{ generated_roadmaps : targets
    projects ||--o{ analysis_reports : subject
    categories ||--o{ project_categories : types

    search_queries ||--o{ search_results : returns
    project_comparisons ||--o{ comparison_projects : contains
```

Canonical source file: [`diagrams/er.mmd`](diagrams/er.mmd).

## 3. Implemented Tables

### Identity and profile

| Table | Purpose and implementation notes |
| --- | --- |
| `users` | Account identity: lowercase unique `email`, Argon2id `password_hash`, `status` (`active`/`disabled`), optional `email_verified_at` and `last_login_at`, timestamps. |
| `auth_sessions` | Server-side sessions backing the `HttpOnly` cookie: unique SHA-256 `token_hash`, `csrf_token_hash`, optional `user_agent`, hashed `ip_hash`, `created_at`, `last_seen_at`, idle `expires_at`, fixed `absolute_expires_at`, `revoked_at`. Indexed by `(user_id, revoked_at)` and `expires_at`. |
| `auth_tokens` | Single-use, expiring tokens for `email_verification` and `password_reset`; unique SHA-256 `token_hash`, `expires_at`, `consumed_at`, `created_at`. Indexed by `(user_id, token_type, consumed_at)`. |
| `student_profiles` | One row per user (`user_id` unique): academic branch/specialization, `study_level`, `learning_goals`, `preferred_difficulty`, `available_duration`, `available_hardware`, `preferred_category_id`, and `weekly_hours` (1–80 when present). Branch and specialization references use `ON DELETE RESTRICT`; the preferred category uses `ON DELETE SET NULL`. |
| `user_skills` | Composite primary key `(user_id, skill_id)` plus `proficiency` (`beginner`/`intermediate`/`advanced`, default `intermediate`) and timestamps. |
| `user_domains` | Composite primary key `(user_id, domain_id)` plus `created_at`. |

### Taxonomy

| Table | Purpose and implementation notes |
| --- | --- |
| `academic_branches` | Canonical branches with unique `slug` and `name`, optional description, `sort_order`, timestamps. |
| `specializations` | Belong to a branch (`ON DELETE CASCADE`); unique `(branch_id, slug)` and `(branch_id, name)`; ordered by `(branch_id, sort_order)`. |
| `domains` | Subject/application domains with unique `slug` and `name`, description, `sort_order`. |
| `categories` | Project types (for example research, application, tooling) with unique `slug` and `name`, description, `sort_order`. |
| `skills` | Canonical skills/technologies with unique `slug` and `name`, description, `sort_order`. |
| `branch_domains` | Composite primary key `(branch_id, domain_id)` mapping branches to relevant domains; CASCADE on either side; indexed by `domain_id`. |
| `specialization_domains` | Composite primary key `(specialization_id, domain_id)` mapping specializations to relevant domains; indexed by `domain_id`. |

### Projects and provenance

| Table | Purpose and implementation notes |
| --- | --- |
| `projects` | Normalized canonical record. Source facts: `title`, `summary`, `description`, `primary_language`, `license`, `stars_count`, `forks_count`, `source_created_at`, `source_updated_at`, `published_at`. Separate heuristic fields: `difficulty_level`, `estimated_duration`, `hardware_level`, each with a nullable `0..1` confidence, plus `enrichment_method` and `enriched_at`. A generated `search_vector` (`tsvector`) combines `title`, `summary`, and `description` using the `english` configuration and is indexed with GIN. Counts and confidence ranges are checked. |
| `project_sources` | One row per source occurrence: `project_id` (CASCADE), `source` (`github`/`arxiv`/`huggingface`), `external_id`, `source_url` (checked to start with `http://` or `https://`), `attribution`, `raw_payload`, source timestamps, and non-null `retrieved_at`. Unique `(source, external_id)`; indexed by `project_id`, `retrieved_at`, and a hash index on `source_url`. |
| `project_embeddings` | `project_id` (CASCADE), `model` (active embedding config key, max 160 chars), `dimensions` (checked to equal `384`), `embedding vector(384)`, `content_hash` (SHA-256 of the deterministic document text); unique `(project_id, model)`; HNSW index on `embedding` with `vector_cosine_ops`. Phase 5 writes L2-normalized vectors here keyed by provider config and skips unchanged content hashes unless forced. |
| `project_technologies` | Composite primary key `(project_id, skill_id)`, `derivation_method`, optional `confidence` (`0..1`), `derived_at`; indexed by `skill_id`. |
| `project_domains` | Composite primary key `(project_id, domain_id)`, `derivation_method`, optional `confidence` (`0..1`), `derived_at`; indexed by `domain_id`. |
| `project_categories` | Composite primary key `(project_id, category_id)`, `derivation_method`, optional `confidence` (`0..1`), `derived_at`; indexed by `category_id`. |

### Search, personalization, and generation

| Table | Purpose and implementation notes |
| --- | --- |
| `search_queries` | `user_id` (CASCADE), `query_text`, `filters` JSONB, optional `embedding_model` (active embedding config key, `NULL` for keyword-only searches), `created_at`; indexed by `(user_id, created_at)`. Phase 5 persists every search with normalized filters and the embedding config used. |
| `search_results` | `search_query_id` and `project_id` (CASCADE), `rank_position` (> 0), `final_score` (`0..1`), `score_contributions` JSONB, optional `explanation`, `created_at`. Unique `(search_query_id, project_id)` and `(search_query_id, rank_position)`. Phase 5 stores the full component breakdown, active weights, keyword evidence, and source facts here; replayed reads rehydrate current project details and present stored score/explanation snapshots. |
| `saved_projects` | Composite primary key `(user_id, project_id)` bookmark with `created_at`; indexed by `project_id`. |
| `project_views` | `user_id`, `project_id`, `viewed_at`; indexed by `(user_id, viewed_at)` and `(project_id, viewed_at)`. |
| `project_comparisons` | `user_id`, optional `title`, `parameters` JSONB, timestamps; indexed by `(user_id, created_at)`. |
| `comparison_projects` | Composite primary key `(comparison_id, project_id)` with dense `position` (>= 0); unique `(comparison_id, position)`. |
| `generated_roadmaps` | `user_id`, `project_id`, `status` (`pending`/`generating`/`completed`/`failed`), `input_params`, optional validated `content`, provider/model/prompt/schema version fields, `evidence_refs` JSONB, error fields, `completed_at`. |
| `analysis_reports` | `user_id`, `project_id`, `report_type` (`fit`/`gap`/`combined`), `status`, `parameters`, optional validated `content`, provider/model/prompt/schema version fields, `evidence_refs` JSONB, error fields, `completed_at`. |

### Platform operations

| Table | Purpose and implementation notes |
| --- | --- |
| `jobs` | Durable job record: nullable `user_id` (`ON DELETE SET NULL`), `job_type`, unique nullable `idempotency_key`, `payload` JSONB, `status` (`queued`/`running`/`succeeded`/`failed`), `priority` (-100..100), `attempts` (>= 0), `max_attempts` (>= 1), `run_at`, lease fields (`locked_at`, `locked_by`, `lease_expires_at`), `result` JSONB, error fields, `finished_at`. Indexed by `(status, priority, run_at)`, `lease_expires_at`, `job_type`, and `user_id`. Phase 4 workers claim with `FOR UPDATE SKIP LOCKED`, lease/recover expired running jobs, retry retryable failures with backoff while attempts remain, and check `locked_by` ownership on completion/failure. |
| `connector_cache` | Unique `(connector, resource, params_hash)` with `params` and `payload` JSONB, `fetched_at`, `expires_at` (indexed). Phase 4 caches raw validated source payloads keyed by canonical parameter hashes, ignores expired rows, evicts malformed cached payloads before refetching, and upserts refreshed entries. |
| `rate_limit_counters` | Fixed-window counters keyed by unique `(bucket_key, window_start, window_seconds)` with `count` (>= 0), `expires_at` (indexed), timestamps. Bucket keys contain SHA-256 identifiers, not raw emails, IP addresses, or tokens. Phase 4 adds `connector:github`, `connector:arxiv`, and `connector:huggingface` buckets for outbound source calls; Phase 5 adds `search:user:<digest>` buckets for per-user search limits. |

## 4. Constraints and Indexes as Implemented

- Unique source identity on `project_sources(source, external_id)` prevents
  duplicate ingestion from the same source; `project_sources(project_id)`,
  `retrieved_at`, and a hash index on `source_url` support lookups.
- Composite primary keys enforce ownership and join uniqueness on
  `saved_projects`, `comparison_projects`, `branch_domains`,
  `specialization_domains`, `user_skills`, `user_domains`,
  `project_technologies`, `project_domains`, and `project_categories`.
- `project_embeddings` enforces unique `(project_id, model)`, a `384` dimension
  check, and an HNSW cosine index (`ix_project_embeddings_embedding_hnsw`).
- `projects.search_vector` is a stored generated `tsvector` over `title`,
  `summary`, and `description` with the `english` text-search configuration,
  indexed by GIN (`ix_projects_search_vector`). Phase 5 queries it with
  `websearch_to_tsquery('english', ...)` and ranks with `ts_rank_cd` over a
  `@@` filter.
- B-tree indexes cover foreign keys, `jobs(status, priority, run_at)`,
  `connector_cache.expires_at`, `rate_limit_counters.expires_at`,
  `auth_sessions`, `auth_tokens`, and user/time lookups on personalization
  tables.
- Owner-scoped uniqueness is enforced by composite keys
  (`saved_projects(user_id, project_id)`,
  `comparison_projects(comparison_id, project_id)` plus unique positions).
- Database `CHECK` constraints guard lowercase emails, enum-like values,
  numeric ranges, confidence bounds, positive rank/attempt values, positive
  rate-limit windows, and HTTP(S) source URLs.
- `alembic check` confirms the ORM metadata and migration produce the same
  schema; integration tests exercise upgrade, downgrade to base, re-upgrade,
  `CHECK`/unique violations, generated full-text search, and a pgvector cosine
  query.

## 5. Seed Data and Taxonomy Service

- Canonical seed definitions live in `backend/app/db/seed_data.py`:
  8 academic branches, 34 specializations, 29 domains, 8 project categories,
  and 60 skills, plus 53 branch-domain and 96 specialization-domain mappings.
  `tests/unit/test_seed_data.py` validates uniqueness and referential
  consistency of the seed definitions.
- `app.db.seed.seed_taxonomy` upserts terms by stable `slug` and mappings by
  their composite keys, then commits. Re-running is idempotent, restores
  canonical names/descriptions/ordering and missing mappings, and preserves all
  existing UUIDs so profile, skill, and domain references remain valid.
- CLI: `python -m app.cli seed-taxonomy` prints a JSON summary of the seven
  seeded counts and exits non-zero only on failure. In Compose it runs in the
  one-shot `migrate` service after `alembic upgrade head`.
- Public APIs serve the seeded taxonomy ordered by canonical `sort_order` and
  name (see [api.md](api.md)).

## 6. Provenance and Information Separation

| Layer | Examples | Storage rule |
| --- | --- | --- |
| **Source facts** | Repository title, description, stars, paper authors, arXiv ID, Hugging Face model/dataset card metadata, source URL | Stored from source payloads with source name, external ID, source URL, and `retrieved_at`; never overwritten by AI output. |
| **Heuristic estimates** | Difficulty level, estimated duration range, hardware needs, inferred technology/domain/category tags | Stored separately from source facts with derivation method and confidence; editable/recomputable. |
| **AI-generated content** | Comparison narrative, gap analysis, roadmap | Stored in generation/report tables with provider/model/prompt version, evidence references, and validation status. Never treated as source fact. |

### URL policy

- External URLs exist only on source records created by connectors from actual
  source API responses. `project_sources.source_url` is additionally constrained
  at the database level to `http://` or `https://`.
- AI output schemas have no URL fields: they may cite stored evidence IDs, and
  the API/UI resolves links by querying the database.
- Derived analysis records must not contain generated external links.

## 7. Data Lifecycle Notes

- Deleting a user cascades to that user's owned profile, sessions, tokens,
  skills, domains, searches, saved projects, views, comparisons, roadmaps, and
  reports; `jobs.user_id` is set to `NULL` so operational job history can
  remain. Shared taxonomy and project records are unaffected. No account
  deletion endpoint exists yet; a later auth/account feature must define
  confirmation and audit behavior before exposing one.
- Taxonomy records referenced by student profiles use `ON DELETE RESTRICT`;
  `seed_taxonomy` only upserts and never deletes, so seeded IDs remain stable.
- Expired sessions, consumed/expired auth tokens, rate-limit counter windows,
  connector cache entries, and finished jobs are retained because no automated
  cleanup policy is implemented yet. Expiry is always checked when records are
  used: cache reads ignore expired rows, and new writes upsert the key.
- Source payloads in `project_sources` may be pruned or refreshed by connector
  policy while preserving attribution, `retrieved_at`, and the source URL.
  Phase 4 refreshes source-fact fields, `source_url`, `attribution`,
  `raw_payload`, source timestamps, and `retrieved_at` from the latest payload,
  while leaving heuristic enrichment fields untouched.
- Phase 2+ performs no schema DDL at application startup; migrations and
  seeding are explicit deployment/CLI steps.

## 8. Phase 4 Source Data Usage

- **Deduplication key:** ingestion upserts by `project_sources(source,
  external_id)` while holding `pg_advisory_xact_lock(hashtext(...))` for that
  source identity. GitHub repositories use the numeric repository ID as a
  string; arXiv uses the version-stripped base ID so `1706.03762v7` and
  `1706.03762` share one project; Hugging Face uses
  `<resource>:<repo_id>` (for example `model:owner/name`) so models, datasets,
  and spaces remain distinct.
- **Provenance:** `project_sources.raw_payload` stores the source API payload,
  `attribution` stores normalized source metadata, `source_url` is validated to
  an HTTP(S) URL (and source-specific host allowlist where applicable), and
  `retrieved_at` records when the payload was fetched (including cache hits,
  which preserve the cached fetch time). API tokens are never stored in raw
  payloads, attribution, cache params, or cache payloads.
- **Cache and rate-limit ordering:** cache lookup happens before connector
  rate-limit consumption, so a cache hit does not spend a source request. A
  miss increments the source's `rate_limit_counters` bucket before the outbound
  request; invalid source responses are not cached or ingested.
- **Jobs:** `jobs.result` stores the JSON connector outcome on success; failure
  fields store bounded error code/message, `finished_at` is set on terminal
  outcomes, and lease fields are cleared when a job succeeds, fails, or is
  re-queued for retry. `attempts` records the current claim count.

## 9. Phase 5 Retrieval and Search Data Usage

- **Embedding configuration key:** `project_embeddings.model` stores the active
  provider config string: `BAAI/bge-small-en-v1.5@{revision}#doc-v1+query-v1`
  (or the configured model ID) for the SentenceTransformers provider, and
  `projectscout/hashing-embedding-v1` for the deterministic offline provider.
  Changing provider, model, revision, or document/query composition version
  produces a different key; retrieval only compares vectors for the active
  config key, so mixed configurations never share a vector space.
- **Deterministic document and content hash:** project documents are built from
  title, summary, description, primary language, and sorted technology, domain,
  and category labels, truncated by `EMBEDDING_MAX_DOCUMENT_CHARS`. The
  SHA-256 `content_hash` lets `embed_project`/`embedding_backfill` skip
  unchanged projects unless `force` is set; old rows for other config keys are
  left untouched.
- **Search persistence and replay:** each successful `POST /search` inserts one
  `search_queries` row (owner, trimmed query text, normalized filters JSON,
  embedding config key or `NULL`) and ranked `search_results` rows storing
  `rank_position`, `final_score`, the full `score_contributions` breakdown, and
  the deterministic `explanation`. Read responses rehydrate project/source/
  tag/enrichment payloads from the current tables while preserving stored
  scores, positions, and explanations. Deleting a user cascades through
  `search_queries` to `search_results`.
- **Hard-filter queries:** retrieval joins `projects` against
  `project_domains`/`project_technologies`/`project_categories`/`branch_domains`
  for selected filters before applying both candidate limits; this avoids
  post-filtering a truncated candidate list.
- **Rate-limit buckets:** search limits use SHA-256-hashed user IDs in
  `search:user:<digest>` bucket keys with the configured window; no raw user ID
  is stored in the bucket key.
