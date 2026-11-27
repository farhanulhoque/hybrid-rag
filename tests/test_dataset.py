from hybridrag.core import Chunk, ScoredChunk
from hybridrag.eval.dataset import EvalExample, load_eval_set, ranked_units

from .conftest import SAMPLE_EVAL


def ch(doc: str, n: int, start: int, end: int) -> ScoredChunk:
    return ScoredChunk(Chunk(f"{doc}::{n}", doc, "", start, end), 1.0)


def test_doc_mode_collapses_chunks_to_documents():
    ex = EvalExample("q", "?", gold_docs={"d1": 1, "d2": 1})
    units = ranked_units(ex, [ch("d3", 0, 0, 10), ch("d1", 0, 0, 10), ch("d1", 1, 10, 20), ch("d2", 0, 0, 5)])
    assert units == ["d3", "d1", "d2"]
    assert ex.gold_units() == {"d1": 1.0, "d2": 1.0}


def test_span_mode_requires_covering_half_the_evidence():
    ex = EvalExample("q", "?", gold_spans=[{"doc_id": "d", "start": 100, "end": 200}])
    assert ranked_units(ex, [ch("d", 0, 0, 500)]) == ["span:0"]  # contains it
    assert ranked_units(ex, [ch("d", 0, 0, 160)]) == ["span:0"]  # covers 60%
    assert ranked_units(ex, [ch("d", 0, 0, 130)]) == ["chunk:d::0"]  # covers 30% -> miss
    assert ranked_units(ex, [ch("other", 0, 0, 500)]) == ["chunk:other::0"]  # wrong document


def test_span_mode_counts_a_span_once():
    ex = EvalExample("q", "?", gold_spans=[{"doc_id": "d", "start": 100, "end": 200}])
    units = ranked_units(ex, [ch("d", 0, 50, 250), ch("d", 1, 90, 210), ch("d", 2, 300, 400)])
    assert units == ["span:0", "chunk:d::2"]


def test_sample_eval_set_loads():
    examples = load_eval_set(SAMPLE_EVAL)
    assert len(examples) == 36
    assert all(e.mode == "span" and e.gold_answer for e in examples)
