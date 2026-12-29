# AI/ML Methodology

**Status:** Design baseline for Phases 4–7. Phase 1 implements none of the
embedding, retrieval, ranking, or AI provider logic yet.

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

- **Model:** `BAAI/bge-small-en-v1.5` via local `SentenceTransformers` (optional
  Python dependency in the phase that adds embeddings).
- **Dimensions:** 384, stored as `vector(384)` in `project_embeddings`.
- **Normalization:** embeddings are L2-normalized so cosine similarity is
  well-defined and pgvector's `vector_cosine_ops` is used.
- **Project document:** a deterministic text composition from stored project
  facts and labelled derived fields (for example title, summary, tasks,
  technologies, domains). Source text is truncated deterministically by token or
  character budget.
- **Query embedding:** the same model and preprocessing configuration must embed
  queries and projects. Any query instruction recommended by the model card is
  versioned with the embedding configuration.
- **Versioning:** store model identifier and revision/config alongside vectors.
  Changing model or document composition requires re-embedding; mixed vector
  spaces are never compared.
- **Storage:** one active embedding per project and model configuration; older
  vectors can be archived or replaced via a migration/backfill job.

Vector search is local and has no per-query API cost. Keyword search remains
available if an embedding worker is backlogged, though vector results require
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

1. **Semantic candidates:** embed the query and retrieve top-K projects by
   cosine distance (`<=>`).
2. **Keyword candidates:** run PostgreSQL full-text search with
   `websearch_to_tsquery`/equivalent and rank with `ts_rank_cd` or configured
   variant.
3. **Fusion:** merge ranked lists with Reciprocal Rank Fusion:

   ```text
   rrf_score(project) = Σ over lists L of 1 / (k + rank_L(project))
   ```

   `k` is configurable (default value set and tested in Phase 5). RRF combines
   candidate orderings; it is **not** the final user-facing score.
4. **Filters:** hard constraints explicitly requested by the user (for example
   a required project type) may exclude candidates before or after retrieval.
   Soft preferences are scored, never silently treated as hard filters.
5. **Candidate pool:** bounded top-N per retriever and after fusion to keep
   ranking and database work predictable.
6. **Persistence:** `search_queries` stores query text, normalized constraints,
   and embedding configuration; `search_results` stores final order and score
   contributions.

## 5. Weighted Ranker

Candidates from RRF are scored by a transparent weighted sum. Component scores
are normalized to `[0, 1]`, where 1 is the best fit.

```text
final_score = Σ (weight_i × component_score_i)
```

| Component | Weight | Signal |
| --- | ---: | --- |
| Semantic similarity | 0.28 | Normalized cosine similarity from query embedding. |
| Keyword match | 0.08 | Normalized full-text relevance / query-term coverage. |
| Academic branch fit | 0.14 | Profile branch (and specialization) affinity to project domains via taxonomy mappings. |
| Domain fit | 0.10 | Overlap between student domain interests and project domain tags. |
| Technology fit | 0.14 | Overlap between student skills and project technologies/requirements. |
| Difficulty fit | 0.07 | Agreement between preferred difficulty and heuristic difficulty estimate. |
| Duration fit | 0.05 | Agreement between available time and heuristic duration range. |
| Hardware fit | 0.04 | Compatibility between available hardware and heuristic hardware needs. |
| Project type fit | 0.03 | Match between preferred category/project type and project category. |
| Source quality and freshness | 0.07 | Provenance completeness, source reliability tier, and recency using source timestamps and `retrieved_at`. |
| **Total** | **1.00** | |

### Handling missing evidence

- If the student did not state a preference, that component is neutral and the
  weights of informative preference components are renormalized; absence of a
  preference is never treated as a poor fit.
- If project evidence for a component is missing, the system does not invent it.
  The component is marked unavailable and excluded from renormalization, and the
  result notes the gap.
- Every result carries its component scores, active weights, and contributions
  so the UI can show “why this matched” and “what is uncertain.”
- Weights live in configuration, not hard-coded in prompts. Tuning happens
  against the evaluation set in [evaluation.md](evaluation.md).

### Deterministic explanations

Explanations are generated from templates using the largest positive and
negative contributions, missing-evidence flags, and source-age facts. Example
shape (illustrative, not generated by a Phase 1 endpoint):

> Matches your interest in computer vision (semantic 0.84) and your Python/PyTorch
> skills (technology 0.80). Source is recent and fully attributed. Difficulty is
> estimated as advanced, which is above your stated preference for intermediate
> projects.

No LLM is used to produce ranking explanations, so they cannot invent skills,
sources, or scores.

## 6. Heuristic Enrichment

- Rule-based extraction is preferred where reliable (for example, language
  detection, license presence, known framework names).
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

- Ranking weights and enrichment rules are heuristics and require evaluation.
- Embedding models have domain and language limitations; results may miss
  narrowly worded topics.
- LLMs may still produce weak or unsupported prose; schema and evidence checks
  reduce but do not eliminate this risk.
- Source data can be stale, incomplete, or removed; `retrieved_at` and source
  links let users verify.
- AI-disabled mode is intentionally less capable but must remain honest and
  fully functional for retrieval, ranking, comparison matrices, and saved work.
