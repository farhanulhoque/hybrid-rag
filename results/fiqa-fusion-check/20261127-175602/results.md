# fiqa-fusion-check

- Run: 2026-11-27T17:56:02  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/fiqa/corpus.jsonl`  |  Eval set: `data/beir/fiqa/eval.jsonl`  |  **648 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, BM25 weight=0.7, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.2 ms, p95 0.3 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 263

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.375 [0.347, 0.403] | 0.446 [0.415, 0.477] | 0.454 [0.421, 0.487] | 0.366 [0.329, 0.403] | 272.6 | 288.3 |
| hybrid | 0.354 [0.326, 0.381] | 0.432 [0.400, 0.463] | 0.426 [0.394, 0.458] | 0.332 [0.295, 0.367] | 273.3 | 289.0 |
| hybrid+rerank | 0.428 [0.400, 0.456] | 0.495 [0.464, 0.527] | 0.515 [0.482, 0.548] | 0.429 [0.392, 0.466] | 538.4 | 559.1 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| hybrid | -0.021 [-0.035, -0.007] * | -0.014 [-0.035, +0.007] | -0.028 [-0.050, -0.008] * | -0.034 [-0.063, -0.006] * |
| hybrid+rerank | +0.053 [+0.036, +0.068] * | +0.049 [+0.028, +0.071] * | +0.062 [+0.039, +0.085] * | +0.063 [+0.031, +0.097] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.366 | 0.506 | 0.560 | 0.651 | 0.182 | 0.306 | 0.364 | 0.446 | 0.366 | 0.428 | 0.441 | 0.454 | 0.366 | 0.339 | 0.349 | 0.375 |
| hybrid | 0.332 | 0.495 | 0.545 | 0.630 | 0.162 | 0.295 | 0.350 | 0.432 | 0.332 | 0.403 | 0.414 | 0.426 | 0.332 | 0.316 | 0.327 | 0.354 |
| hybrid+rerank | 0.429 | 0.571 | 0.634 | 0.705 | 0.214 | 0.358 | 0.424 | 0.495 | 0.429 | 0.492 | 0.506 | 0.515 | 0.429 | 0.396 | 0.408 | 0.428 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (2592 of 2592 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
