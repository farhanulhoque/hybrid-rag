# scifact-ladder

- Run: 2026-11-26T23:36:31  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/scifact/corpus.jsonl`  |  Eval set: `data/beir/scifact/eval.jsonl`  |  **300 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `llama3.1:8b-8k`
- RRF k=60, first-stage depth=100, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.0 ms, p95 0.0 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): dense+rerank 600, hybrid+rerank 621

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.701 [0.659, 0.742] | 0.843 [0.802, 0.882] | 0.664 [0.617, 0.710] | 0.570 [0.510, 0.627] | 23.7 | 25.7 |
| bm25 | 0.685 [0.640, 0.729] | 0.815 [0.769, 0.858] | 0.649 [0.600, 0.695] | 0.550 [0.490, 0.607] | 0.3 | 0.3 |
| hybrid | 0.731 [0.686, 0.771] | 0.852 [0.810, 0.890] | 0.700 [0.652, 0.744] | 0.617 [0.557, 0.670] | 26.5 | 28.2 |
| dense+rerank | 0.733 [0.688, 0.775] | 0.840 [0.800, 0.879] | 0.705 [0.656, 0.751] | 0.633 [0.573, 0.687] | 627.6 | 700.6 |
| hybrid+rerank | 0.740 [0.695, 0.780] | 0.856 [0.815, 0.893] | 0.708 [0.659, 0.754] | 0.633 [0.573, 0.687] | 639.3 | 710.0 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| bm25 | -0.016 [-0.048, +0.014] | -0.028 [-0.066, +0.010] | -0.016 [-0.050, +0.019] | -0.020 [-0.070, +0.030] |
| hybrid | +0.029 [+0.006, +0.051] * | +0.009 [-0.023, +0.042] | +0.035 [+0.008, +0.062] * | +0.047 [+0.007, +0.087] * |
| dense+rerank | +0.031 [+0.006, +0.057] * | -0.003 [-0.036, +0.030] | +0.040 [+0.009, +0.071] * | +0.063 [+0.020, +0.107] * |
| hybrid+rerank | +0.038 [+0.009, +0.067] * | +0.013 [-0.023, +0.051] | +0.044 [+0.011, +0.075] * | +0.063 [+0.017, +0.107] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.570 | 0.733 | 0.793 | 0.853 | 0.542 | 0.710 | 0.775 | 0.843 | 0.570 | 0.643 | 0.657 | 0.664 | 0.570 | 0.651 | 0.679 | 0.701 |
| bm25 | 0.550 | 0.727 | 0.757 | 0.833 | 0.534 | 0.709 | 0.737 | 0.815 | 0.550 | 0.632 | 0.639 | 0.649 | 0.550 | 0.646 | 0.658 | 0.685 |
| hybrid | 0.617 | 0.757 | 0.813 | 0.863 | 0.589 | 0.735 | 0.792 | 0.852 | 0.617 | 0.680 | 0.693 | 0.700 | 0.617 | 0.688 | 0.710 | 0.731 |
| dense+rerank | 0.633 | 0.757 | 0.797 | 0.853 | 0.606 | 0.737 | 0.779 | 0.840 | 0.633 | 0.688 | 0.697 | 0.705 | 0.633 | 0.694 | 0.710 | 0.733 |
| hybrid+rerank | 0.633 | 0.763 | 0.807 | 0.870 | 0.608 | 0.743 | 0.788 | 0.856 | 0.633 | 0.690 | 0.700 | 0.708 | 0.633 | 0.698 | 0.716 | 0.740 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (1500 of 1500 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
