# Sample corpus

Fourteen short documentation pages for **Tidewater**, a time-series database that does
not exist. The corpus is fictional on purpose: no model has seen it in training, so an
answer can only come from retrieval.

It exists for smoke tests, the test-suite and `rag demo`. With 14 documents and 36
questions it is far too small to support conclusions about retrieval quality; use a BEIR
dataset or your own corpus for that (see docs/EVAL_SET.md).

- `corpus/`            the documents
- `eval_source.json`   hand-written questions: document, verbatim evidence quote, gold answer
- `eval.jsonl`         generated from eval_source.json by `python scripts/build_sample_eval.py`
                       (evidence quotes are converted to character spans)
