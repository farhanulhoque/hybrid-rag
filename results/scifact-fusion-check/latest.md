# scifact-fusion-check

- Run: 2026-11-27T17:43:49  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/scifact/corpus.jsonl`  |  Eval set: `data/beir/scifact/eval.jsonl`  |  **300 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, BM25 weight=0.7, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.1 ms, p95 0.2 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 313

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.701 [0.659, 0.742] | 0.843 [0.802, 0.882] | 0.664 [0.617, 0.710] | 0.570 [0.510, 0.627] | 24.6 | 28.2 |
| hybrid | 0.726 [0.683, 0.766] | 0.851 [0.809, 0.889] | 0.694 [0.646, 0.739] | 0.610 [0.550, 0.667] | 25.7 | 28.0 |
| hybrid+rerank | 0.746 [0.702, 0.785] | 0.858 [0.818, 0.895] | 0.716 [0.668, 0.760] | 0.640 [0.580, 0.693] | 339.4 | 369.7 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| hybrid | +0.025 [+0.002, +0.045] * | +0.008 [-0.022, +0.037] | +0.029 [+0.004, +0.053] * | +0.040 [+0.003, +0.077] * |
| hybrid+rerank | +0.045 [+0.015, +0.075] * | +0.015 [-0.021, +0.053] | +0.052 [+0.019, +0.085] * | +0.070 [+0.023, +0.117] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.570 | 0.733 | 0.793 | 0.853 | 0.542 | 0.710 | 0.775 | 0.843 | 0.570 | 0.643 | 0.657 | 0.664 | 0.570 | 0.651 | 0.679 | 0.701 |
| hybrid | 0.610 | 0.757 | 0.793 | 0.863 | 0.579 | 0.735 | 0.774 | 0.851 | 0.610 | 0.675 | 0.684 | 0.694 | 0.610 | 0.683 | 0.699 | 0.726 |
| hybrid+rerank | 0.640 | 0.780 | 0.820 | 0.873 | 0.615 | 0.760 | 0.800 | 0.858 | 0.640 | 0.699 | 0.709 | 0.716 | 0.640 | 0.709 | 0.725 | 0.746 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (1200 of 1200 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
