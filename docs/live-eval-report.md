# Live Local Catalog Evaluation Report

**Date:** 2026-12-30
**Catalog:** `23` real ingested records (`10` GitHub, `5` arXiv, `8` Hugging Face)
**Enrichment:** `rule-v1` (`23/23` enriched, `134` derived taxonomy tags)
**Stack:** Next.js 16 proxy (`http://localhost:3000`) -> FastAPI -> PostgreSQL 16 + `pgvector 0.6.2`
**ML Runtime:** `torch==2.16.0+cpu`, `sentence-transformers==6.3.0`, `BAAI/bge-small-en-v1.5@main#doc-v1+query-v1` (cached in `D:\Temp\hf-cache`, loaded with `HF_HUB_OFFLINE=1`)

## Comparison: Real BGE-small-en-v1.5 vs Offline Hashing Baseline

| Query | Hashing Latency | Hashing Top (Score) | BGE Latency | BGE Top (Score) |
| --- | ---: | --- | ---: | --- |
| `retrieval augmented generation` | `320.5 ms` | `alfredodeza/learn-retrieval-augmented-generation` (`0.753`) | `27,972.4 ms` (cold) | `alfredodeza/learn-retrieval-augmented-generation` (`0.863`) |
| `vision transformer pytorch` | `120.2 ms` | `lucidrains/vit-pytorch` (`0.766`) | `570.8 ms` | `jeonsworld/ViT-pytorch` (`0.864`) |
| `bert language model` | `121.1 ms` | `alfredodeza/learn-retrieval-augmented-generation` (`0.624`) | `1,597.7 ms` | `alfredodeza/learn-retrieval-augmented-generation` (`0.777`) |
| `squad question answering dataset` | `97.5 ms` | `rajpurkar/squad` (`0.583`) | `481.2 ms` | `weaviate/Verba` (`0.714`) |
| `image classification grad cam` | `85.0 ms` | `jacobgil/pytorch-grad-cam` (`0.635`) | `195.6 ms` | `jacobgil/pytorch-grad-cam` (`0.772`) |

### Latency Summary
- **Hashing baseline:** p50 `120.2 ms`, max `320.5 ms`
- **Real BGE (CPU):** warm p50 **`526.0 ms`**, cold first query `27,972.4 ms` (lazy model import + weight load on CPU), fastest warm query `195.6 ms`

## Honest Engineering Takeaways

1. **Real BGE works end-to-end on CPU** with zero cloud API cost and `23/23` `vector(384)` embeddings stored in PostgreSQL `pgvector`.
2. **Pre-warming recommendation:** lazy loading adds ~28 s to the very first search after process restart; pre-warming the encoder in FastAPI lifespan (optional flag) eliminates that cold spike.
3. **Profile + metadata bias observed:** queries targeting Hugging Face models/datasets (`bert language model`, `squad question answering dataset`) were outranked by GitHub Python repos because `demo@example.com` declares `Python` + `GPU` and GitHub returns richer `description`/`summary` text than the HF list API. Fetching full HF README/model cards and evaluating with a neutral profile + human-judged labels should precede any ranking-weight tuning.
