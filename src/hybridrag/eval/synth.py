"""Semi-automated eval-set construction.

Pipeline (see docs/EVAL_SET.md for the reasoning and the known biases):

  1. sample   chunks, stratified across documents (seeded, capped per document)
  2. generate one question + short answer + VERBATIM evidence quote per chunk (LLM)
  3. filter   automatically:
                - evidence must be found verbatim in the chunk  (kills hallucinated labels)
                - question must be self-contained                (no "in this passage...")
                - question must not copy the evidence wording    (lexical-leakage guard)
                - no near-duplicate questions
  4. label    the evidence quote's character span in the source document becomes the
              gold label -> chunking-invariant (see eval/dataset.py)
  5. pool     (optional) check the top results of a retriever for other passages that
              also answer the question and add them as gold, reducing false negatives
  6. review   a human accepts/rejects a sample: `rag evalset review` (eval/review.py)
"""

from __future__ import annotations

import random
import re
from collections import Counter
from typing import Callable

from hybridrag.generate.prompts import PARAPHRASE_SYSTEM, POOL_SYSTEM, SYNTH_SYSTEM
from hybridrag.ingest.index import Index
from hybridrag.llm.base import LLM
from hybridrag.retrieval.base import Retriever
from hybridrag.text import containment, content_tokens, count_words

_META_REF = re.compile(
    r"\b(the|this|that|above|given|following)\s+(passage|document|text|excerpt|article|context|paragraph|author|section)\b"
    r"|\baccording to the\b|\bmentioned (in|above)\b",
    re.IGNORECASE,
)
MAX_LEXICAL_OVERLAP = 0.8


def locate(evidence: str, haystack: str) -> tuple[int, int] | None:
    """Find a quote in text, tolerant of whitespace differences, quote marks and case."""
    words = evidence.strip().strip("\"'“”").split()
    if len(words) < 3:
        return None
    pattern = r"\s+".join(re.escape(w) for w in words)
    m = re.search(pattern, haystack) or re.search(pattern, haystack, re.IGNORECASE)
    if m is None and words[-1][-1:] in ".!?,;:":
        pattern = r"\s+".join(re.escape(w) for w in [*words[:-1], words[-1][:-1]])
        m = re.search(pattern, haystack, re.IGNORECASE)
    return (m.start(), m.end()) if m else None


def _jaccard(a: str, b: str) -> float:
    ta, tb = set(content_tokens(a)), set(content_tokens(b))
    return len(ta & tb) / len(ta | tb) if ta | tb else 0.0


def build_eval_set(
    index: Index,
    llm: LLM,
    n: int,
    *,
    seed: int = 0,
    min_words: int = 40,
    max_per_doc: int = 2,
    paraphrase: bool = False,
    pool_retriever: Retriever | None = None,
    pool_depth: int = 0,
    model: str | None = None,
    track: Callable[[list, str], object] = lambda it, desc: it,
) -> tuple[list[dict], dict]:
    candidates = [c for c in index.chunks if count_words(c.text) >= min_words]
    random.Random(seed).shuffle(candidates)
    rows: list[dict] = []
    rejects: Counter[str] = Counter()
    per_doc: Counter[str] = Counter()
    attempts = 0

    for chunk in track(candidates[: n * 4], "generating questions"):
        if len(rows) >= n:
            break
        if per_doc[chunk.doc_id] >= max_per_doc:
            continue
        attempts += 1
        try:
            out = llm.chat_json(
                [{"role": "system", "content": SYNTH_SYSTEM},
                 {"role": "user", "content": f"Title: {chunk.title}\n\nPassage:\n{chunk.text}"}],
                model=model, temperature=0.3,
                meta={"task": "synth_question", "chunk_text": chunk.text, "title": chunk.title},
            )
        except ValueError:
            rejects["bad_json"] += 1
            continue
        if not isinstance(out, dict) or out.get("skip"):
            rejects["model_skipped"] += 1
            continue
        q, ans, ev = (str(out.get(k, "")).strip() for k in ("question", "answer", "evidence"))
        if not (q and ans and ev):
            rejects["missing_fields"] += 1
            continue
        span = locate(ev, chunk.text)
        if span is None:
            rejects["evidence_not_verbatim"] += 1
            continue
        if _META_REF.search(q):
            rejects["not_self_contained"] += 1
            continue
        original = None
        if paraphrase:
            try:
                p = llm.chat_json(
                    [{"role": "system", "content": PARAPHRASE_SYSTEM}, {"role": "user", "content": q}],
                    model=model, temperature=0.3, meta={"task": "paraphrase", "question": q},
                )
                if isinstance(p, dict) and str(p.get("question", "")).strip():
                    original, q = q, str(p["question"]).strip()
            except ValueError:
                pass
        overlap = containment(q, chunk.text[span[0] : span[1]])
        if overlap > MAX_LEXICAL_OVERLAP:
            rejects["too_lexical"] += 1
            continue
        if any(_jaccard(q, r["question"]) > 0.8 for r in rows):
            rejects["duplicate"] += 1
            continue
        per_doc[chunk.doc_id] += 1
        rows.append({
            "id": f"syn-{len(rows):04d}",
            "question": q,
            "gold_spans": [{"doc_id": chunk.doc_id, "start": chunk.start + span[0], "end": chunk.start + span[1]}],
            "gold_answer": ans,
            "meta": {
                "status": "unreviewed",
                "source": "synthetic",
                "source_chunk": chunk.id,
                "evidence": chunk.text[span[0] : span[1]],
                "lexical_overlap": round(overlap, 3),
                "generator_model": model or llm.chat_model,
                **({"question_original": original} if original else {}),
            },
        })

    pooled = 0
    if pool_retriever is not None and pool_depth > 0:
        for row in track(rows, "pooling extra relevant passages"):
            gold = row["gold_spans"][0]
            for sc in pool_retriever.retrieve(row["question"], pool_depth):
                c = sc.chunk
                if c.doc_id == gold["doc_id"] and min(c.end, gold["end"]) > max(c.start, gold["start"]):
                    continue  # this is the source passage itself
                try:
                    verdict = llm.chat_json(
                        [{"role": "system", "content": POOL_SYSTEM},
                         {"role": "user", "content": f"QUESTION: {row['question']}\nREFERENCE ANSWER: "
                                                     f"{row['gold_answer']}\n\nPASSAGE:\n{c.text}"}],
                        model=model, temperature=0.0,
                        meta={"task": "pool_judge", "gold": row["gold_answer"], "passage": c.text},
                    )
                except ValueError:
                    continue
                if isinstance(verdict, dict) and verdict.get("answers") is True:
                    row["gold_spans"].append({"doc_id": c.doc_id, "start": c.start, "end": c.end, "pooled": True})
                    pooled += 1

    stats = {
        "requested": n, "accepted": len(rows), "attempts": attempts,
        "yield": round(len(rows) / attempts, 3) if attempts else 0.0,
        "rejected": dict(rejects), "pooled_extra_spans": pooled,
        "mean_lexical_overlap": round(sum(r["meta"]["lexical_overlap"] for r in rows) / len(rows), 3) if rows else None,
    }
    return rows, stats
