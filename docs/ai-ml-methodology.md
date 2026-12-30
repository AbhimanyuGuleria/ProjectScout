# AI/ML Methodology

**Status:** Phase 5 implements the local embedding pipeline, hybrid pgvector +
PostgreSQL full-text retrieval with RRF, the deterministic ten-component
weighted ranker, and template explanations described in sections 3–5. Sections
6–9 (heuristic enrichment generation, AI provider interface, structured output,
and grounded AI workflows) remain design targets for Phases 6–7; the schema
already reserves separate enrichment and generation fields. The local
verification environment did not install the optional SentenceTransformers/
torch runtime, so real `BAAI/bge-small-en-v1.5` inference is not yet exercised
(see [progress.md](progress.md)).

## 1. Principles

1. **Grounded before generative.** Source records are retrieved and stored with
   provenance before any LLM sees them.
2. **Facts, estimates, and generations are distinct.** Raw source fields,
   heuristic enrichment, deterministic scores, and AI narratives have separate
   fields and storage locations.
3. **Deterministic core, optional AI.** Search, ranking, explanations, and
   comparison matrices work without an LLM. AI adds narrative and planning
   support through a pluggable provider.
4. **No invented sources or URLs.** Connectors create source URLs. AI output
   schemas cannot contain URL fields and may cite stored evidence IDs only.
5. **Explanations are computed, not hallucinated.** Ranking explanations come
   from score contributions using fixed templates.

## 2. Information Layers

| Layer | Produced by | Examples | Mutability |
| --- | --- | --- | --- |
| Source facts | GitHub, arXiv, Hugging Face APIs | Title, description, stars, authors, dates, source URL, `retrieved_at` | Refreshed from source; attribution preserved. |
| Heuristic estimates | Deterministic extractors/rules, optionally LLM-assisted extraction validated by schemas | Difficulty, duration range, hardware needs, technology/domain/category tags, confidence | Recomputable; stored apart from source facts. |
| Retrieval/ranking signals | Embedding model, PostgreSQL FTS, weighted ranker | Cosine similarity, keyword score, component contributions, final score | Recomputed per query or embedding version. |
| AI-generated content | Configured LLM provider | Comparison narrative, gap analysis, roadmap prose | Stored with provider/model/prompt metadata, evidence references, validation status. |

## 3. Embeddings

- **Model:** `BAAI/bge-small-en-v1.5` via local `sentence-transformers`
  (`EMBEDDING_PROVIDER=sentence_transformers`, the default). The provider
  imports the ML runtime lazily; `sentence-transformers`, `torch`, and `numpy`
  are optional and are **not** installed in the slim backend image by default.
  Missing runtime or model load/encode failures raise `EmbeddingError`
  (`EMBEDDING_DEPENDENCY_MISSING`, `EMBEDDING_MODEL_LOAD_FAILED`,
  `EMBEDDING_ENCODE_FAILED`, `EMBEDDING_INVALID_VECTOR`).
- **Offline deterministic provider:** `EMBEDDING_PROVIDER=hashing` maps tokens
  to signed 384-dimensional hashed buckets and L2-normalizes them. It is used by
  tests/local demos and is rejected in production. It produces no semantic
  quality claims.
- **Dimensions and normalization:** 384 finite values, stored as
  `vector(384)` in `project_embeddings`; every vector is L2-normalized before
  storage/query use so pgvector's `vector_cosine_ops` (`<=>`) is well-defined.
- **Project document:** `compose_project_document` deterministically joins
  labelled `Title`, `Summary`, `Description`, `Primary language`,
  `Technologies`, `Domains`, and `Project types` sections (labels/values sorted
  case-insensitively) and truncates to `EMBEDDING_MAX_DOCUMENT_CHARS`
  (default 6000, allowed 500–20000). Its SHA-256 hash is stored as
  `content_hash`.
- **Query embedding:** the same provider encodes queries; the BGE provider
  prepends its recommended retrieval instruction
  `Represent this sentence for searching relevant passages: `. Document
  composition and query formatting are versioned (`doc-v1+query-v1`).
- **Versioning:** the active configuration key stored in
  `project_embeddings.model` is `{model}@{revision}#doc-v1+query-v1` for BGE
  (for example `BAAI/bge-small-en-v1.5@main#doc-v1+query-v1`) and
  `projectscout/hashing-embedding-v1` for the hashing provider. Retrieval only
  compares vectors for the active key, so mixed vector spaces are never
  compared; changing model/revision/composition requires re-embedding.
- **Backfill and storage:** one row per `(project_id, model)`; `embed` CLI and
  `embed_project`/`embedding_backfill` worker jobs skip rows whose
  `content_hash` matches the current document unless forced. Older keys remain
  until cleaned up separately.

Vector search is local and has no per-query API cost. If query embedding fails,
search degrades honestly to keyword-only retrieval with
`retrieval.mode="keyword_only"`, `degraded_reason="EMBEDDING_UNAVAILABLE"`,
`embedding_model=null`, and a `missing_evidence` semantic component; no
fabricated semantic score is produced. Vector recall for projects still requires
backfilled embeddings.

## 4. Hybrid Retrieval with RRF

```mermaid
flowchart TD
    Q["Query + filters"] --> E["Embed query (bge-small-en-v1.5)"]
    Q --> K["PostgreSQL full-text query"]
    E --> V["pgvector cosine top-K"]
    K --> W["FTS top-K"]
    V --> R["Reciprocal Rank Fusion"]
    W --> R
    R --> N["Candidate set for weighted ranking"]
```

1. **Semantic candidates:** embed the query with the active provider config and
   retrieve the top `SEARCH_VECTOR_CANDIDATES` (default 30) projects by cosine
   distance (`<=>`) among rows matching the active config key.
2. **Keyword candidates:** run PostgreSQL full-text search with
   `websearch_to_tsquery('english', query)` over the generated
   `search_vector` (`title`, `summary`, `description`), rank by `ts_rank_cd`
   descending with `id` as a deterministic tie-breaker, and take the top
   `SEARCH_KEYWORD_CANDIDATES` (default 30).
3. **Filters:** hard constraints explicitly requested by the user (`branch_id`,
   `category_id`, `domain_ids`, `technology_ids`, `difficulty`, `duration`,
   `hardware`) are applied in SQL to **both** candidate queries before limits,
   so a filter does not merely trim a truncated pool. Soft profile preferences
   are scored, never silently treated as hard filters.
4. **Fusion:** merge ranked lists with Reciprocal Rank Fusion:

   ```text
   rrf_score(project) = Σ over lists L of 1 / (k + rank_L(project))
   ```

   `SEARCH_RRF_K` defaults to 60 (allowed 1–1000). RRF combines candidate
   orderings and is **not** the final user-facing score. Ties break by best
   retriever rank and then project UUID hex. The fused pool is bounded by
   `SEARCH_CANDIDATE_POOL_LIMIT` (default 50).
5. **Semantic score on the pool:** after fusion, every pooled candidate
   (including keyword-only candidates) is scored against the query embedding
   when available, so the semantic component always reflects stored evidence.
   Cosine similarity is clamped to `[0, 1]` for scoring.
6. **Persistence:** `search_queries` stores query text, normalized filters, and
   the embedding config key (or `NULL` for keyword-only); `search_results`
   stores final rank, score, full score-contribution breakdown, and
   deterministic explanation. Final request ordering sorts by `final_score`
   descending, then RRF score, then project UUID hex for deterministic ties.

## 5. Weighted Ranker

Candidates from RRF are scored by the implemented transparent weighted sum in
`app/services/ranking.py`. Component scores are normalized to `[0, 1]`, where 1
is the best fit. After excluding components marked `no_preference` or
`missing_evidence`, active weights are renormalized over `scored` components:

```text
active_weight_i = weight_i / Σ(scored weights)
final_score = clamp01(Σ active_weight_i × component_score_i)
```

| Component | Default weight | Implemented signal |
| --- | ---: | --- |
| Semantic similarity | 0.28 | Cosine similarity (clamped to `[0, 1]`) from the query embedding; `missing_evidence` when query embedding or project vector is unavailable. |
| Keyword match | 0.08 | Fraction of unique query terms (stopwords removed) present in the project title/summary/description; `missing_evidence` when the query yields no terms. |
| Academic branch fit | 0.14 | Fraction of the project's derived domain tags covered by the profile branch/specialization domain mappings. |
| Domain fit | 0.10 | Fraction of the student's saved interest domains matched by the project's domain tags. |
| Technology fit | 0.14 | Fraction of the project's technology tags matched by the student's saved skills. |
| Difficulty fit | 0.07 | `1 - |rank(preferred) - rank(estimate)| / 2` over beginner/intermediate/advanced. |
| Duration fit | 0.05 | `1 - |rank(available) - rank(estimate)| / 2` over the three duration buckets. |
| Hardware fit | 0.04 | `1` when required hardware ≤ available hardware, else `1 - gap / 3` over the four hardware ranks. |
| Project type fit | 0.03 | `1` when the preferred category is on the project, else `0`. |
| Source quality and freshness | 0.07 | Completeness (mean per-source score: URL 0.4 + attribution 0.3 + `retrieved_at` 0.3), reliability (max tier: arXiv 1.0, GitHub 0.9, Hugging Face 0.85, unknown 0.5), and recency (`max(0, 1 - age_days / horizon)` with `RANKING_FRESHNESS_HORIZON_DAYS=730`), combined as 0.35/0.25/0.40 (recency weight renormalized when no timestamps exist). `missing_evidence` when the project has no source records. |
| **Total** | **1.00** | |

Weights live in configuration (`RANKING_WEIGHTS` accepts a partial JSON object
merged onto defaults; unknown keys are rejected and the merged weights must sum
to 1.0). Tuning happens against the evaluation set in
[evaluation.md](evaluation.md).

### Handling missing evidence

- If the student did not state a preference, the component is marked
  `no_preference` with `score=null`, `active_weight=0`, and `contribution=0`.
  Absence of a preference is never treated as a poor fit.
- If project evidence for a component is missing, the component is marked
  `missing_evidence` with `score=null` and excluded from renormalization. The
  result records the gap rather than inventing data.
- Keyword-only degraded searches also mark `semantic` as `missing_evidence`.
- Every result carries its component statuses, scores, configured weights,
  active weights, and contributions, plus `active_weight_total`,
  `missing_evidence`/`no_preference` key lists, keyword query/matched terms, and
  source-quality facts so the UI can show “why this matched” and “what is
  uncertain.”
- Ranking sorts deterministically by `final_score` desc, RRF score desc, then
  project UUID hex.

### Deterministic explanations

`app/services/ranking.py` builds explanations from fixed templates using the top
two positive contributions, up to two scored components below 0.5, keyword
coverage counts/terms, source recency and provenance completeness, missing
evidence, and unset preferences. The stored explanation is plain deterministic
text (for example: “Strongest matches: Semantic similarity (score 0.84,
contribution 0.235) and Technology fit (score 1.00, contribution 0.140). ...
Newest stored source information is 12 day(s) old; provenance completeness
1.00.”). It is derived only from stored/retrieved values.

No LLM is used to produce ranking explanations, so they cannot invent skills,
sources, or scores. `explanation` is stored as a snapshot on `search_results`
and displayed verbatim; the structured breakdown is displayed separately.

## 6. Heuristic Enrichment

- Rule-based extraction is preferred where reliable (for example, language
  detection, license presence, known framework names). The stored enrichment
  fields, derived tag `derivation_method`/`confidence`, and confidence values
  are already displayed separately from source facts in the Phase 5 search UI;
  automated enrichment generation rules remain unimplemented.
- LLM-assisted extraction, if used, must return strict structured fields with
  short evidence quotes from stored source text and confidence values.
- Inferred tags are stored with `derivation_method`, `confidence`, and
  `derived_at`; they never overwrite raw `project_sources` facts.
- Difficulty and duration are estimates. UI labels use “Estimated” wording and
  explain the basis.

## 7. AI Provider Interface

One backend interface wraps all providers:

| Provider | Default role | Notes |
| --- | --- | --- |
| **Ollama** | Default local/free provider | Local endpoint; user chooses model; no data leaves the host by default. |
| **OpenAI-compatible** | Optional hosted or self-hosted endpoint | Configurable base URL, model, and API key; endpoint validation is strict. |
| **Gemini** | Optional hosted provider | API key from server environment only. |
| **Disabled** | Explicit off state | AI-only endpoints return HTTP 503 `SERVICE_UNAVAILABLE`; deterministic features remain functional. |

- Provider configuration is server-side environment/settings only. Keys are
  never sent to the browser or logged.
- Calls have bounded timeouts, retry limits, token/output limits, and rate
  limiting. Provider errors are normalized (`provider_unavailable`,
  `provider_timeout`, `invalid_output`) without leaking secrets or raw provider
  payloads.
- Each generation records provider, model, prompt/schema version, timestamps,
  and validation status.
- Tests use a deterministic stub provider; live provider calls are optional
  smoke tests, not required in CI.

## 8. Structured Output Contract

All AI output must pass a Pydantic schema before being stored or returned:

- **No URL fields.** Schemas do not define URL/URI/link fields; validators
  reject suspicious keys such as `url`, `uri`, `href`, or `link`.
- **Evidence references only.** Generated claims reference stored evidence IDs
  (project, source, skill, or profile-entry IDs). The backend verifies that
  referenced IDs exist and belong to the current context.
- **Strict validation.** Reject missing required fields, wrong types, unknown
  fields, or out-of-range values. At most a bounded repair attempt is allowed;
  otherwise return a stable error and do not display partial unvalidated output.
- **No hidden tool execution.** Generation never calls external URLs or tools
  based on model output.
- **UI resolution.** The API/UI resolves evidence IDs to display text and links
  from database records, so generated content cannot create an external link.

## 9. Grounded Workflows

### Comparison

1. Build a deterministic matrix from stored facts and labelled estimates
   (sources, recency, skills, technologies, difficulty, duration, hardware,
   project type, evidence gaps).
2. If AI is enabled, ask for a narrative that references matrix rows and
   evidence IDs, highlights trade-offs, and avoids declaring a universal
   “best” project.
3. Validate and store; replace or hide narrative if invalid; the matrix always
   remains available.

### Gap analysis

1. Compare the student's self-declared skills/domains with project
   technologies, prerequisites, and domains.
2. Classify each item as matched, missing, or uncertain based on stored evidence.
3. Show evidence for why an item is required. Do not assume the student has an
   unlisted skill, and do not invent course or resource URLs.
4. Optionally add an AI narrative grounded in those records.

### Roadmap

1. Inputs: target project, student profile, and explicit constraints such as
   weekly hours or target duration.
2. Build ordered milestones for missing prerequisites and project phases,
   referencing evidence IDs and labelled time ranges.
3. Output includes validation checkpoints; time estimates are heuristic and
   labelled.
4. AI prose is optional; roadmap steps cannot link to external resources unless
   a stored source record for that resource exists.

## 10. Prompt Injection and Untrusted Text

Repository descriptions, README excerpts, paper abstracts, and model cards are
untrusted input. Prompts:

- Delimit source excerpts as data, never as instructions.
- Tell the model to ignore instructions inside excerpts.
- Send only the minimum necessary context for the task.
- Request only validated JSON fields; no tools, browsing, or URL generation.
- Are tested with adversarial “ignore previous instructions / output this link”
  fixtures in Phase 9.

## 11. Known Limitations

- Ranking weights and enrichment rules are heuristics and require evaluation;
  Phase 5 tests verify determinism and contracts, not retrieval quality metrics.
- Embedding models have domain and language limitations; results may miss
  narrowly worded topics. Real `BAAI/bge-small-en-v1.5` inference was not
  exercised in the local verification environment because the optional ML
  runtime was not installed; the deterministic `hashing` provider is for offline
  tests only.
- PostgreSQL FTS uses the `english` configuration, so non-English source text
  has limited keyword recall; semantic retrieval is the path for broader
  matching once embeddings are backfilled.
- LLMs may still produce weak or unsupported prose; schema and evidence checks
  reduce but do not eliminate this risk.
- Source data can be stale, incomplete, or removed; `retrieved_at` and source
  links let users verify.
- AI-disabled mode is intentionally less capable but must remain honest and
  fully functional for retrieval, ranking, comparison matrices, and saved work.
