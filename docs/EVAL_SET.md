# Corpus and eval set

The eval set is the measuring instrument. If it is biased or noisy, every number built
on it is too. This document covers what to use and how to build one you can defend.

## Two tracks

Run both. They answer different questions.

| | Track A: benchmark | Track B: your corpus |
|---|---|---|
| Corpus | A BEIR dataset | Documents you choose |
| Labels | Human relevance judgments | Synthetic questions, human-reviewed |
| Shows | Your retrieval numbers are credible and comparable with published ones | You can build an evaluation for a corpus nobody has labeled |
| Weakness | Short documents; little to say about chunking | Label quality depends on your process |

If the *ordering* of variants agrees across both tracks, the lift is unlikely to be an
artifact of either label source.

## Track A: BEIR

```bash
rag data beir scifact
rag eval experiments/scifact_ladder.yaml
```

| Dataset | Docs | Test queries | Domain | Notes |
|---|---|---|---|---|
| `scifact` | 5,183 | 300 | Scientific claims vs abstracts | Small, fast; a good first target |
| `nfcorpus` | 3,633 | 323 | Medical / nutrition | Many relevant docs per query, graded |
| `fiqa` | 57,638 | 648 | Financial Q&A | Larger; embedding takes longer the first time |
| `arguana` | 8,674 | 1,406 | Counter-arguments | Long queries; lexical methods do well |

The downloader writes `data/beir/<name>/corpus.jsonl` and `eval.jsonl` (doc-level
`gold_docs` from the test qrels).

Caveats: BEIR judgments are incomplete (unjudged documents count as irrelevant, which
penalizes systems that find relevant documents the annotators never saw), and BEIR
documents are mostly single passages, so use one chunk per document (`fixed:400:0`
covers nearly all of them) and study chunking on Track B.

## Track B: your own corpus

### Choosing a corpus

Good properties: long, structured documents (so chunking matters); a mix of prose and
identifiers such as error codes, flags and API names (so lexical retrieval has something
to contribute); a few hundred to a few thousand documents; a license that lets you
publish examples. Technical documentation for an open-source project, a set of RFCs or
standards, or regulatory filings all fit.

Put files in a directory (`.md`, `.txt`, `.pdf`) or write a `.jsonl` with
`{"id", "title", "text"}` per line.

### Building the eval set

```bash
rag ingest data/mycorpus --chunker structural:300
rag evalset build --index mycorpus__structural-300 --out data/mycorpus_eval.jsonl \
    --n 200 --paraphrase --pool-depth 5
rag evalset review data/mycorpus_eval.jsonl --n 50
rag evalset stats data/mycorpus_eval.jsonl
```

What `build` does (`eval/synth.py`):

1. **Sample** chunks at random with a fixed seed, at least `--min-words` long, at most
   `--max-per-doc` per document so a few long documents do not dominate.
2. **Generate** one question, a short answer and a *verbatim evidence quote* per chunk.
   The prompt forbids references to "the passage" and asks for wording that differs from
   the source. The model may reply `{"skip": true}` for boilerplate.
3. **Filter** automatically and count each rejection reason:
   - `evidence_not_verbatim`: the quote is not found in the chunk. This catches
     hallucinated labels.
   - `not_self_contained`: the question refers to "this document" and similar.
   - `too_lexical`: more than 80% of the question's content words appear in the evidence.
   - `duplicate`: near-identical to an earlier question.
4. **Label** with the quote's character span *in the source document*. The label does
   not depend on the chunker that produced the passage.
5. **Paraphrase** (`--paraphrase`): a second pass rewrites each question to share fewer
   words with the source. The original wording is kept in `meta.question_original`.
6. **Pool** (`--pool-depth N`): for each question, the top N hybrid results other than
   the source passage are checked for whether they also answer it; those that do are
   added as extra gold spans. This reduces false negatives when several passages hold
   the answer.

The command prints the yield and the rejection counts. Keep them: "generated 200 from
310 attempts; rejected 61 for non-verbatim evidence, 24 too lexical, ..." is part of the
method.

### Human review

`rag evalset review` shows a random sample of unreviewed items with their evidence and
asks for accept, reject (with a reason) or edit. It saves after every decision.

Acceptance criteria:

1. The question is clear without seeing the passage.
2. The evidence answers it and the gold answer is correct.
3. A real user could plausibly ask it.
4. It is specific enough that this passage is *the* answer, not one of many.

`rag evalset stats` reports the acceptance rate with a 95% Wilson interval, for example
"accepted 44 of 50 reviewed (88%, 95% CI 76% to 94%)". That is the statement that the
unreviewed remainder is mostly sound. Rejected items are dropped automatically; set
`reviewed_only: true` to score on accepted items alone.

A reasonable target: 200 to 300 questions, at least 50 reviewed. Below about 100
queries the confidence intervals are too wide to separate neighbouring variants.

### Known biases of synthetic questions, and what to do

| Bias | Effect | Mitigation |
|---|---|---|
| Lexical leakage: questions reuse source wording | Flatters BM25 | Lexical filter, `--paraphrase`, report `mean_lexical_overlap` |
| Generator-embedding affinity | Flatters dense retrieval if both models share training data | Use different families; check against Track A |
| Single-passage questions | No multi-hop, no "not in the corpus" | Hand-write a small hard subset |
| Easy questions (first sentence, definitions) | Compresses differences at the top | Review criterion 4; cap per document |
| Pooling uses your own retriever | Extra labels favour what hybrid already finds | Keep `pooled: true` marked; report with and without |
| Generation-unit affinity: questions are written from one chunker's passages | That chunker wins any chunking comparison. Measured on Kubernetes docs: structural:300 beat fixed:200 by +0.064 nDCG with questions from structural chunks, and lost by -0.093 with questions from fixed:200 chunks (both significant) | Do not rank chunkers on single-source synthetic questions. Generate a control set from a different chunker (`experiments/k8s_chunking_control.yaml`); trust only conclusions that hold on both, or use hand-written questions |
| One annotator | Unmeasured subjectivity | Have a second person review 30 items; report agreement |

State these in your write-up. Naming the limits of your own instrument is part of the
result.

### A hand-written hard subset

Twenty to thirty questions you write yourself are worth more than their count: questions
phrased the way a confused user would phrase them, questions that hinge on an identifier,
questions with a near-miss distractor passage. (Questions with no answer in the corpus
would measure abstention; the harness skips examples without gold labels today, so that
is an extension; `data/k8s_unanswerable.jsonl` and `scripts/eval_abstention.py` measure it separately.) `data/sample/eval_source.json` shows a convenient authoring
format (question, document, verbatim evidence, answer) and
`scripts/build_sample_eval.py` turns quotes into spans, failing if a quote is not found.

## The bundled sample

`data/sample/` holds 14 fictional documentation pages and 36 hand-written questions
tagged `semantic` or `keyword`. It is fictional so that no model knows the answers from
training. It is for smoke tests only: 36 queries cannot separate variants.
