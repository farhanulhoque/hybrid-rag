# fiqa-ladder

- Run: 2026-11-27T09:33:24  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/fiqa/corpus.jsonl`  |  Eval set: `data/beir/fiqa/eval.jsonl`  |  **648 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `llama3.1:8b-8k`
- RRF k=60, first-stage depth=50, BM25 stemming=False, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.1 ms, p95 0.1 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 252

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.375 [0.347, 0.403] | 0.446 [0.415, 0.477] | 0.454 [0.421, 0.487] | 0.366 [0.329, 0.403] | 268.9 | 281.0 |
| bm25 | 0.229 [0.206, 0.253] | 0.288 [0.260, 0.316] | 0.285 [0.255, 0.315] | 0.213 [0.182, 0.244] | 0.5 | 2.0 |
| hybrid | 0.336 [0.309, 0.362] | 0.416 [0.383, 0.448] | 0.407 [0.374, 0.440] | 0.313 [0.278, 0.350] | 270.7 | 284.1 |
| hybrid+rerank | 0.430 [0.403, 0.458] | 0.500 [0.469, 0.532] | 0.516 [0.482, 0.549] | 0.429 [0.390, 0.466] | 525.0 | 544.4 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| bm25 | -0.146 [-0.170, -0.123] * | -0.158 [-0.188, -0.131] * | -0.168 [-0.198, -0.138] * | -0.153 [-0.188, -0.116] * |
| hybrid | -0.040 [-0.056, -0.023] * | -0.030 [-0.052, -0.007] * | -0.047 [-0.071, -0.024] * | -0.052 [-0.083, -0.023] * |
| hybrid+rerank | +0.055 [+0.039, +0.071] * | +0.054 [+0.032, +0.075] * | +0.062 [+0.038, +0.085] * | +0.063 [+0.031, +0.096] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.366 | 0.506 | 0.560 | 0.651 | 0.182 | 0.306 | 0.364 | 0.446 | 0.366 | 0.428 | 0.441 | 0.454 | 0.366 | 0.339 | 0.349 | 0.375 |
| bm25 | 0.213 | 0.326 | 0.389 | 0.468 | 0.103 | 0.188 | 0.234 | 0.288 | 0.213 | 0.260 | 0.275 | 0.285 | 0.213 | 0.197 | 0.210 | 0.229 |
| hybrid | 0.313 | 0.466 | 0.532 | 0.617 | 0.151 | 0.271 | 0.336 | 0.416 | 0.313 | 0.380 | 0.395 | 0.407 | 0.313 | 0.292 | 0.309 | 0.336 |
| hybrid+rerank | 0.429 | 0.568 | 0.642 | 0.708 | 0.215 | 0.359 | 0.428 | 0.500 | 0.429 | 0.490 | 0.507 | 0.516 | 0.429 | 0.397 | 0.410 | 0.430 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (2592 of 2592 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
