# scifact-ladder

- Run: 2026-11-26T23:40:11  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/scifact/corpus.jsonl`  |  Eval set: `data/beir/scifact/eval.jsonl`  |  **300 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `llama3.1:8b-8k`
- RRF k=60, first-stage depth=50, BM25 stemming=False, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.0 ms, p95 0.0 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): dense+rerank 313, hybrid+rerank 310

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.701 [0.659, 0.742] | 0.843 [0.802, 0.882] | 0.664 [0.617, 0.710] | 0.570 [0.510, 0.627] | 12.1 | 13.9 |
| bm25 | 0.662 [0.614, 0.708] | 0.774 [0.727, 0.819] | 0.631 [0.581, 0.681] | 0.543 [0.483, 0.603] | 0.1 | 0.2 |
| hybrid | 0.714 [0.671, 0.755] | 0.853 [0.811, 0.891] | 0.676 [0.628, 0.722] | 0.583 [0.523, 0.640] | 12.3 | 13.1 |
| dense+rerank | 0.735 [0.692, 0.778] | 0.843 [0.799, 0.882] | 0.707 [0.659, 0.752] | 0.633 [0.577, 0.687] | 325.2 | 359.7 |
| hybrid+rerank | 0.742 [0.697, 0.782] | 0.852 [0.812, 0.888] | 0.713 [0.664, 0.758] | 0.637 [0.577, 0.690] | 336.7 | 370.7 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| bm25 | -0.040 [-0.077, -0.005] * | -0.069 [-0.114, -0.025] * | -0.033 [-0.075, +0.005] | -0.027 [-0.080, +0.027] |
| hybrid | +0.012 [-0.014, +0.036] | +0.010 [-0.026, +0.046] | +0.011 [-0.019, +0.040] | +0.013 [-0.027, +0.057] |
| dense+rerank | +0.034 [+0.009, +0.059] * | -0.000 [-0.032, +0.032] | +0.043 [+0.013, +0.071] * | +0.063 [+0.017, +0.107] * |
| hybrid+rerank | +0.041 [+0.012, +0.069] * | +0.009 [-0.027, +0.046] | +0.049 [+0.016, +0.081] * | +0.067 [+0.020, +0.113] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.570 | 0.733 | 0.793 | 0.853 | 0.542 | 0.710 | 0.775 | 0.843 | 0.570 | 0.643 | 0.657 | 0.664 | 0.570 | 0.651 | 0.679 | 0.701 |
| bm25 | 0.543 | 0.693 | 0.743 | 0.797 | 0.527 | 0.672 | 0.719 | 0.774 | 0.543 | 0.612 | 0.623 | 0.631 | 0.543 | 0.621 | 0.641 | 0.662 |
| hybrid | 0.583 | 0.740 | 0.783 | 0.867 | 0.561 | 0.715 | 0.765 | 0.853 | 0.583 | 0.655 | 0.665 | 0.676 | 0.583 | 0.664 | 0.684 | 0.714 |
| dense+rerank | 0.633 | 0.763 | 0.807 | 0.853 | 0.606 | 0.743 | 0.790 | 0.843 | 0.633 | 0.691 | 0.701 | 0.707 | 0.633 | 0.698 | 0.717 | 0.735 |
| hybrid+rerank | 0.637 | 0.777 | 0.817 | 0.867 | 0.612 | 0.757 | 0.796 | 0.852 | 0.637 | 0.697 | 0.706 | 0.713 | 0.637 | 0.707 | 0.722 | 0.742 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (1500 of 1500 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
