# fiqa-ladder

- Run: 2026-11-27T09:21:24  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/fiqa/corpus.jsonl`  |  Eval set: `data/beir/fiqa/eval.jsonl`  |  **648 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `llama3.1:8b-8k`
- RRF k=60, first-stage depth=100, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.1 ms, p95 0.1 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 421

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.375 [0.347, 0.403] | 0.446 [0.415, 0.477] | 0.454 [0.421, 0.487] | 0.366 [0.329, 0.403] | 268.8 | 280.4 |
| bm25 | 0.251 [0.226, 0.276] | 0.316 [0.287, 0.346] | 0.309 [0.278, 0.340] | 0.236 [0.204, 0.269] | 0.5 | 2.0 |
| hybrid | 0.349 [0.322, 0.375] | 0.430 [0.398, 0.461] | 0.419 [0.387, 0.453] | 0.324 [0.289, 0.361] | 270.8 | 282.5 |
| hybrid+rerank | 0.427 [0.399, 0.455] | 0.491 [0.459, 0.522] | 0.515 [0.480, 0.548] | 0.427 [0.389, 0.465] | 694.7 | 759.1 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| bm25 | -0.124 [-0.146, -0.102] * | -0.130 [-0.157, -0.102] * | -0.145 [-0.175, -0.115] * | -0.130 [-0.165, -0.094] * |
| hybrid | -0.026 [-0.042, -0.010] * | -0.016 [-0.038, +0.005] | -0.034 [-0.057, -0.012] * | -0.042 [-0.069, -0.014] * |
| hybrid+rerank | +0.052 [+0.035, +0.069] * | +0.044 [+0.022, +0.067] * | +0.061 [+0.038, +0.085] * | +0.062 [+0.029, +0.094] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.366 | 0.506 | 0.560 | 0.651 | 0.182 | 0.306 | 0.364 | 0.446 | 0.366 | 0.428 | 0.441 | 0.454 | 0.366 | 0.339 | 0.349 | 0.375 |
| bm25 | 0.236 | 0.352 | 0.400 | 0.492 | 0.117 | 0.201 | 0.240 | 0.316 | 0.236 | 0.286 | 0.297 | 0.309 | 0.236 | 0.217 | 0.225 | 0.251 |
| hybrid | 0.324 | 0.494 | 0.546 | 0.623 | 0.157 | 0.291 | 0.345 | 0.430 | 0.324 | 0.397 | 0.409 | 0.419 | 0.324 | 0.310 | 0.322 | 0.349 |
| hybrid+rerank | 0.427 | 0.573 | 0.636 | 0.701 | 0.213 | 0.357 | 0.426 | 0.491 | 0.427 | 0.492 | 0.506 | 0.515 | 0.427 | 0.396 | 0.409 | 0.427 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (2592 of 2592 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
