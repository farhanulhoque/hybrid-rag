# sample-ladder

- Run: 2026-11-27T10:53:36  (hybridrag 0.1.0, Python 3.11.9)
- Corpus: `data/sample/corpus`  |  Eval set: `data/sample/eval.jsonl`  |  **36 queries**, span-level relevance
- Embedding model: `nomic-embed-text`  |  Reranker: `BAAI/bge-reranker-v2-m3 (cuda:0, fp16)`  |  Generator: `llama3.1:8b-8k`  |  Judge: `qwen2.5:14b-8k`
- RRF k=60, first-stage depth=50, BM25 stemming=True, scored on the top 30 chunks per query
- Intervals: 95% percentile bootstrap over queries, 2000 resamples, seed 0
- Latency columns: retrieval only, query embeddings computed beforehand (query embedding measured separately: p50 0.2 ms, p95 0.3 ms; near 0 when served from the embedding cache) | rerank p50 ms (included in the row): hybrid+rerank 138

## Retrieval

Mean [95% CI].

| variant | ndcg@10 | recall@10 | mrr@10 | hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| dense (baseline) | 0.570 [0.452, 0.690] | 0.833 [0.722, 0.944] | 0.489 [0.359, 0.623] | 0.361 [0.194, 0.528] | 0.9 | 1.0 |
| bm25 | 0.798 [0.696, 0.889] | 0.944 [0.861, 1.000] | 0.753 [0.634, 0.860] | 0.667 [0.528, 0.806] | 0.2 | 0.3 |
| hybrid | 0.731 [0.640, 0.822] | 1.000 [1.000, 1.000] | 0.647 [0.529, 0.766] | 0.500 [0.333, 0.667] | 1.3 | 1.8 |
| hybrid+rerank | 0.903 [0.818, 0.969] | 0.972 [0.917, 1.000] | 0.881 [0.784, 0.958] | 0.833 [0.694, 0.944] | 140.0 | 1561.4 |

### Lift over baseline `dense`

Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.

| variant | Δ ndcg@10 | Δ recall@10 | Δ mrr@10 | Δ hit@1 |
|---|---|---|---|---|
| bm25 | +0.228 [+0.092, +0.369] * | +0.111 [+0.000, +0.222] | +0.264 [+0.107, +0.421] * | +0.306 [+0.111, +0.500] * |
| hybrid | +0.161 [+0.096, +0.228] * | +0.167 [+0.056, +0.278] * | +0.158 [+0.083, +0.240] * | +0.139 [+0.028, +0.250] * |
| hybrid+rerank | +0.333 [+0.206, +0.456] * | +0.139 [+0.000, +0.278] | +0.392 [+0.246, +0.534] * | +0.472 [+0.278, +0.639] * |

### All metrics (means)

| variant | hit@1 | hit@3 | hit@5 | hit@10 | recall@1 | recall@3 | recall@5 | recall@10 | mrr@1 | mrr@3 | mrr@5 | mrr@10 | ndcg@1 | ndcg@3 | ndcg@5 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.361 | 0.500 | 0.694 | 0.833 | 0.361 | 0.500 | 0.694 | 0.833 | 0.361 | 0.426 | 0.470 | 0.489 | 0.361 | 0.445 | 0.525 | 0.570 |
| bm25 | 0.667 | 0.833 | 0.861 | 0.944 | 0.667 | 0.833 | 0.861 | 0.944 | 0.667 | 0.736 | 0.743 | 0.753 | 0.667 | 0.761 | 0.773 | 0.798 |
| hybrid | 0.500 | 0.722 | 0.861 | 1.000 | 0.500 | 0.722 | 0.861 | 1.000 | 0.500 | 0.597 | 0.629 | 0.647 | 0.500 | 0.629 | 0.687 | 0.731 |
| hybrid+rerank | 0.833 | 0.917 | 0.944 | 0.972 | 0.833 | 0.917 | 0.944 | 0.972 | 0.833 | 0.870 | 0.877 | 0.881 | 0.833 | 0.882 | 0.894 | 0.903 |

## Answer quality (LLM-judged)

Sample of 36 queries, top-4 chunks to the generator. `+ enforce` = after dropping sentences that failed citation verification.

| variant | faithfulness | relevance | correctness | citation_precision | uncited_rate | abstained | n |
|---|---|---|---|---|---|---|---|
| dense | 0.864 [0.775, 0.943] | 0.597 [0.479, 0.701] | 0.597 [0.458, 0.736] | 0.678 [0.517, 0.828] | 0.119 [0.042, 0.203] | 0.139 [0.028, 0.251] | 36 |
| dense + enforce | 0.976 [0.936, 1.000] | 0.403 [0.271, 0.528] | 0.472 [0.333, 0.611] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 0.389 [0.250, 0.556] | 36 |
| hybrid+rerank | 0.912 [0.819, 0.986] | 0.736 [0.632, 0.826] | 0.806 [0.694, 0.903] | 0.733 [0.610, 0.852] | 0.052 [0.010, 0.105] | 0.028 [0.000, 0.083] | 36 |
| hybrid+rerank + enforce | 0.922 [0.828, 0.989] | 0.542 [0.417, 0.653] | 0.639 [0.500, 0.750] | 0.900 [0.767, 1.000] | 0.000 [0.000, 0.000] | 0.167 [0.056, 0.306] | 36 |

### Change vs `dense`

| variant | Δ faithfulness | Δ relevance | Δ correctness | Δ citation_precision | Δ uncited_rate | Δ abstained |
|---|---|---|---|---|---|---|
| dense + enforce | +0.031 [-0.027, +0.093] | -0.194 [-0.292, -0.104] * | -0.125 [-0.222, -0.042] * | +0.106 [+0.023, +0.197] * | -0.064 [-0.129, -0.011] * | +0.250 [+0.111, +0.389] * |
| hybrid+rerank | +0.051 [-0.080, +0.177] | +0.139 [+0.007, +0.264] * | +0.208 [+0.069, +0.347] * | +0.089 [-0.030, +0.214] | -0.043 [-0.149, +0.057] | -0.111 [-0.250, +0.000] |
| hybrid+rerank + enforce | -0.000 [-0.116, +0.108] | -0.056 [-0.188, +0.076] | +0.042 [-0.097, +0.194] | +0.128 [-0.026, +0.295] | -0.080 [-0.154, -0.013] * | +0.028 [-0.111, +0.167] |

## Cost / traffic

- chat calls: 539, embedding requests: 1 (216 of 258 texts served from the local cache)
- tokens: 210091 prompt, 20631 completion
- endpoint failovers: 0  |  last endpoint used: {'embeddings': 'primary', 'chat': 'primary'}
