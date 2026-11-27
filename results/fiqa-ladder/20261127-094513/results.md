# fiqa-ladder

- Run: 2026-11-27T09:45:13  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/fiqa/corpus.jsonl`  |  Eval set: `data/beir/fiqa/eval.jsonl`  |  **648 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `llama3.1:8b-8k`
- RRF k=60, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.1 ms, p95 0.1 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 259

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.375 [0.347, 0.403] | 0.446 [0.415, 0.477] | 0.454 [0.421, 0.487] | 0.366 [0.329, 0.403] | 268.7 | 279.3 |
| bm25 | 0.251 [0.226, 0.276] | 0.316 [0.287, 0.346] | 0.309 [0.278, 0.340] | 0.236 [0.204, 0.269] | 0.5 | 2.0 |
| hybrid | 0.347 [0.320, 0.374] | 0.425 [0.394, 0.456] | 0.417 [0.385, 0.450] | 0.324 [0.289, 0.361] | 270.5 | 282.9 |
| hybrid+rerank | 0.427 [0.399, 0.454] | 0.495 [0.464, 0.525] | 0.514 [0.480, 0.547] | 0.427 [0.390, 0.465] | 527.6 | 564.5 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| bm25 | -0.124 [-0.146, -0.102] * | -0.130 [-0.157, -0.102] * | -0.145 [-0.175, -0.115] * | -0.130 [-0.165, -0.094] * |
| hybrid | -0.028 [-0.044, -0.012] * | -0.021 [-0.043, +0.002] | -0.037 [-0.059, -0.015] * | -0.042 [-0.071, -0.014] * |
| hybrid+rerank | +0.051 [+0.036, +0.067] * | +0.048 [+0.026, +0.070] * | +0.060 [+0.038, +0.083] * | +0.062 [+0.031, +0.094] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.366 | 0.506 | 0.560 | 0.651 | 0.182 | 0.306 | 0.364 | 0.446 | 0.366 | 0.428 | 0.441 | 0.454 | 0.366 | 0.339 | 0.349 | 0.375 |
| bm25 | 0.236 | 0.352 | 0.400 | 0.492 | 0.117 | 0.201 | 0.240 | 0.316 | 0.236 | 0.286 | 0.297 | 0.309 | 0.236 | 0.217 | 0.225 | 0.251 |
| hybrid | 0.324 | 0.489 | 0.542 | 0.617 | 0.158 | 0.289 | 0.346 | 0.425 | 0.324 | 0.395 | 0.407 | 0.417 | 0.324 | 0.308 | 0.321 | 0.347 |
| hybrid+rerank | 0.427 | 0.569 | 0.634 | 0.705 | 0.215 | 0.358 | 0.425 | 0.495 | 0.427 | 0.490 | 0.505 | 0.514 | 0.427 | 0.396 | 0.407 | 0.427 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (2592 of 2592 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
