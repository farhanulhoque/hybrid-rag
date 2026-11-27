# fiqa-ladder

- Run: 2026-11-27T09:07:34  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/fiqa/corpus.jsonl`  |  Eval set: `data/beir/fiqa/eval.jsonl`  |  **648 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `llama3.1:8b-8k`
- RRF k=10, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 12.7 ms, p95 14.3 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 253

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.375 [0.347, 0.403] | 0.446 [0.415, 0.477] | 0.454 [0.421, 0.487] | 0.366 [0.329, 0.403] | 225.0 | 238.1 |
| bm25 | 0.251 [0.226, 0.276] | 0.316 [0.287, 0.346] | 0.309 [0.278, 0.340] | 0.236 [0.204, 0.269] | 0.5 | 2.0 |
| hybrid | 0.356 [0.330, 0.384] | 0.441 [0.409, 0.473] | 0.425 [0.392, 0.458] | 0.326 [0.289, 0.363] | 224.4 | 239.4 |
| hybrid+rerank | 0.427 [0.399, 0.454] | 0.495 [0.464, 0.525] | 0.514 [0.480, 0.547] | 0.427 [0.390, 0.465] | 480.1 | 500.4 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| bm25 | -0.124 [-0.146, -0.102] * | -0.130 [-0.157, -0.102] * | -0.145 [-0.175, -0.115] * | -0.130 [-0.165, -0.094] * |
| hybrid | -0.019 [-0.032, -0.005] * | -0.006 [-0.022, +0.012] | -0.029 [-0.049, -0.009] * | -0.040 [-0.069, -0.012] * |
| hybrid+rerank | +0.051 [+0.036, +0.067] * | +0.048 [+0.026, +0.070] * | +0.060 [+0.038, +0.083] * | +0.062 [+0.031, +0.094] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.366 | 0.506 | 0.560 | 0.651 | 0.182 | 0.306 | 0.364 | 0.446 | 0.366 | 0.428 | 0.441 | 0.454 | 0.366 | 0.339 | 0.349 | 0.375 |
| bm25 | 0.236 | 0.352 | 0.400 | 0.492 | 0.117 | 0.201 | 0.240 | 0.316 | 0.236 | 0.286 | 0.297 | 0.309 | 0.236 | 0.217 | 0.225 | 0.251 |
| hybrid | 0.326 | 0.495 | 0.562 | 0.636 | 0.159 | 0.291 | 0.360 | 0.441 | 0.326 | 0.399 | 0.415 | 0.425 | 0.326 | 0.311 | 0.331 | 0.356 |
| hybrid+rerank | 0.427 | 0.569 | 0.634 | 0.705 | 0.215 | 0.358 | 0.425 | 0.495 | 0.427 | 0.490 | 0.505 | 0.514 | 0.427 | 0.396 | 0.407 | 0.427 |

## Cost / traffic

- chat calls: 0, embedding requests: 1590 (1949 of 62854 texts served from the local cache)
- tokens: 10465778 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {'embeddings': 'primary'}
