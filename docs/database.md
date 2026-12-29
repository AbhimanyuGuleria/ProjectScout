# Database Design

**Status:** Design baseline. Phase 1 installs only the `vector` extension and
verifies connectivity. Tables and migrations are Phase 2 work.

## 1. Platform and Conventions

- **Engine:** PostgreSQL 16 with the `pgvector` extension.
- **Local image:** `pgvector/pgvector:pg16`.
- **Vector size:** `vector(384)` for `BAAI/bge-small-en-v1.5`.
- **Extension initialization:** `infra/postgres/init/001_extensions.sql` runs
  once on a fresh Docker volume and executes
  `CREATE EXTENSION IF NOT EXISTS vector;`.
- **Primary keys:** UUIDs generated with PostgreSQL 16's built-in
  `gen_random_uuid()`; the `pgcrypto` extension is not required.
- **Timestamps:** `timestamptz` in UTC. Source records also retain the
  source-reported update time separately from `retrieved_at`.
- **Case-insensitive identifiers:** enforce with normalized columns or unique
  indexes on `lower(...)` as needed; avoid a `citext` dependency.
- **JSON:** reserved for raw source payloads and flexible metadata, validated
  at the application boundary with Pydantic.
- **Migrations:** Alembic from Phase 2 onward. Schema changes must be reversible
  and reviewed through migrations, not automatic table creation at startup.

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
    project_comparisons ||--|{ comparison_projects : contains
```

Canonical source file: [`diagrams/er.mmd`](diagrams/er.mmd).

## 3. Planned Tables

### Identity and profile

| Table | Purpose |
| --- | --- |
| `users` | Account identity, normalized email, password hash, status, timestamps. |
| `auth_sessions` | Server-side session records backing `HttpOnly` session cookies; stores hashed token/ID, expiry, revocation, and limited client metadata. |
| `auth_tokens` | Single-use, expiring tokens for email verification, password reset, or similar flows; stored hashed. |
| `student_profiles` | Academic branch/specialization, study level, goals, and constraints such as preferred difficulty, duration, hardware, and project type. |
| `user_skills` | Student's self-declared skills and proficiency/evidence status. |
| `user_domains` | Student's interests or preferred domains. |

### Taxonomy

| Table | Purpose |
| --- | --- |
| `academic_branches` | Canonical branch names (for example, Computer Science, Electronics). |
| `specializations` | Sub-branches belonging to an academic branch. |
| `domains` | Subject/application domains used for profile matching and project classification. |
| `categories` | Project types (for example, research, application, tooling, benchmark) used in ranking and filtering. |
| `skills` | Canonical skills/technologies used by students and projects. |
| `branch_domains` | Many-to-many mapping between branches and relevant domains. |
| `specialization_domains` | Many-to-many mapping between specializations and relevant domains. |

### Projects and provenance

| Table | Purpose |
| --- | --- |
| `projects` | Normalized canonical project/paper/dataset record shown to users; holds source facts plus clearly separated derived fields. |
| `project_sources` | One row per source occurrence: source name, external ID, source URL, `retrieved_at`, source-reported timestamps, attribution metadata, and raw payload. A project may be backed by multiple sources. |
| `project_embeddings` | Embedding vectors for a project, with model name, dimension, and creation metadata; `vector(384)` for `BAAI/bge-small-en-v1.5`. |
| `project_technologies` | Project-to-skill/technology links, with derivation method/confidence where inferred. |
| `project_domains` | Project-to-domain classification, with derivation metadata. |
| `project_categories` | Project-to-category classification, with derivation metadata. |

### Search, personalization, and generation

| Table | Purpose |
| --- | --- |
| `search_queries` | Saved query text, normalized filters/constraints, embedding/model version, and timestamps for each search. |
| `search_results` | Ranked result rows per query with rank position and stored score contributions for explainability. |
| `saved_projects` | User bookmarks, unique per user/project. |
| `project_views` | View history used for dashboard recency and optional signals. |
| `project_comparisons` | A comparison owned by a user, including request parameters and created time. |
| `comparison_projects` | Ordered junction table of projects included in a comparison. |
| `generated_roadmaps` | Evidence-grounded learning roadmaps for a user and target project, including validated structured content, provider/model, status, and version metadata. |
| `analysis_reports` | Fit/gap/analysis reports for a user and project, including validated structured output, provider/model, and evidence references. |

### Platform operations

| Table | Purpose |
| --- | --- |
| `jobs` | Durable background jobs: type, payload, status, priority, attempts, lease/lock metadata, `run_at`, result/error, timestamps. Claimed with `FOR UPDATE SKIP LOCKED`. |
| `connector_cache` | Cached source API responses keyed by connector, resource, and parameters to reduce calls and respect rate limits. |
| `rate_limit_counters` | Counters/windows for auth, search, AI, and other sensitive endpoints. |

## 4. Constraints and Indexing Plan

- Unique source identity on `project_sources(source, external_id)` to prevent
  duplicate ingestion from the same source; index `project_sources(project_id)`
  and source URL lookups.
- Composite primary keys on join tables such as `saved_projects`,
  `comparison_projects`, `branch_domains`, `specialization_domains`,
  `user_skills`, and `user_domains`.
- Unique `(project_id, model)` on `project_embeddings` (or equivalent embedding
  version key) so one active vector exists per model per project.
- HNSW index on `project_embeddings.embedding` using `vector_cosine_ops` for
  cosine candidate retrieval.
- PostgreSQL full-text search: a maintained `tsvector` column on `projects`
  (generated or trigger-maintained) with a GIN index. Final column and
  weighting configuration is set in Phase 2/5 after migration review.
- B-tree indexes on foreign keys, `jobs(status, run_at, priority)`,
  `connector_cache` expiry, and `rate_limit_counters` window keys.
- Owner-scoped unique constraints such as `saved_projects(user_id, project_id)`
  and `comparison_projects(comparison_id, project_id)`.

## 5. Provenance and Information Separation

| Layer | Examples | Storage rule |
| --- | --- | --- |
| **Source facts** | Repository title, description, stars, paper authors, arXiv ID, Hugging Face model/dataset card metadata, source URL | Stored from source payloads with source name, external ID, source URL, and `retrieved_at`; never overwritten by AI output. |
| **Heuristic estimates** | Difficulty level, estimated duration range, hardware needs, inferred technology/domain/category tags | Stored separately from source facts with derivation method and confidence; editable/recomputable. |
| **AI-generated content** | Comparison narrative, gap analysis, roadmap | Stored in generation/report tables with provider/model/prompt version, evidence references, and validation status. Never treated as source fact. |

### URL policy

- External URLs exist only on source records created by connectors from actual
  source API responses.
- AI output schemas have no URL fields: they may cite stored evidence IDs, and
  the API/UI resolves links by querying the database.
- Derived analysis records must not contain generated external links.

## 6. Data Lifecycle Notes

- Deleting a user should cascade or anonymize owned profile/personalization rows
  according to the Phase 2 privacy design; shared taxonomy and project records
  remain.
- Source payloads in `project_sources` may be pruned or refreshed by connector
  policy while preserving attribution and the latest `retrieved_at`.
- Connector cache entries and old jobs need retention/cleanup policies in later
  phases.
- Phase 1 performs no schema creation beyond `CREATE EXTENSION IF NOT EXISTS vector`
  and has no migration history yet.
