# Evaluation

The harness answers three questions for every change:

1. Did retrieval get better? (retrieval metrics)
2. Is the difference real or noise? (bootstrap confidence intervals, paired deltas)
3. Did answers get better? (LLM-judged answer metrics, with their caveats)

## The eval set

One JSON object per line:

```json
{"id": "q17", "question": "...", "gold_docs": {"doc-42": 1}, "gold_answer": "...", "meta": {"status": "accepted"}}
{"id": "syn-0003", "question": "...", "gold_spans": [{"doc_id": "guide", "start": 1204, "end": 1391}], "gold_answer": "..."}
```

Gold labels come at one of two granularities:

- `gold_docs`: document-level relevance with a gain (`{doc_id: gain}`), as in BEIR/TREC qrels.
- `gold_spans`: the evidence passage as character offsets into the source document.

Neither mentions chunk ids, deliberately. Chunk ids change whenever the chunker
changes, so chunk-level labels would need to be rebuilt for every chunking strategy and
the resulting numbers would not be comparable.

Examples with `meta.status == "rejected"` are skipped. With `reviewed_only: true`, only
`accepted` ones are used.

## From retrieved chunks to relevance

Retrieved chunks are mapped to *units* at scoring time (`eval/dataset.py`):

- **Doc mode.** A chunk counts as its document. Several chunks from one document
  collapse to the document's best rank.
- **Span mode.** A chunk hits a gold span if it comes from the same document and covers
  at least half of the span's characters. Two chunks hitting the same span count once. A
  chunker that splits the evidence so that no chunk holds half of it loses the hit, which
  is the failure a chunking experiment should reveal.

Because several chunks can collapse into one unit, the harness retrieves `3 x max(k)`
chunks per query and cuts the unit list at `k`.

## Retrieval metrics

Computed per query, then averaged. `gold` is the set of relevant units.

| Metric | Definition | Reads as |
|---|---|---|
| `hit@k` | 1 if any relevant unit is in the top k, else 0 | Did we find anything useful? |
| `recall@k` | relevant units in top k / all relevant units | How much of the evidence is available to the generator? |
| `mrr@k` | 1 / rank of the first relevant unit (0 if none in top k) | How far down is the first useful result? |
| `ndcg@k` | DCG@k / IDCG@k, DCG = Σ gain_i / log2(i+1) | Ranking quality over the whole top k, with graded relevance |

Notes:

- With one gold unit per query, `hit@k` equals `recall@k`.
- `recall@k` is macro-averaged over queries, as in `trec_eval` and BEIR.
- nDCG uses linear gain, matching `trec_eval`'s `ndcg_cut`. The test-suite checks nDCG and
  recall against `pytrec_eval` on randomized rankings.

How to read them together: first-stage changes (adding BM25, fusion) mostly move
**recall**, because they change which candidates exist. A reranker cannot add candidates;
it reorders them, so it mostly moves **MRR and nDCG**. If recall@50 is low, no reranker
will help; if recall is high and nDCG is low, the reranker is where to look.

## Confidence intervals

An eval set is a sample of possible questions. With a few hundred queries, differences
of two or three points are often noise. The harness reports:

- **Per-variant CI.** Percentile bootstrap: resample queries with replacement 2,000
  times, recompute the mean each time, take the 2.5th and 97.5th percentiles.
- **Paired delta vs the baseline.** The same procedure on per-query *differences*
  between a variant and the baseline. Pairing removes between-query variance (hard
  queries are hard for both systems), which makes it much more sensitive than comparing
  two separate intervals. `tests/test_bootstrap.py` demonstrates a case where the
  individual CIs overlap and the paired delta is significant.

A `*` in the delta table means the 95% CI of the difference excludes zero.

Reading rules:

- Overlapping per-variant CIs do **not** mean "no difference". Look at the paired delta.
- A delta whose CI includes zero means "not shown", not "shown to be equal".
- Comparing many variants inflates false positives. With ten comparisons at the 5%
  level, expect one spurious star every other run. Decide the comparison you care about
  before looking.
- Seeds are fixed (`seed`, `bootstrap_samples` in the config), so reruns reproduce the
  intervals exactly.

## Answer metrics

Enabled with `answers.enabled: true` or `--answers`. They are computed on a seeded
sample (`answers.limit`) because each query costs several model calls.

| Metric | How | Range |
|---|---|---|
| `faithfulness` | Decompose the answer into atomic claims; check each against all retrieved context. Supported / total. | 0 to 1; undefined for abstentions |
| `relevance` | 1 to 5 rubric: does the answer address the question? Rescaled. | 0 to 1; an abstention scores 0 |
| `correctness` | Against `gold_answer` when present: correct 1, partial 0.5, incorrect 0 | 0 to 1 |
| `citation_precision` | Of cited sentences, the fraction fully supported by the source they cite | 0 to 1; undefined without cited claims |
| `uncited_rate` | Factual sentences with no valid citation / factual sentences | 0 to 1 |
| `abstained` | Share of answers that declined | 0 to 1 |

`faithfulness` and `citation_precision` differ on purpose. Faithfulness asks whether a
claim is supported by *anything retrieved*. Citation precision asks whether it is
supported by *the specific source it cites*. An answer can be faithful and still cite the
wrong source.

Each variant gets a second row, `<variant> + enforce`: the same answers after removing
sentences that failed verification. Read the pair as a trade-off: citation precision
and faithfulness should rise; relevance, correctness and the abstention rate show what
that cost.

Metrics that are undefined for a query (faithfulness of an abstention) are excluded from
that metric's mean; the `n` in `summary.json` says how many queries contributed. Always
read faithfulness next to `abstained`: a system that abstains on every hard question has
excellent faithfulness.

### Cost

Per query and variant: 1 generation, 1 verification, 2 for faithfulness, 1 for
relevance, 1 for correctness when a gold answer exists; roughly 4 more when enforcement
changes the answer. Fifty queries on two variants is 600 to 1,000 chat calls.

### Known weaknesses of LLM judges

- **Same-model bias.** A judge from the same family as the generator tends to be lenient
  toward it. Set `JUDGE_MODEL` to a different, stronger model when you can.
- **Decomposition variance.** The number of claims extracted changes the denominator.
- **Leniency on paraphrase, strictness on numbers** varies by model.
- **They are not ground truth.** Treat absolute values with suspicion and differences
  between variants (same judge, same queries) with more trust.

Mitigations in the code: temperature 0, explicit rubrics, JSON-only replies, fail-closed
parsing, and a full dump (`answers.jsonl`) with every claim and verdict.

**Audit protocol.** Before quoting answer metrics, read 30 rows of `answers.jsonl`, mark
each judge verdict right or wrong, and report the agreement rate next to the table.

## Output files

| File | Contents |
|---|---|
| `results.md` | The tables, run metadata (models, parameters, seeds), traffic and token counts |
| `summary.json` | Every metric at every k with mean, CI, n, and paired deltas |
| `per_query.jsonl` | Per variant and query: gold units, ranked units, top chunks, metrics, latency |
| `answers.jsonl` | Per variant and query: answer, claims, verdicts, enforced answer |

`per_query.jsonl` is where error analysis starts: filter to queries where the baseline
hits and the new variant misses (regressions), and the reverse (wins), and read them.

## Pitfalls this harness is built to avoid

- Comparing variants on different query subsets. All rows share one sample.
- Reporting a single number without an interval.
- Labels tied to chunk ids.
- Tuning on the test queries. If you tune `RRF_K`, `FETCH_K` or chunk sizes, split the
  eval set and tune on one half; or tune on one corpus and report on another.
- Quoting latency from a warm cache. Query embeddings are cached; use a first run for
  absolute latency.
- Quoting smoke-test numbers. Offline-backend runs print a warning and stamp the
  markdown report.
