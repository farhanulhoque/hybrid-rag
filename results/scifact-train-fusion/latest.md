# scifact-train-fusion

- Run: 2026-11-27T16:41:44  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/scifact/corpus.jsonl`  |  Eval set: `data/beir/scifact/eval-train.jsonl`  |  **809 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, BM25 weight=1.0, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 13.1 ms, p95 14.6 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 313

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.725 [0.696, 0.749] | 0.835 [0.808, 0.859] | 0.698 [0.668, 0.724] | 0.621 [0.585, 0.653] | 11.7 | 12.4 |
| hybrid | 0.746 [0.720, 0.770] | 0.855 [0.832, 0.878] | 0.718 [0.690, 0.744] | 0.634 [0.598, 0.665] | 12.4 | 14.0 |
| hybrid+rerank | 0.751 [0.726, 0.775] | 0.860 [0.835, 0.882] | 0.725 [0.697, 0.751] | 0.649 [0.616, 0.682] | 326.7 | 1032.4 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| hybrid | +0.021 [+0.006, +0.035] * | +0.020 [+0.002, +0.038] * | +0.020 [+0.003, +0.036] * | +0.014 [-0.010, +0.037] |
| hybrid+rerank | +0.027 [+0.009, +0.044] * | +0.024 [+0.002, +0.045] * | +0.027 [+0.007, +0.048] * | +0.028 [+0.000, +0.057] |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.621 | 0.754 | 0.797 | 0.847 | 0.588 | 0.726 | 0.779 | 0.835 | 0.621 | 0.681 | 0.691 | 0.698 | 0.621 | 0.683 | 0.705 | 0.725 |
| hybrid | 0.634 | 0.787 | 0.831 | 0.870 | 0.605 | 0.761 | 0.812 | 0.855 | 0.634 | 0.703 | 0.712 | 0.718 | 0.634 | 0.709 | 0.730 | 0.746 |
| hybrid+rerank | 0.649 | 0.780 | 0.826 | 0.874 | 0.620 | 0.755 | 0.802 | 0.860 | 0.649 | 0.708 | 0.718 | 0.725 | 0.649 | 0.711 | 0.731 | 0.751 |

## Cost / traffic

- chat calls: 0, embedding requests: 805 (2431 of 3236 texts served from the local cache)
- tokens: 21196 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {'embeddings': 'primary'}
