"""Eval-set format and the mapping from retrieved chunks to relevance judgments.

An eval example carries gold labels at one of two granularities:

  gold_docs   {doc_id: gain}                 document-level qrels (BEIR / TREC style)
  gold_spans  [{doc_id, start, end}, ...]    the exact evidence passage, as character
                                             offsets into the source document

Neither refers to chunk ids. That is deliberate: chunk ids change whenever the chunking
strategy changes, so chunk-level labels would make "compare chunkers" impossible (every
new chunker would need a new eval set, and the numbers would not be comparable).
Instead, retrieved chunks are mapped onto gold *units* at scoring time:

  doc mode    a chunk counts as its document. Several chunks of one document collapse
              to that document's best rank (standard practice for passage->doc eval).
  span mode   a chunk counts as hitting a gold span if it comes from the same document
              and covers at least half of the span. A chunker that cuts the evidence
              in two therefore *loses* the hit - exactly the failure we want chunking
              experiments to expose.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from hybridrag.core import ScoredChunk

SPAN_COVERAGE = 0.5


@dataclass
class EvalExample:
    id: str
    question: str
    gold_docs: dict[str, float] = field(default_factory=dict)
    gold_spans: list[dict[str, Any]] = field(default_factory=list)
    gold_answer: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def mode(self) -> str:
        return "span" if self.gold_spans else "doc"

    def gold_units(self) -> dict[str, float]:
        if self.gold_spans:
            return {f"span:{i}": float(sp.get("gain", 1.0)) for i, sp in enumerate(self.gold_spans)}
        return {d: float(g) for d, g in self.gold_docs.items() if g > 0}


def _unit_for(example: EvalExample, sc: ScoredChunk) -> str:
    c = sc.chunk
    if not example.gold_spans:
        return c.doc_id
    for i, sp in enumerate(example.gold_spans):
        if sp["doc_id"] != c.doc_id:
            continue
        overlap = min(c.end, sp["end"]) - max(c.start, sp["start"])
        if overlap >= SPAN_COVERAGE * (sp["end"] - sp["start"]):
            return f"span:{i}"
    return f"chunk:{c.id}"


def ranked_units(example: EvalExample, results: list[ScoredChunk]) -> list[str]:
    """Map a ranked chunk list to a ranked, de-duplicated list of units (first hit wins)."""
    seen: set[str] = set()
    out: list[str] = []
    for sc in results:
        u = _unit_for(example, sc)
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def load_eval_set(path: str | Path, reviewed_only: bool = False) -> list[EvalExample]:
    examples: list[EvalExample] = []
    with Path(path).open(encoding="utf-8") as f:
        for n, line in enumerate(f):
            if not line.strip():
                continue
            row = json.loads(line)
            ex = EvalExample(
                id=str(row.get("id", n)),
                question=row["question"],
                gold_docs={str(k): float(v) for k, v in (row.get("gold_docs") or {}).items()},
                gold_spans=row.get("gold_spans") or [],
                gold_answer=row.get("gold_answer"),
                meta=row.get("meta") or {},
            )
            status = ex.meta.get("status")
            if status == "rejected" or (reviewed_only and status != "accepted"):
                continue
            if not ex.gold_units():
                continue  # nothing to score against
            examples.append(ex)
    if not examples:
        raise ValueError(f"No usable eval examples in {path}")
    return examples


def read_rows(path: str | Path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_rows(path: str | Path, rows: list[dict]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def example_to_row(ex: EvalExample) -> dict:
    d = asdict(ex)
    return {k: v for k, v in d.items() if v not in ({}, [], None)}
