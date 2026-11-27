# fiqa-dev-fusion

- Run: 2026-11-27T17:25:41  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/fiqa/corpus.jsonl`  |  Eval set: `data/beir/fiqa/eval-dev.jsonl`  |  **500 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, BM25 weight=0.5, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.1 ms, p95 0.1 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 268

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.396 [0.364, 0.429] | 0.462 [0.427, 0.497] | 0.474 [0.434, 0.514] | 0.398 [0.354, 0.442] | 272.5 | 288.7 |
| hybrid | 0.380 [0.348, 0.414] | 0.436 [0.402, 0.474] | 0.465 [0.425, 0.507] | 0.392 [0.350, 0.436] | 274.1 | 289.9 |
| hybrid+rerank | 0.439 [0.405, 0.473] | 0.506 [0.470, 0.543] | 0.517 [0.479, 0.557] | 0.428 [0.386, 0.472] | 544.3 | 564.3 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| hybrid | -0.016 [-0.032, +0.001] | -0.026 [-0.049, -0.003] * | -0.009 [-0.032, +0.014] | -0.006 [-0.038, +0.024] |
| hybrid+rerank | +0.044 [+0.024, +0.063] * | +0.044 [+0.020, +0.069] * | +0.043 [+0.015, +0.069] * | +0.030 [-0.006, +0.068] |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.398 | 0.512 | 0.588 | 0.656 | 0.223 | 0.320 | 0.390 | 0.462 | 0.398 | 0.448 | 0.465 | 0.474 | 0.398 | 0.357 | 0.374 | 0.396 |
| hybrid | 0.392 | 0.506 | 0.560 | 0.628 | 0.219 | 0.306 | 0.362 | 0.436 | 0.392 | 0.444 | 0.456 | 0.465 | 0.392 | 0.346 | 0.356 | 0.380 |
| hybrid+rerank | 0.428 | 0.568 | 0.634 | 0.708 | 0.245 | 0.367 | 0.425 | 0.506 | 0.428 | 0.491 | 0.507 | 0.517 | 0.428 | 0.405 | 0.414 | 0.439 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (2000 of 2000 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
