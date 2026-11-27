# scifact-server-mode

- Run: 2026-11-27T10:31:03  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/scifact/corpus.jsonl`  |  Eval set: `data/beir/scifact/eval.jsonl`  |  **300 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `None`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.0 ms, p95 0.1 ms; near 0 when served from the embedding cache)

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.701 [0.659, 0.742] | 0.843 [0.802, 0.882] | 0.664 [0.617, 0.710] | 0.570 [0.510, 0.627] | 4.2 | 28.1 |
| bm25 | 0.685 [0.640, 0.729] | 0.815 [0.769, 0.858] | 0.649 [0.600, 0.695] | 0.550 [0.490, 0.607] | 0.3 | 0.3 |
| hybrid | 0.732 [0.688, 0.772] | 0.857 [0.816, 0.895] | 0.700 [0.652, 0.745] | 0.617 [0.557, 0.670] | 5.5 | 30.5 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| bm25 | -0.016 [-0.048, +0.014] | -0.028 [-0.066, +0.010] | -0.016 [-0.050, +0.019] | -0.020 [-0.070, +0.030] |
| hybrid | +0.031 [+0.008, +0.052] * | +0.014 [-0.017, +0.046] | +0.036 [+0.009, +0.062] * | +0.047 [+0.007, +0.087] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.570 | 0.733 | 0.793 | 0.853 | 0.542 | 0.710 | 0.775 | 0.843 | 0.570 | 0.643 | 0.657 | 0.664 | 0.570 | 0.651 | 0.679 | 0.701 |
| bm25 | 0.550 | 0.727 | 0.757 | 0.833 | 0.534 | 0.709 | 0.737 | 0.815 | 0.550 | 0.632 | 0.639 | 0.649 | 0.550 | 0.646 | 0.658 | 0.685 |
| hybrid | 0.617 | 0.760 | 0.810 | 0.870 | 0.589 | 0.739 | 0.789 | 0.857 | 0.617 | 0.681 | 0.692 | 0.700 | 0.617 | 0.689 | 0.709 | 0.732 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (6192 of 6192 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
