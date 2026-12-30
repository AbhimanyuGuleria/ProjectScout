# Live Local Catalog Evaluation Report

**Date:** 2026-12-30
**Catalog:** `23` real ingested records (`10` GitHub, `5` arXiv, `8` Hugging Face)
**Enrichment:** `rule-v1` (`23/23` enriched, `134` derived taxonomy tags)
**Embeddings:** `projectscout/hashing-embedding-v1` (local offline provider; `sentence-transformers`/`torch` not installed)
**Stack:** Next.js 16 proxy (`http://localhost:3000`) -> FastAPI -> PostgreSQL 16 + `pgvector 0.6.2`

## Measured Search Latency & Top Results (5 Queries)

| Query | Latency | Mode | Hits | Top Result | Score |
| --- | ---: | --- | ---: | --- | ---: |
| `retrieval augmented generation` | `320.5 ms` | `hybrid` | 5 | `alfredodeza/learn-retrieval-augmented-generation` | `0.753` |
| `vision transformer pytorch` | `120.2 ms` | `hybrid` | 5 | `lucidrains/vit-pytorch` | `0.766` |
| `bert language model` | `121.1 ms` | `hybrid` | 5 | `alfredodeza/learn-retrieval-augmented-generation` | `0.624` |
| `squad question answering dataset` | `97.5 ms` | `hybrid` | 5 | `rajpurkar/squad` | `0.583` |
| `image classification grad cam` | `85.0 ms` | `hybrid` | 5 | `jacobgil/pytorch-grad-cam` | `0.635` |

- **p50 latency:** `120.2 ms` (including Next.js proxy + pgvector + FTS + RRF + 10-component ranking + DB snapshot write)
- **Max latency:** `320.5 ms` (first query warm-up)

## Honest Quality Observation

- 4 of 5 queries surfaced the expected top domain project directly (`LightRAG`/`learn-rag`, `vit-pytorch`, `squad`, `pytorch-grad-cam`).
- **`bert language model` ranked a Python RAG tutorial ahead of `google-bert/bert-base-uncased`**. Two real causes explain why:
  1. Sparse Hugging Face model metadata compared to rich GitHub descriptions.
  2. The `demo@example.com` profile (`Python` + `GPU`) boosts tagged GitHub Python repos while the offline `hashing` stand-in lacks true semantic similarity.
- **Takeaway:** Real `BAAI/bge-small-en-v1.5` embeddings + richer Hugging Face README/model-card ingestion + human-judged relevance labels should be evaluated before tuning ranking weights.
