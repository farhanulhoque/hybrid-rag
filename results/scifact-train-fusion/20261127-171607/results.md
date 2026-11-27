# scifact-train-fusion

- Run: 2026-11-27T17:16:07  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/scifact/corpus.jsonl`  |  Eval set: `data/beir/scifact/eval-train.jsonl`  |  **809 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, BM25 weight=0.5, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.1 ms, p95 0.1 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 319

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.725 [0.696, 0.749] | 0.835 [0.808, 0.859] | 0.698 [0.668, 0.724] | 0.621 [0.585, 0.653] | 24.8 | 27.2 |
| hybrid | 0.739 [0.714, 0.763] | 0.853 [0.829, 0.876] | 0.710 [0.681, 0.736] | 0.617 [0.581, 0.650] | 25.6 | 27.8 |
| hybrid+rerank | 0.747 [0.722, 0.773] | 0.850 [0.825, 0.874] | 0.723 [0.696, 0.750] | 0.649 [0.614, 0.681] | 345.3 | 373.5 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| hybrid | +0.015 [+0.003, +0.026] * | +0.018 [+0.002, +0.034] * | +0.012 [-0.001, +0.024] | -0.004 [-0.022, +0.014] |
| hybrid+rerank | +0.023 [+0.006, +0.040] * | +0.015 [-0.003, +0.032] | +0.025 [+0.005, +0.045] * | +0.028 [+0.000, +0.057] |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.621 | 0.754 | 0.797 | 0.847 | 0.588 | 0.726 | 0.779 | 0.835 | 0.621 | 0.681 | 0.691 | 0.698 | 0.621 | 0.683 | 0.705 | 0.725 |
| hybrid | 0.617 | 0.799 | 0.828 | 0.865 | 0.588 | 0.771 | 0.808 | 0.853 | 0.617 | 0.698 | 0.705 | 0.710 | 0.617 | 0.708 | 0.724 | 0.739 |
| hybrid+rerank | 0.649 | 0.780 | 0.822 | 0.865 | 0.620 | 0.753 | 0.800 | 0.850 | 0.649 | 0.707 | 0.717 | 0.723 | 0.649 | 0.709 | 0.729 | 0.747 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (3236 of 3236 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
