# k8s-chunking-control

- Run: 2026-11-27T11:30:35  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/k8s`  |  Eval set: `data/k8s_eval_control_fixed200.jsonl`  |  **100 queries**, span-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.0 ms, p95 0.1 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): fixed:200:0 / hybrid+rerank 305, fixed:200:50 / hybrid+rerank 303, sentence:200:1 / hybrid+rerank 300, structural:300 / hybrid+rerank 263

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| fixed:200:0 / dense (baseline) | 0.664 [0.597, 0.727] | 0.866 [0.802, 0.923] | 0.632 [0.554, 0.709] | 0.530 [0.440, 0.630] | 3.4 | 21.7 |
| fixed:200:0 / hybrid+rerank | 0.875 [0.821, 0.921] | 0.941 [0.890, 0.980] | 0.876 [0.817, 0.928] | 0.820 [0.740, 0.890] | 319.2 | 341.3 |
| fixed:200:50 / dense | 0.613 [0.543, 0.683] | 0.781 [0.710, 0.848] | 0.599 [0.520, 0.680] | 0.480 [0.380, 0.580] | 3.9 | 27.7 |
| fixed:200:50 / hybrid+rerank | 0.862 [0.807, 0.911] | 0.927 [0.876, 0.968] | 0.876 [0.818, 0.931] | 0.830 [0.750, 0.900] | 321.8 | 345.2 |
| sentence:200:1 / dense | 0.602 [0.530, 0.673] | 0.773 [0.698, 0.843] | 0.594 [0.511, 0.673] | 0.480 [0.380, 0.580] | 15.0 | 28.0 |
| sentence:200:1 / hybrid+rerank | 0.821 [0.762, 0.877] | 0.897 [0.842, 0.946] | 0.834 [0.767, 0.895] | 0.780 [0.700, 0.860] | 314.3 | 338.7 |
| structural:300 / dense | 0.614 [0.538, 0.686] | 0.759 [0.682, 0.829] | 0.617 [0.532, 0.699] | 0.520 [0.420, 0.610] | 15.2 | 24.5 |
| structural:300 / hybrid+rerank | 0.776 [0.712, 0.840] | 0.853 [0.791, 0.912] | 0.794 [0.722, 0.861] | 0.720 [0.630, 0.810] | 278.0 | 297.5 |

### Lift over baseline `fixed:200:0 / dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| fixed:200:0 / hybrid+rerank | +0.211 [+0.153, +0.274] * | +0.075 [+0.024, +0.133] * | +0.244 [+0.171, +0.320] * | +0.290 [+0.190, +0.390] * |
| fixed:200:50 / dense | -0.051 [-0.097, -0.003] * | -0.085 [-0.154, -0.021] * | -0.033 [-0.087, +0.023] | -0.050 [-0.130, +0.040] |
| fixed:200:50 / hybrid+rerank | +0.198 [+0.141, +0.259] * | +0.062 [+0.010, +0.122] * | +0.245 [+0.174, +0.315] * | +0.300 [+0.210, +0.390] * |
| sentence:200:1 / dense | -0.062 [-0.116, -0.009] * | -0.093 [-0.166, -0.022] * | -0.038 [-0.098, +0.024] | -0.050 [-0.140, +0.040] |
| sentence:200:1 / hybrid+rerank | +0.157 [+0.098, +0.223] * | +0.031 [-0.021, +0.088] | +0.202 [+0.129, +0.282] * | +0.250 [+0.150, +0.360] * |
| structural:300 / dense | -0.050 [-0.117, +0.015] | -0.107 [-0.180, -0.036] * | -0.015 [-0.096, +0.066] | -0.010 [-0.120, +0.100] |
| structural:300 / hybrid+rerank | +0.112 [+0.045, +0.187] * | -0.013 [-0.068, +0.048] | +0.163 [+0.079, +0.255] * | +0.190 [+0.070, +0.310] * |

### Indexes

| chunker | chunks | avg words/chunk |
|---|---|---|
| fixed:200:0 | 2918 | 185.8 |
| fixed:200:50 | 3691 | 191.4 |
| sentence:200:1 | 3305 | 178.1 |
| structural:300 | 5196 | 104.3 |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fixed:200:0 / dense | 0.530 | 0.680 | 0.780 | 0.900 | 0.426 | 0.583 | 0.708 | 0.866 | 0.530 | 0.593 | 0.615 | 0.632 | 0.530 | 0.554 | 0.607 | 0.664 |
| fixed:200:0 / hybrid+rerank | 0.820 | 0.920 | 0.940 | 0.950 | 0.680 | 0.852 | 0.898 | 0.941 | 0.820 | 0.870 | 0.874 | 0.876 | 0.820 | 0.837 | 0.858 | 0.875 |
| fixed:200:50 / dense | 0.480 | 0.670 | 0.750 | 0.850 | 0.394 | 0.559 | 0.657 | 0.781 | 0.480 | 0.565 | 0.585 | 0.599 | 0.480 | 0.526 | 0.569 | 0.613 |
| fixed:200:50 / hybrid+rerank | 0.830 | 0.920 | 0.940 | 0.950 | 0.682 | 0.839 | 0.892 | 0.927 | 0.830 | 0.870 | 0.875 | 0.876 | 0.830 | 0.826 | 0.848 | 0.862 |
| sentence:200:1 / dense | 0.480 | 0.650 | 0.770 | 0.850 | 0.385 | 0.547 | 0.684 | 0.773 | 0.480 | 0.557 | 0.583 | 0.594 | 0.480 | 0.513 | 0.571 | 0.602 |
| sentence:200:1 / hybrid+rerank | 0.780 | 0.880 | 0.900 | 0.940 | 0.645 | 0.805 | 0.825 | 0.897 | 0.780 | 0.823 | 0.828 | 0.834 | 0.780 | 0.786 | 0.792 | 0.821 |
| structural:300 / dense | 0.520 | 0.670 | 0.760 | 0.840 | 0.428 | 0.581 | 0.666 | 0.759 | 0.520 | 0.583 | 0.605 | 0.617 | 0.520 | 0.543 | 0.581 | 0.614 |
| structural:300 / hybrid+rerank | 0.720 | 0.860 | 0.890 | 0.920 | 0.604 | 0.772 | 0.820 | 0.853 | 0.720 | 0.783 | 0.790 | 0.794 | 0.720 | 0.743 | 0.763 | 0.776 |

## Cost / traffic

- chat calls: 0, embedding requests: 0 (900 of 900 texts served from the local cache)
- tokens: 0 prompt, 0 completion
- endpoint failovers: 0  |  last endpoint used: {}
