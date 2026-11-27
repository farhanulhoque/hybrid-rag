# scifact-ladder

- Run: 2026-11-27T10:28:39  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/beir/scifact/corpus.jsonl`  |  Eval set: `data/beir/scifact/eval.jsonl`  |  **300 queries**, doc-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.1 ms, p95 0.1 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): dense+rerank 335, hybrid+rerank 313

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.701 [0.659, 0.742] | 0.843 [0.802, 0.882] | 0.664 [0.617, 0.710] | 0.570 [0.510, 0.627] | 25.1 | 27.3 |
| bm25 | 0.685 [0.640, 0.729] | 0.815 [0.769, 0.858] | 0.649 [0.600, 0.695] | 0.550 [0.490, 0.607] | 0.3 | 0.3 |
| hybrid | 0.732 [0.688, 0.772] | 0.857 [0.816, 0.895] | 0.700 [0.652, 0.745] | 0.617 [0.557, 0.670] | 26.0 | 28.0 |
| dense+rerank | 0.735 [0.692, 0.778] | 0.843 [0.799, 0.882] | 0.707 [0.659, 0.752] | 0.633 [0.577, 0.687] | 361.3 | 1016.3 |
| hybrid+rerank | 0.746 [0.702, 0.786] | 0.858 [0.819, 0.895] | 0.716 [0.668, 0.760] | 0.640 [0.580, 0.693] | 339.6 | 407.1 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| bm25 | -0.016 [-0.048, +0.014] | -0.028 [-0.066, +0.010] | -0.016 [-0.050, +0.019] | -0.020 [-0.070, +0.030] |
| hybrid | +0.031 [+0.008, +0.052] * | +0.014 [-0.017, +0.046] | +0.036 [+0.009, +0.062] * | +0.047 [+0.007, +0.087] * |
| dense+rerank | +0.034 [+0.009, +0.059] * | -0.000 [-0.032, +0.032] | +0.043 [+0.013, +0.071] * | +0.063 [+0.017, +0.107] * |
| hybrid+rerank | +0.045 [+0.014, +0.075] * | +0.015 [-0.023, +0.053] | +0.052 [+0.019, +0.085] * | +0.070 [+0.023, +0.117] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.570 | 0.733 | 0.793 | 0.853 | 0.542 | 0.710 | 0.775 | 0.843 | 0.570 | 0.643 | 0.657 | 0.664 | 0.570 | 0.651 | 0.679 | 0.701 |
| bm25 | 0.550 | 0.727 | 0.757 | 0.833 | 0.534 | 0.709 | 0.737 | 0.815 | 0.550 | 0.632 | 0.639 | 0.649 | 0.550 | 0.646 | 0.658 | 0.685 |
| hybrid | 0.617 | 0.760 | 0.810 | 0.870 | 0.589 | 0.739 | 0.789 | 0.857 | 0.617 | 0.681 | 0.692 | 0.700 | 0.617 | 0.689 | 0.709 | 0.732 |
| dense+rerank | 0.633 | 0.763 | 0.807 | 0.853 | 0.606 | 0.743 | 0.790 | 0.843 | 0.633 | 0.691 | 0.701 | 0.707 | 0.633 | 0.698 | 0.717 | 0.735 |
| hybrid+rerank | 0.640 | 0.780 | 0.817 | 0.873 | 0.615 | 0.760 | 0.796 | 0.858 | 0.640 | 0.700 | 0.708 | 0.716 | 0.640 | 0.710 | 0.724 | 0.746 |

## Answer quality (LLM-judged)

Sample of 50 queries, top-5 chunks to the generator. `+ enforce` = after dropping sentences that failed citation verification.

| variant | faithfulness | relevance | citation_precision | uncited_rate | abstained | n |
|---|---|---|---|---|---|---|
| dense | 0.858 [0.774, 0.927] | 0.555 [0.435, 0.670] | 0.782 [0.686, 0.875] | 0.135 [0.056, 0.230] | 0.280 [0.160, 0.400] | 50 |
| dense + enforce | 0.895 [0.833, 0.951] | 0.430 [0.320, 0.540] | 0.969 [0.906, 1.000] | 0.000 [0.000, 0.000] | 0.360 [0.220, 0.500] | 50 |
| hybrid+rerank | 0.884 [0.807, 0.948] | 0.545 [0.425, 0.660] | 0.790 [0.687, 0.884] | 0.131 [0.048, 0.224] | 0.300 [0.180, 0.440] | 50 |
| hybrid+rerank + enforce | 0.952 [0.898, 1.000] | 0.475 [0.360, 0.590] | 0.887 [0.790, 0.984] | 0.000 [0.000, 0.000] | 0.380 [0.240, 0.520] | 50 |

### Change vs `dense`

| variant | Δ faithfulness | Δ relevance | Δ citation_precision | Δ uncited_rate | Δ abstained |
|---|---|---|---|---|---|
| dense + enforce | -0.000 [-0.067, +0.074] | -0.125 [-0.195, -0.065] * | +0.138 [+0.060, +0.224] * | -0.074 [-0.142, -0.021] * | +0.080 [+0.020, +0.160] * |
| hybrid+rerank | +0.038 [-0.036, +0.111] | -0.010 [-0.075, +0.060] | +0.024 [-0.054, +0.110] | +0.017 [-0.070, +0.112] | +0.020 [-0.080, +0.120] |
| hybrid+rerank + enforce | +0.054 [-0.018, +0.132] | -0.080 [-0.160, +0.005] | +0.072 [-0.044, +0.194] | -0.062 [-0.128, -0.015] * | +0.100 [+0.000, +0.200] |

## Cost / traffic

- chat calls: 545, embedding requests: 0 (1600 of 1600 texts served from the local cache)
- tokens: 526529 prompt, 37003 completion
- endpoint failovers: 0  |  last endpoint used: {'chat': 'primary'}
