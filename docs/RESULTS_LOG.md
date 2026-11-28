# Results log

One entry per experiment, in the order they were run, in the format of
[EXPERIMENTS.md](EXPERIMENTS.md#results-log-template). Each entry records what was
measured and the decision it drove. Every number links to a committed run directory under
`results/`; pairwise comparisons not printed by the report come from
`scripts/compare_rows.py` (paired bootstrap, 2,000 resamples, seed 0).

`*` = the 95% confidence interval of the paired difference excludes 0. A difference without
a star is **not shown**: neither an improvement nor evidence of equality.

**Setup for every entry unless stated otherwise**

| | |
|---|---|
| Hardware | Intel Core i7-14700KF, 64 GB RAM, NVIDIA RTX 5070 12 GB (driver 616.56), Windows 11 Pro |
| Software | Python 3.11.9, torch 2.11.0+cu128, sentence-transformers 6.3.0, Ollama 0.40.17, qdrant-client 1.20.0 |
| Embedding | `nomic-embed-text` (Ollama), prefixes `search_query: ` / `search_document: ` |
| Reranker | `BAAI/bge-reranker-v2-m3`, CUDA, fp16, 50 candidates |
| Generator | `llama3.1:8b` Q4_K_M with `num_ctx 8192` (`ollama/llama3.1-8b-8k.Modelfile`) |
| Judge | `qwen2.5:14b` Q4_K_M with `num_ctx 8192` (`ollama/qwen2.5-14b-8k.Modelfile`) |
| Retrieval defaults | RRF k=60, FETCH_K=50, BM25 with stemming |
| LLM endpoint | Ollama directly (`127.0.0.1:11434`); the LLM Gateway was not in the measurement path |

---

### 2026-11-26  setup: silent configuration defects (Phase 1)

Observations:
- `.env` parsing stripped the trailing space of unquoted embedding prefixes
  (`'search_query:'`). No error; would have degraded every dense row.
- Ollama loads `llama3.1:8b` with `num_ctx=4096` and silently keeps only the *tail* of a
  longer prompt. Needle test, 5 sources x 600 words: needle in source [1] lost and the
  model invented an answer; needle in source [5] still found. Reported `prompt_tokens`
  was 2,050 for a ~4,300-token prompt. A "last source" test does not detect this.
- On Windows, `localhost` costs ~2,047 ms per new connection (IPv6 tried first) against
  8 ms for `127.0.0.1`.

Decision:
- Quoted the prefixes in `.env.example`. Added an 8k-context Modelfile; 5 x 600 and
  5 x 900 words now pass. Switched profiles to `127.0.0.1` and documented why.

### 2026-11-26  reranker precision (Phase 2, sample corpus, 36 queries)

| reranker precision | rerank p50 | rerank p95 | top-10 agreement with fp32 |
|---|---|---|---|
| fp32 | 467 ms | 489 ms | (reference) |
| fp16 | 129 ms | 136 ms | 100% (top-1, top-5, top-10) |

Observations:
- `RERANKER_DEVICE` auto-detects `cuda:0`. fp32 does not use tensor cores, so the
  568M-parameter cross-encoder is compute-bound. Tokenization is 3 ms of it.

Decision:
- Added `RERANKER_FP16` (default on, CUDA only); reports name the precision. Confirmed on
  SciFact below before trusting it.

### 2026-11-26  scifact-ladder (Phase 3)

Data: BEIR SciFact test, 300 queries, 5,183 docs, 339 qrels; Hugging Face copy pinned to
`BeIR/scifact@b3b5335`, `BeIR/scifact-qrels@2938d17` (the UKP host timed out).
Chunker `fixed:400:0` (128 docs > 400 words become 2 chunks; scored at document level).
Run: [`results/scifact-ladder/20261126-235554`](../results/scifact-ladder/20261126-235554/results.md)

| variant | nDCG@10 | Recall@10 | MRR@10 | Δ nDCG@10 vs dense | p50 ms |
|---|---|---|---|---|---|
| dense | 0.701 [0.659, 0.742] | 0.843 [0.802, 0.882] | 0.664 [0.617, 0.710] | n/a | 12.4 |
| bm25 | 0.685 [0.640, 0.729] | 0.815 [0.769, 0.858] | 0.649 [0.600, 0.695] | -0.016 [-0.048, +0.014] | 0.1 |
| hybrid | 0.732 [0.688, 0.772] | 0.857 [0.816, 0.895] | 0.700 [0.652, 0.745] | +0.031 [+0.008, +0.052] * | 12.3 |
| dense+rerank | 0.735 [0.692, 0.778] | 0.843 [0.799, 0.882] | 0.707 [0.659, 0.752] | +0.034 [+0.009, +0.059] * | 326.6 |
| hybrid+rerank | 0.746 [0.702, 0.786] | 0.858 [0.819, 0.895] | 0.716 [0.668, 0.760] | +0.045 [+0.014, +0.075] * | 328.0 |

Latency is retrieval only with query embeddings precomputed (a cold query embedding adds
about 22 ms). Rerank alone: p50 314 ms over 50 abstracts of ~200 words.

Other pairwise comparisons (Δ nDCG@10 / Δ recall@10 / Δ MRR@10):

| comparison | Δ nDCG@10 | Δ recall@10 | Δ MRR@10 |
|---|---|---|---|
| hybrid vs bm25 | +0.047 [+0.025, +0.069] * | +0.042 [+0.012, +0.073] * | +0.051 [+0.026, +0.076] * |
| hybrid+rerank vs hybrid | +0.014 [-0.011, +0.039] | +0.001 [-0.031, +0.032] | +0.016 [-0.011, +0.045] |
| dense+rerank vs dense | +0.034 [+0.009, +0.060] * | -0.000 [-0.033, +0.030] | +0.043 [+0.012, +0.074] * |
| hybrid+rerank vs dense+rerank | +0.011 [-0.007, +0.029] | +0.015 [-0.010, +0.042] | +0.009 [-0.008, +0.026] |

Observations:
- Sanity gate: BM25 0.685 vs 0.665 in the BEIR paper; the published value is inside our
  interval. Passed before any other row was read.
- Dense vs BM25 on recall@10: tie 230, dense wins 26 (paraphrased claims such as
  "Insomnia can be effectively treated with cognitive behavioral therapy"), BM25 wins 14
  (rare identifiers: CCL19, MDA5, DMT1, TPMT), both miss 30. Hybrid falls below the better
  single retriever on 17 queries.
- Fusion lifts nDCG and MRR significantly; its recall@10 lift over dense (+0.014) is
  **not shown**.
- Reranking moves MRR and nDCG, not recall: dense+rerank vs dense recall@10 Δ = 0.000.
  It costs ~314 ms per query, about 26x the first stage.
- On top of hybrid, reranking's gain is **not shown** on SciFact (+0.014).
- Re-running the default configuration reproduced every per-query metric exactly.

Decision:
- Recommended configuration provisionally `hybrid+rerank` (largest lift over dense, the
  only one significant on every rank-sensitive metric); confirm on FiQA.

### 2026-11-26  scifact ablations (one variable at a time, each vs the default run)

| change | bm25 Δ nDCG@10 | hybrid Δ nDCG@10 | hybrid+rerank Δ nDCG@10 | run |
|---|---|---|---|---|
| RRF_K=10 | 0 (unaffected) | +0.002 [-0.006, +0.010] | 0.000 (identical) | `20261126-232938` |
| FETCH_K=100 | 0 (unaffected) | -0.001 [-0.005, +0.002] | -0.006 [-0.013, -0.001] * | `20261126-233631` |
| BM25_STEMMING=false | -0.023 [-0.043, -0.004] * | -0.018 [-0.035, -0.003] * | -0.004 [-0.008, +0.000] | `20261126-234011` |
| RERANKER_FP16=false | 0 | 0 | 0.000 (identical); rerank p50 1,145 ms vs 314 ms | `20261126-235216` |

Observations:
- RRF_K changes the fused order but not the 50-candidate set, so after reranking the
  output is identical.
- Doubling the candidate pool gives the reranker more chances to promote wrong documents.

Decision:
- RRF_K=60 kept (no effect beyond the interval). FETCH_K=50 kept (100 is worse).
  Stemming kept (removing it hurts BM25). fp16 kept (identical quality, 3.6x faster).
  Confirm on FiQA before treating any of this as general.

### 2026-11-27  fiqa-ladder (Phase 3, second domain)

Data: BEIR FiQA-2018 test, 648 queries, 57,638 docs, 1,706 qrels; `BeIR/fiqa@979c07a`,
`BeIR/fiqa-qrels@252958f`. Chunker `fixed:400:0`.
Run: [`results/fiqa-ladder/20261127-094513`](../results/fiqa-ladder/20261127-094513/results.md)

| variant | nDCG@10 | Recall@10 | MRR@10 | Δ nDCG@10 vs dense | p50 ms |
|---|---|---|---|---|---|
| dense | 0.375 [0.347, 0.403] | 0.446 [0.415, 0.477] | 0.454 [0.421, 0.487] | n/a | 268.7 |
| bm25 | 0.251 [0.226, 0.276] | 0.316 [0.287, 0.346] | 0.309 [0.278, 0.340] | -0.124 [-0.146, -0.102] * | 0.5 |
| hybrid | 0.347 [0.320, 0.374] | 0.425 [0.394, 0.456] | 0.417 [0.385, 0.450] | -0.028 [-0.044, -0.012] * | 270.5 |
| hybrid+rerank | 0.427 [0.399, 0.454] | 0.495 [0.464, 0.525] | 0.514 [0.480, 0.547] | +0.051 [+0.036, +0.067] * | 527.6 |

hybrid+rerank vs hybrid: nDCG@10 +0.079 [+0.063, +0.097] *, recall@10 +0.069 [+0.047, +0.093] *.

Observations:
- Sanity gate: BM25 0.251 vs 0.236 in the BEIR paper; inside the interval. Passed.
- BM25 is far weaker than dense on FiQA's informal financial questions, and equal-weight
  RRF then *lowers* quality: hybrid is significantly below dense. On SciFact it was
  significantly above. Fusion's value depends on the two retrievers being comparably good.
- The reranker recovers it: +0.079 over hybrid, significant, and here it raises recall@10
  too, by pulling relevant documents from ranks 11-50.
- Dense latency is 269 ms: embedded Qdrant does exact search over ~60k vectors in Python.
  This is the scaling limit noted in the README, now measured.

Decision:
- **hybrid+rerank is the recommended configuration**: significantly better than dense on
  both domains (+0.045 SciFact, +0.051 FiQA), and the only such variant among those run
  on both (dense+rerank was not run on FiQA).
- Plain `hybrid` is not recommended without a reranker: its sign flips across domains.
- Next experiment, not run: weighted RRF (down-weight BM25), which `fusion.py` supports.
  It would have to be tuned on a training split and confirmed on a second domain.

### 2026-11-27  fiqa ablations (confirmation of the SciFact decisions)

| change | bm25 Δ nDCG@10 | hybrid Δ nDCG@10 | hybrid+rerank Δ nDCG@10 | run |
|---|---|---|---|---|
| RRF_K=10 | 0 | +0.009 [+0.003, +0.016] * | 0.000 (identical) | `20261127-090734` |
| FETCH_K=100 | 0 | +0.002 [-0.002, +0.007] | +0.000 [-0.005, +0.006] | `20261127-092124` |
| BM25_STEMMING=false | -0.021 [-0.035, -0.007] * | -0.012 [-0.023, +0.001] | +0.004 [-0.001, +0.008] | `20261127-093324` |

Observations:
- RRF_K=10 helps plain hybrid on FiQA only (not on SciFact), and changes nothing in the
  recommended hybrid+rerank on either: tuning it would fit one dataset.
- Stemming helps BM25 significantly on both domains.

Decision:
- All defaults kept: RRF_K=60 (no effect on the recommended pipeline in either domain),
  FETCH_K=50 (100 worse on SciFact, no effect on FiQA), stemming on (helps on both).

### 2026-11-27  answer quality and citation enforcement (Phase 4)

Judge `qwen2.5:14b-8k` (different family from the `llama3.1` generator).
Runs: SciFact [`20261127-102839`](../results/scifact-ladder/20261127-102839/results.md)
(50 sampled claims, no reference answers), sample corpus
[`20261127-112154`](../results/sample-ladder/20261127-112154/results.md) (36 hand-written
questions with reference answers; fictional corpus).

| sample corpus | faithfulness | relevance | correctness | citation precision | abstained |
|---|---|---|---|---|---|
| dense | 0.871 | 0.597 | 0.597 | 0.678 | 0.139 |
| dense + enforce | 0.985 | 0.403 | 0.472 | 1.000 | 0.389 |
| hybrid+rerank | 0.912 | 0.736 | 0.806 | 0.733 | 0.028 |
| hybrid+rerank + enforce | 0.922 | 0.542 | 0.639 | 0.933 | 0.167 |

Paired vs dense: hybrid+rerank correctness +0.208 [+0.069, +0.347] *, relevance +0.139 *.
dense + enforce: citation precision +0.106 *, relevance -0.194 *, correctness -0.125 *,
abstained +0.250 *, faithfulness +0.031 (not shown).
SciFact: no answer metric separates dense from hybrid+rerank (n=50); dense + enforce
citation precision +0.138 *, relevance -0.125 *, abstained +0.080 *.

Judge audits (auditor: Claude Opus 5.5, an AI model; not a human annotation):

| audit | agreement | by judge verdict |
|---|---|---|
| citation verifier, 30 SciFact verdicts ([sheet](../results/scifact-ladder/20261127-102839/judge_audit.md)) | 26/30 = 87% [70%, 95%] | supported 22/23, partial 4/7 |
| correctness, 20 sample verdicts ([sheet](../results/sample-ladder/20261127-112154/correctness_audit.md)) | 14/20 = 70% [48%, 85%] | correct 10/10, incorrect 2/2, partial 2/8 |

Observations:
- On question-style data, better retrieval produces better answers: the generator was not
  the bottleneck.
- Enforcement buys citation precision with relevance, correctness and abstention. Its
  faithfulness rise is mostly survivorship: abstentions leave the faithfulness average.
- `+ enforce` citation precision is below 1.0 after re-verification (0.887 SciFact,
  0.933 sample): the judge does not always agree with itself on the same sentence.
- The judge over-uses "partial" in both roles. For the verifier this means enforcement
  drops some correct sentences; for correctness it means absolute scores are too low.
- `answers.jsonl` did not record per-query judge scores, so correctness could not be
  audited from it. Fixed (`scores` per record); the sample run was repeated to get them.
  The repeat reproduced correctness, relevance and abstention exactly; faithfulness and
  re-verified citation precision moved by up to 0.009 and 0.033.

Decision:
- Enforcement stays **off by default** (`--enforce` / `"enforce": true` per request): it
  costs 0.19 relevance and 25 points of abstention for 0.11 citation precision, and part of
  what it removes is correct. Use it where an uncited sentence is worse than no answer.
- Quote correctness only as a comparison between rows, next to the audit.
- Next: a human second pass on both audit sheets; a stricter "partial" definition in the
  correctness prompt, validated against the audited items.

### 2026-11-27  infrastructure (Phase 5)

Observations:
- Qdrant server (`qdrant/qdrant:v1.20.2`, now pinned) vs embedded on the SciFact first
  stage: 900/900 top-10 lists identical, all deltas 0.000
  ([`scifact-server-mode`](../results/scifact-server-mode/)). Dense p50 4.2 ms vs 12.4 ms.
  The collection is below Qdrant's HNSW threshold, so both are exact; at FiQA scale the
  server would use an approximate index and small differences would be expected.
- Full stack in Docker: `/health` and `/query` work from the container; Ollama on the host
  is reachable through `host.docker.internal` (Docker Desktop, Ollama on 127.0.0.1); the
  client failed over from the (down) gateway to the fallback once, as designed.
- The default image has no reranker while `.env` defaulted to `hybrid+rerank`: a default
  `/query` returned a bare 500.
- Embedded Qdrant's single-process lock blocked a second process during a long eval, as
  the README warns; the Kubernetes experiments ran against the server for that reason.

Decision:
- Missing reranker now returns 503 with the reason; the container defaults to `hybrid`.
- Use the Qdrant server whenever two processes need the index, or above ~50k vectors.

### 2026-11-27  k8s eval set: generation (Phase 6)

Corpus: Kubernetes docs (CC BY 4.0) at `kubernetes/website@61712dd`, concepts + tasks +
tutorials, 403 pages after dropping 54 stubs under 150 words, 539,849 words.
`rag evalset build --index k8s__structural-300 --n 200 --paraphrase --pool-depth 5`,
generator/judge `qwen2.5:14b-8k`.

| | main set (from structural:300) | control set (from fixed:200:0) |
|---|---|---|
| accepted / attempts | 200 / 241 (83%) | 100 / 130 (77%) |
| evidence not verbatim | 27 | 17 |
| skipped by the model | 6 | 8 |
| too lexical | 6 | 4 |
| not self-contained | 2 | 1 |
| extra gold spans from pooling | 95 | 42 |
| mean lexical overlap | 0.401 | 0.432 |
| human-reviewed | 0 | 0 |

Observations:
- Non-verbatim evidence is the main rejection reason (11% of attempts): without that
  filter, about one label in nine would point at text that is not in the passage.

Decision:
- Hand the main set to a human reviewer (50 items); score with `reviewed_only: true`
  afterwards and report the acceptance rate with its Wilson interval.

### 2026-11-27  k8s-chunking: four chunkers x five variants (Phase 6)

> Structural rows superseded: re-measured after the chunker fix below (changes <= 0.006, same conclusions).

Run: [`results/k8s-chunking/20261127-110457`](../results/k8s-chunking/20261127-110457/results.md),
200 unreviewed questions, span-level relevance, Qdrant server.

| nDCG@10 | dense | bm25 | hybrid | dense+rerank | hybrid+rerank |
|---|---|---|---|---|---|
| fixed:200:0 (baseline row) | 0.592 | 0.582 | 0.646 | 0.772 | 0.802 |
| fixed:200:50 | 0.603 | 0.613 | 0.672 | 0.794 | 0.819 |
| sentence:200:1 | 0.603 | 0.609 | 0.677 | 0.816 | 0.832 |
| structural:300 | 0.716 | 0.638 | 0.742 | 0.856 | 0.863 |

Paired Δ nDCG@10: structural vs fixed:200:0, dense +0.124 *, hybrid+rerank +0.061 *;
structural vs sentence, dense +0.114 *, hybrid+rerank +0.031 *; fixed:200:50 vs
fixed:200:0, dense +0.011, bm25 +0.031 (neither shown); structural hybrid+rerank vs
dense +0.147 *, vs hybrid +0.122 *; hybrid vs dense (structural) +0.025 (not shown).

Observations:
- Variant ranking identical to SciFact (human labels): hybrid+rerank > dense+rerank >
  hybrid > dense > bm25.
- Evidence reachability (some chunk holds >= 50% of a gold span): 294-295 of 295 spans
  for every chunker, so split evidence does not explain the chunking differences.
- Reranking narrows the gap between chunkers (+0.124 -> +0.061 for structural vs fixed).

Decision:
- Variant result accepted (matches human-labeled SciFact). Chunking result held pending
  a control, because every question was written from a structural chunk.

### 2026-11-27  k8s-chunking-control: questions from fixed:200:0 passages (Phase 6)

> Structural rows superseded: re-measured after the chunker fix below (changes <= 0.006, same conclusions).

Run: [`results/k8s-chunking-control/20261127-113035`](../results/k8s-chunking-control/20261127-113035/results.md),
100 questions generated from `fixed:200:0` passages, same method, variants dense and
hybrid+rerank.

| nDCG@10 | dense | hybrid+rerank |
|---|---|---|
| fixed:200:0 | 0.664 | 0.875 |
| fixed:200:50 | 0.613 | 0.862 |
| sentence:200:1 | 0.602 | 0.821 |
| structural:300 | 0.614 | 0.776 |

Paired Δ nDCG@10, structural vs fixed:200:0: dense -0.050 (not shown; recall@10
-0.107 *), hybrid+rerank -0.099 *. hybrid+rerank vs dense on fixed:200:0: +0.211 *.

Observations:
- The chunking result reverses: the chunker that produced the passages wins. This is
  question-to-chunk affinity in synthetic single-passage questions.
- The retrieval-variant result holds on both question sources.

Decision:
- **No chunker is declared best.** Chunking needs hand-written questions (or questions
  sampled independently of any chunker). The ingest default (`fixed:200:0`) is left
  unchanged: these numbers do not justify changing it in either direction.
- Added the bias to docs/EVAL_SET.md with the measured effect and the control as the
  mitigation.

### 2026-11-27  structural chunker: code-fence bug, fix and re-measurement

Found through the web UI: source cards showed shell comments ("# Cancel this when you're
happy with it (Ctrl-C)") as section headings.

Observations:
- The structural chunker matched `^#{1,6} ` on stripped lines with no notion of code
  fences. In the Kubernetes corpus 885 of 4,845 "headings" (18%) were comments inside
  ``` blocks, in 118 of 403 pages: code blocks were cut apart and filed under comments.
- Fixed: headings only outside fences (CommonMark indent rule), and a fenced block stays
  one unit across blank lines. Structural chunks: 5,196 -> 4,386 (avg 104 -> 124 words);
  16 chunks still start inside a fence, from code blocks over 300 words.
- `rag ingest` without `--force` would have silently reused the stale index (the spec
  string `structural:300` did not change); rebuilt with `--force`, collection count
  verified (4,386 points).
- Re-run: [`k8s-chunking/20261127-120336`](../results/k8s-chunking/20261127-120336/results.md),
  [`k8s-chunking-control/20261127-120600`](../results/k8s-chunking-control/20261127-120600/results.md).

| structural:300 | before fix | after fix |
|---|---|---|
| hybrid+rerank nDCG@10 (main) | 0.863 | 0.866 |
| vs fixed:200:0, hybrid+rerank (main) | +0.061 * | +0.064 * |
| vs fixed:200:0, dense (main) | +0.124 * | +0.125 * |
| vs fixed:200:0, hybrid+rerank (control) | -0.099 * | -0.093 * |
| hybrid+rerank vs dense, same chunker | +0.147 * | +0.149 * |

Decision:
- Fix kept; README and EVAL_SET.md now quote the re-measured runs; the earlier runs
  (`20261127-110457`, `20261127-113035`) stay in `results/` as superseded.
- No conclusion changed. The chunking verdict ("not shown with synthetic questions")
  stands, and the question-chunk affinity effect does not depend on the bug.
- Robustness check on the control: structural:300 can reach only 136 of its 142 gold
  spans (questions written from fixed windows sometimes straddle a section boundary).
  Restricted to the 95 queries whose spans it fully reaches, structural still loses to
  fixed:200:0: hybrid+rerank nDCG@10 -0.075 [-0.124, -0.026] *, dense recall@10
  -0.076 [-0.151, -0.005] *. About a fifth of the reversal was the reachability
  handicap; the rest is affinity.
- Unaffected: SciFact and FiQA (fixed chunker), the sample corpus (no `#` lines inside
  fences), and the eval-set labels (character spans in the source documents).

### 2026-11-27  follow-up questions: query rewriting

Feature: the client sends earlier turns as `history`; `generate/rewrite.py` rewrites the
follow-up into a stand-alone question with the generator model (`llama3.1:8b-8k`,
temperature 0) and the pipeline runs on that. The server keeps no conversation state.

Eval set: [`data/k8s_followups.jsonl`](../data/k8s_followups.jsonl), 22 two-turn
conversations on the Kubernetes docs (20 context-dependent: pronoun, reference, ellipsis;
2 self-contained controls), 28 gold spans, written by Claude Opus 5.5 with every evidence
quote verified verbatim by `scripts/build_followup_eval.py`.
Run: [`results/k8s-followups/20261127-121754`](../results/k8s-followups/20261127-121754/results.md)

| nDCG@10 | follow-up as typed | rewritten | hand-written stand-alone |
|---|---|---|---|
| dense | 0.343 | 0.671 | 0.696 |
| hybrid+rerank | 0.603 | 0.786 | 0.857 |

Paired: rewritten vs as typed, dense +0.328 [+0.172, +0.500] *, hybrid+rerank
+0.183 [+0.084, +0.296] *; hand-written vs rewritten, hybrid+rerank +0.071 [-0.010, +0.183]
(not shown). Rewrite latency p50 177 ms, p95 216 ms.

Observations:
- Without rewriting, dense retrieval mostly fails on follow-ups (nDCG 0.343); hybrid+rerank
  degrades less (0.603) because BM25 and the cross-encoder still match surviving terms.
- 16 of 22 rewrites changed the question; both self-contained follow-ups were left as
  they were. 4 of 20 dependent follow-ups were returned unresolved (f02 Job retries, f13
  CronJob time zone, f18 imagePullPolicy, f19 label value length): the rewriter's main
  failure mode is doing nothing, not doing something wrong.

Decision:
- Rewriting kept, on for every request that carries history; the rewrite is returned and
  shown in the UI so a bad one is visible.
- Prompt not tuned on these 22 items (that would fit the test set). Next: a held-out set of
  follow-ups to compare prompt variants, and answer-quality evaluation for follow-ups.

### 2026-11-27  abstention: unanswerable questions and a relevance gate

Questions: answerable = the 200 Kubernetes eval questions; unanswerable =
[`data/k8s_unanswerable.jsonl`](../data/k8s_unanswerable.jsonl), 30 off-topic and 30
near-miss (Kubernetes-adjacent topics such as Helm, eksctl, Argo CD, Linkerd that no page
of the corpus mentions, checked by grep), written by Claude Opus 5.5. Each class split
50/50 into dev and test (seed 0).
Run: [`results/k8s-abstention/20261127-165947`](../results/k8s-abstention/20261127-165947/results.md)

Gate: if the best cross-encoder score of the top 5 (hybrid+rerank) is below a threshold,
answer "I don't know" without calling the model. Rule fixed before running: the highest
threshold that skips at most 1% of answerable dev questions -> **0.347**.

| test half | rate [Wilson 95% CI] |
|---|---|
| answerable wrongly skipped by the gate | 1/100 = 1% [0%, 5%] |
| off-topic caught by the gate | 15/15 [80%, 100%] |
| near-miss caught by the gate | 14/15 = 93% [70%, 99%] |
| near-miss declined by the model alone (no gate) | 12/15 = 80% [55%, 93%] |
| near-miss declined by gate or model | 15/15 [80%, 100%] |

Observations:
- Best-score medians: answerable 0.972, near-miss 0.024, off-topic 0.0013. The classes are
  far apart; the threshold mostly matters for the few near-misses in between.
- Without the gate the model answered two near-misses from its own knowledge and attached
  citations to passages that do not say it ("port 2375 [5]", "helm get values [1][3][5]").
  Both are correct facts, so faithfulness-by-luck; both are caught by the gate (0.11, 0.32).
- A third "answer" was a decline in non-standard words ("the provided sources do not
  contain information ..."); `is_abstention` only recognizes the fixed sentence, so it was
  counted as answered. Left as is so earlier abstention numbers stay comparable; logged.
- Gated questions return in about 0.8 s instead of 5-10 s (no generation).

Decision:
- Gate on in the app (`start.ps1` / `start.sh` set `ABSTAIN_BELOW=0.347`), off by default
  for evaluations. Responses say which kind of abstention happened (`abstain_reason`).
- 30 unanswerable test questions written by the same author as the system is a small,
  friendly test; a larger, independently written set is the next step.

### 2026-11-27  streaming answers

`POST /query/stream` (server-sent events): sources at retrieval time, answer text while it
is generated, verdicts last. Evaluations keep using the non-streaming path; a test asserts
the streamed answer, citations, verdicts and passages equal `/query`'s. Measured in Chrome
while the GPU was shared with a tuning run: sources 0.8 s, first words 4.4 s, verified
answer 36.9 s (13 s when the GPU is not shared).

### 2026-11-27  weighted fusion: BM25 weight tuned on training splits, checked on test

Motivation: equal-weight RRF lowered quality on FiQA (hybrid vs dense -0.028 *). RRF
supports per-list weights; `RRF_BM25_WEIGHT` (dense fixed at 1.0) is now a setting.

Method (fixed before running): sweep w in {1.0, 0.7, 0.5, 0.3} on the BEIR tuning splits
only (SciFact train, 809 queries; FiQA dev, 500 queries; downloaded with
`rag data beir --split`, test files verified unchanged by checksum). Pick the w with the best
mean hybrid+rerank nDCG@10 over both. Adopt it only if, on both test sets, it is not worse
and is significantly better on at least one.

| BM25 weight | SciFact train h+r | FiQA dev h+r | mean | FiQA dev hybrid |
|---|---|---|---|---|
| 1.0 | 0.7513 | 0.4417 | 0.5965 | 0.3622 |
| **0.7** | 0.7530 | 0.4427 | **0.5978** | 0.3730 |
| 0.5 | 0.7474 | 0.4394 | 0.5934 | 0.3801 |
| 0.3 | 0.7474 | 0.4394 | 0.5934 | 0.3893 |

Test check, w = 0.7 vs 1.0 (paired, nDCG@10): hybrid+rerank SciFact +0.000 [-0.005, +0.005],
FiQA +0.001 [-0.003, +0.006]; plain hybrid SciFact -0.006 [-0.015, +0.001], FiQA +0.007
[+0.003, +0.011] *; dense unchanged (0.000) on both, as it should be.
Runs: `results/scifact-fusion-check/20261127-174349`, `results/fiqa-fusion-check/20261127-175602`.

Observations:
- Down-weighting BM25 steadily helps plain hybrid on FiQA (0.362 -> 0.389 at w=0.3) but it
  still does not reach dense (0.396). The reranker makes the weight irrelevant: the top-50
  candidate set barely changes and the cross-encoder re-sorts it anyway.

Decision:
- **Kept w = 1.0**: the adoption rule is not met (no significant gain for the recommended
  pipeline on either test set). The setting stays available for no-reranker deployments,
  where a lower weight on a FiQA-like corpus is supported by the dev data.

### 2026-11-27  follow-up rewrite prompt: tuned on dev, rejected on test

Goal: fix the rewriter's main failure (4 of 20 test follow-ups returned unresolved) without
fitting the test set. Dev set: [`data/k8s_followups_dev.jsonl`](../data/k8s_followups_dev.jsonl),
26 new conversations (22 context-dependent, 4 self-contained) on topics absent from the test
set (no shared questions or evidence spans), evidence verified verbatim.
Variants: [`experiments/rewrite_prompts/`](../experiments/rewrite_prompts/). Rule fixed
before running: best dev hybrid+rerank nDCG@10; ties by fewer unresolved; self-contained
follow-ups must stay unchanged.

| dev (hybrid+rerank nDCG@10) | nDCG@10 | unresolved / 22 | self-contained unchanged / 4 |
|---|---|---|---|
| v0 current | 0.742 | 3 | 4 |
| v1 explicit rules | 0.771 | 0 | 3 (rephrased one) |
| v2 + few-shot examples | 0.769 | 0 | 2 ("restartPolicy of a **ReplicaSet**": imported the old topic) |
| v3 + name the subject first | 0.753 | 0 | 2 |
| v4 = v1 + "copy self-contained questions word for word" | 0.790 | 0 | 3 |
| v4 + guard (accept a rewrite only if it adds a word, by stem, from the conversation) | 0.776 | 0 | 4 |

v4 + guard met every rule on dev and was run once on the 22 test conversations
(`results/k8s-followups/20261127-181741`), paired against the shipped prompt
(`20261127-121754`):

| test, new - old | Δ nDCG@10 |
|---|---|
| hybrid+rerank | -0.015 [-0.115, +0.104] (not shown) |
| dense | -0.105 [-0.217, -0.013] * |

Unresolved follow-ups on test fell from 4 to 2, but retrieval did not improve.

Observations (from reading the 15 rewrites that differ):
- The new prompt restructures instead of substituting: "Is there a limit on how much data a
  ConfigMap can hold?" -> "What is the limit on the amount of data a ConfigMap can hold?"
  (dense 1.00 -> 0.63). Same meaning, further from the documentation's wording.
- It sometimes replaces the referent with words from the previous *answer*: "over a
  ResourceQuota" -> "over the total resource consumption in a namespace" (1.00 -> 0.29).
- The guard rejects ellipsis expansions that add only function words ("And a readiness
  probe?" -> "What does a readiness probe do?" adds no content word), a case the dev set
  did not contain.
- 26 dev conversations were too few: the dev gain (+0.034) was within noise and the
  choices it rewarded did not generalize.

Decision:
- **Reverted** to the original prompt and removed the guard. The restored prompt reproduces
  the original test run exactly (`20261127-181910`: identical rewrites and metrics).
- Kept: the dev set, the prompt variants, `eval_followups.py --prompt`, and this record.
- The 22-item test set has now been used for one comparison. Next attempt needs a larger
  dev set, a variant that only substitutes the reference and keeps every other word, and a
  fresh test set.

### 2026-11-27  "Fast" citation check: the generator model as checker

Motivation: with the thorough check, every answer waits for the judge model (`qwen2.5:14b`)
to be swapped into GPU memory next to the generator. A "fast" option checks citations
with the generator model (`llama3.1:8b`), which is already loaded.

Method: the 30 hand-audited verdicts (`results/scifact-ladder/20261127-102839/judge_audit.md`)
were re-checked by both models on the same answers and cited passages
(`scripts/eval_fast_check.py`, run [`results/fast-check/20261127-214455`](../results/fast-check/20261127-214455/results.md)).

| checker | agreement with the auditor | verification per answer, model loaded |
|---|---|---|
| thorough, original run | 26/30 = 87% [70%, 95%] | |
| thorough, re-run | 26/30 = 87% [70%, 95%] (identical) | 2.4 s |
| fast | 23/30 = 77% [59%, 88%] | 1.3 s |

End to end in the app (Chrome, Kubernetes docs): one question with the thorough check
18.1 s, a similar question with the fast check 5.4 s; most of the difference is the model swap.

Observations:
- Fast errs in both directions and more often: 3 supported sentences called "not
  supported" (thorough: 0), 2 partial ones called "supported" (thorough: 1). For users that
  means false alarms on correct sentences more than missed problems.
- The difference is not significant at n = 30 (intervals overlap); it is a trade-off
  worth offering, not a replacement.

Decision:
- Offered as a choice in the UI (Off / Fast / Thorough, `check` in the API); **Thorough stays
  the default**. Evaluations are unaffected (they use the judge model).

### 2026-11-27  UI: browsers, accessibility, keyboard

- Chromium, Firefox and WebKit (Safari's engine), via Playwright: ask, answer with
  verdicts, popover, settings, history, add-documents dialog all work; no script errors,
  no horizontal overflow.
- axe-core 4.10.2 audit: 82 issues found (text contrast below 4.5:1 for the secondary
  grey and the verdict labels; a landmark inside a landmark; no level-one heading while
  chatting; heading levels skipping; popover outside landmarks). Colors were changed to
  computed contrast of at least 4.8:1 in both themes and the structure fixed: 0 violations
  on the start screen, an answer, settings, history and the dialog, light and dark.
- Keyboard only: `/` focuses the question; Tab reaches answer sentences and shows their
  verdict; settings and history take focus when opened and return it when closed; the
  dialog keeps Tab inside and closes on Escape.
- Not done: testing with an actual screen reader, and on real Safari or mobile devices.
