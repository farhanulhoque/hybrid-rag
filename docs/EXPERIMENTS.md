# Experiment runbook

The log of every experiment actually run, with its numbers and decisions, is
[RESULTS_LOG.md](RESULTS_LOG.md).

Each step below is one command and one thing to look for. Keep a log (template at the
end): the sequence of tables is the project's main artifact.

## 0. Setup check

```bash
rag doctor
rag demo
```

`doctor` must show at least one working endpoint for embeddings and for chat.

## 1. Baseline: vector search only

```bash
rag data beir scifact
rag eval experiments/scifact_ladder.yaml
```

The first run embeds 5,183 documents; later runs read vectors from Qdrant and the
embedding cache. The `dense` row is the floor everything else is measured from. Write
it down before looking at any other row.

Look for: recall@10 well below 1.0 means the generator often never sees the evidence.

## 2. BM25 alone

Same run, `bm25` row.

Look for: how close BM25 is to dense. On SciFact, with its exact scientific terms, BM25
is strong; a general-purpose embedding model may not beat it. Then open
`per_query.jsonl` and list queries where one retriever hits and the other misses:

```bash
python - <<'PY'
import json, collections
rows = collections.defaultdict(dict)
for line in open(max(__import__("glob").glob("results/scifact-ladder/*/per_query.jsonl"))):
    r = json.loads(line); rows[r["query_id"]][r["row"]] = r
for qid, r in rows.items():
    d, b = r["dense"]["metrics"]["recall@10"], r["bm25"]["metrics"]["recall@10"]
    if d != b:
        print(f"{'dense' if d > b else 'bm25 '} wins  {r['dense']['question'][:90]}")
PY
```

Disagreement between the two is the reason fusion works. If they fail on the same
queries, fusion has nothing to add.

## 3. Fusion

`hybrid` row.

Look for: recall@10 at or above the better single retriever, with a starred paired delta
against `dense`. Fusion can score slightly below the best single retriever on nDCG when
one retriever is much stronger than the other; that is expected, and it is what the
reranker is for.

Optional ablations (environment variables, one at a time):

```bash
RRF_K=10  rag eval experiments/scifact_ladder.yaml     # more weight on top ranks
FETCH_K=100 rag eval experiments/scifact_ladder.yaml   # deeper candidate lists
BM25_STEMMING=false rag eval experiments/scifact_ladder.yaml
```

Tune on one dataset and confirm on another (`experiments/fiqa_ladder.yaml`), or you are
fitting the test set.

## 4. Reranking

Needs `pip install -e ".[rerank]"`. Rows `hybrid+rerank` and `dense+rerank`.

Look for:

- MRR@10 and nDCG@10 rise; recall@10 can rise too because the reranker pulls relevant
  candidates from ranks 11 to 50 into the top 10.
- `hybrid+rerank` vs `dense+rerank` isolates what the better candidate set contributes
  once a reranker is present.
- The latency column. This is the price. On CPU a large reranker over 50 candidates can
  take seconds; on a GPU, tens of milliseconds. Try a smaller model
  (`RERANKER_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2`) and report the
  quality-latency trade-off as two rows.

## 5. Answers and citation verification

```bash
rag eval experiments/scifact_ladder.yaml --answers
```

Look for:

- `faithfulness` and `correctness` for `dense` vs `hybrid+rerank`: does better retrieval
  produce better answers, or was the generator already the bottleneck?
- `<variant>` vs `<variant> + enforce`: citation precision should rise; watch
  `relevance` and `abstained` for the cost.
- Then audit: read 30 rows of `answers.jsonl` and note how often you agree with the judge.

SciFact queries are claims rather than questions, so answer metrics are more natural on
a question-style corpus (Track B, or the sample for a dry run).

## 6. Chunking sweep

On a corpus with long documents and a span-labeled eval set (docs/EVAL_SET.md):

```bash
cp experiments/custom_template.yaml experiments/mycorpus.yaml    # edit paths
rag eval experiments/mycorpus.yaml
```

Dry run on the sample: `rag eval experiments/sample_chunking.yaml`.

Look for:

- The "Indexes" table: chunk count and average size per chunker. More, smaller chunks
  cost more to embed and store.
- Whether structure-aware chunking beats fixed windows by more than the interval.
- Interaction with the retriever: overlap often helps dense retrieval more than BM25.
- Remember that span-mode scoring counts a hit only when one chunk holds at least half
  of the evidence, so a chunker that cuts evidence in two is penalized directly.

## 7. A second embedding model

Change `EMBEDDING_MODEL` and rerun. Chunks are reused; only vectors are rebuilt, in a new
collection. Results directories are timestamped, so both runs are kept.

## Results log template

```markdown
### 2026-MM-DD  scifact-ladder
Embedding: nomic-embed-text | Reranker: BAAI/bge-reranker-v2-m3 | Generator/Judge: ...
Hardware: ...

| variant | nDCG@10 | Recall@10 | MRR@10 | Δ nDCG@10 | p50 ms |
|---|---|---|---|---|---|

Observations:
- ...
Decision:
- ...
```

Write the observation and the decision each time. "Fusion added +0.0x recall
(significant); kept. RRF_K=10 changed nothing beyond the interval; kept the default." is
the kind of line that shows the numbers drove the design.
