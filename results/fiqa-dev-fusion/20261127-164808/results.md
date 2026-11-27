# fiqa-dev-fusion

- Run: 2026-11-27T16:48:08  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/fiqa/corpus.jsonl`  |  Eval set: `data/beir/fiqa/eval-dev.jsonl`  |  **500 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, BM25 weight=1.0, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 13.1 ms, p95 14.8 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 253

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.396 [0.364, 0.429] | 0.462 [0.427, 0.497] | 0.474 [0.434, 0.514] | 0.398 [0.354, 0.442] | 126.1 | 131.6 |
| hybrid | 0.362 [0.330, 0.396] | 0.418 [0.383, 0.456] | 0.443 [0.403, 0.483] | 0.358 [0.314, 0.402] | 132.7 | 146.4 |
| hybrid+rerank | 0.442 [0.408, 0.476] | 0.509 [0.473, 0.546] | 0.514 [0.476, 0.555] | 0.418 [0.376, 0.464] | 385.0 | 751.6 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| hybrid | -0.033 [-0.051, -0.015] * | -0.044 [-0.068, -0.019] * | -0.031 [-0.057, -0.006] * | -0.040 [-0.076, -0.006] * |
| hybrid+rerank | +0.046 [+0.025, +0.067] * | +0.047 [+0.021, +0.073] * | +0.039 [+0.011, +0.067] * | +0.020 [-0.016, +0.056] |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.398 | 0.512 | 0.588 | 0.656 | 0.223 | 0.320 | 0.390 | 0.462 | 0.398 | 0.448 | 0.465 | 0.474 | 0.398 | 0.357 | 0.374 | 0.396 |
| hybrid | 0.358 | 0.506 | 0.540 | 0.614 | 0.200 | 0.309 | 0.341 | 0.418 | 0.358 | 0.425 | 0.433 | 0.443 | 0.358 | 0.337 | 0.337 | 0.362 |
| hybrid+rerank | 0.418 | 0.582 | 0.630 | 0.708 | 0.246 | 0.373 | 0.431 | 0.509 | 0.418 | 0.492 | 0.503 | 0.514 | 0.418 | 0.407 | 0.417 | 0.442 |

## Cost / traffic

- chat calls: 0, embedding requests: 500 (1500 of 2000 texts served from the local cache)
- tokens: 9784 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {'embeddings': 'primary'}
