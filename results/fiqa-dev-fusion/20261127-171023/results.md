# fiqa-dev-fusion

- Run: 2026-11-27T17:10:23  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/fiqa/corpus.jsonl`  |  Eval set: `data/beir/fiqa/eval-dev.jsonl`  |  **500 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, BM25 weight=0.7, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.1 ms, p95 0.1 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 268

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.396 [0.364, 0.429] | 0.462 [0.427, 0.497] | 0.474 [0.434, 0.514] | 0.398 [0.354, 0.442] | 268.8 | 281.8 |
| hybrid | 0.373 [0.341, 0.407] | 0.432 [0.398, 0.469] | 0.454 [0.416, 0.495] | 0.370 [0.326, 0.414] | 267.8 | 277.9 |
| hybrid+rerank | 0.443 [0.410, 0.477] | 0.510 [0.474, 0.547] | 0.516 [0.477, 0.557] | 0.424 [0.380, 0.470] | 540.2 | 565.2 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| hybrid | -0.023 [-0.040, -0.005] * | -0.030 [-0.054, -0.007] * | -0.020 [-0.045, +0.004] | -0.028 [-0.064, +0.004] |
| hybrid+rerank | +0.047 [+0.027, +0.067] * | +0.048 [+0.023, +0.073] * | +0.042 [+0.014, +0.070] * | +0.026 [-0.012, +0.062] |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.398 | 0.512 | 0.588 | 0.656 | 0.223 | 0.320 | 0.390 | 0.462 | 0.398 | 0.448 | 0.465 | 0.474 | 0.398 | 0.357 | 0.374 | 0.396 |
| hybrid | 0.370 | 0.510 | 0.550 | 0.628 | 0.207 | 0.310 | 0.354 | 0.432 | 0.370 | 0.435 | 0.444 | 0.454 | 0.370 | 0.342 | 0.347 | 0.373 |
| hybrid+rerank | 0.424 | 0.578 | 0.636 | 0.710 | 0.248 | 0.371 | 0.430 | 0.510 | 0.424 | 0.493 | 0.506 | 0.516 | 0.424 | 0.408 | 0.418 | 0.443 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (2000 of 2000 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
