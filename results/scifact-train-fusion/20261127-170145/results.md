# scifact-train-fusion

- Run: 2026-11-27T17:01:45  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/scifact/corpus.jsonl`  |  Eval set: `data/beir/scifact/eval-train.jsonl`  |  **809 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, BM25 weight=0.7, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.0 ms, p95 0.0 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 1008

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.725 [0.696, 0.749] | 0.835 [0.808, 0.859] | 0.698 [0.668, 0.724] | 0.621 [0.585, 0.653] | 11.8 | 12.9 |
| hybrid | 0.741 [0.715, 0.765] | 0.852 [0.828, 0.876] | 0.712 [0.683, 0.737] | 0.621 [0.585, 0.653] | 12.4 | 13.7 |
| hybrid+rerank | 0.753 [0.728, 0.778] | 0.861 [0.838, 0.885] | 0.726 [0.700, 0.753] | 0.650 [0.617, 0.682] | 1022.0 | 2054.9 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| hybrid | +0.016 [+0.002, +0.029] * | +0.017 [+0.001, +0.033] * | +0.014 [-0.001, +0.029] | +0.000 [-0.022, +0.020] |
| hybrid+rerank | +0.028 [+0.010, +0.047] * | +0.026 [+0.006, +0.047] * | +0.029 [+0.008, +0.049] * | +0.030 [+0.001, +0.059] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.621 | 0.754 | 0.797 | 0.847 | 0.588 | 0.726 | 0.779 | 0.835 | 0.621 | 0.681 | 0.691 | 0.698 | 0.621 | 0.683 | 0.705 | 0.725 |
| hybrid | 0.621 | 0.792 | 0.832 | 0.865 | 0.591 | 0.766 | 0.811 | 0.852 | 0.621 | 0.698 | 0.707 | 0.712 | 0.621 | 0.707 | 0.726 | 0.741 |
| hybrid+rerank | 0.650 | 0.782 | 0.826 | 0.876 | 0.622 | 0.757 | 0.802 | 0.861 | 0.650 | 0.710 | 0.719 | 0.726 | 0.650 | 0.712 | 0.732 | 0.753 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (3236 of 3236 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
