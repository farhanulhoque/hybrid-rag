import pytest

from hybridrag.core import Chunk, ScoredChunk
from hybridrag.retrieval.factory import VARIANTS, RetrievalStack
from hybridrag.retrieval.fusion import reciprocal_rank_fusion
from hybridrag.retrieval.rerank import RerankedRetriever


def sc(cid: str, score: float = 0.0) -> ScoredChunk:
    return ScoredChunk(Chunk(cid, cid, cid, 0, 1), score)


def test_rrf_formula():
    fused = reciprocal_rank_fusion([[sc("a"), sc("b")], [sc("b"), sc("c")]], k_rrf=60)
    scores = {f.chunk.id: f.score for f in fused}
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["c"] == pytest.approx(1 / 62)
    assert [f.chunk.id for f in fused] == ["b", "a", "c"]


def test_rrf_ignores_score_scale_and_is_deterministic_on_ties():
    a = reciprocal_rank_fusion([[sc("x", 0.9), sc("y", 0.8)], [sc("y", 1e6), sc("x", 1.0)]])
    assert [f.chunk.id for f in a] == ["x", "y"]  # exact tie -> ordered by id
    assert a[0].score == pytest.approx(a[1].score)


def test_rrf_weights():
    fused = reciprocal_rank_fusion([[sc("a")], [sc("b")]], weights=[1.0, 3.0])
    assert fused[0].chunk.id == "b"


def test_bm25_finds_exact_identifiers(sample_index, settings, llm, store):
    bm25 = RetrievalStack(sample_index, settings, llm, store).get("bm25")
    top = bm25.retrieve("TW-5030", 3)
    assert top and top[0].chunk.doc_id == "replication"
    assert bm25.retrieve("qqqzzz nonexistentterm", 5) == []


def test_bm25_stemming_matches_inflections(sample_index, settings, llm, store):
    bm25 = RetrievalStack(sample_index, settings, llm, store).get("bm25")
    assert any(r.chunk.doc_id == "backup_restore" for r in bm25.retrieve("snapshotting incrementally", 3))


@pytest.mark.parametrize("variant", VARIANTS)
def test_every_variant_returns_ranked_unique_chunks(variant, sample_index, settings, llm, store):
    r = RetrievalStack(sample_index, settings, llm, store).get(variant)
    out = r.retrieve("How long is the bootstrap token valid?", 5)
    assert 0 < len(out) <= 5
    assert len({o.chunk.id for o in out}) == len(out)
    assert [o.score for o in out] == sorted((o.score for o in out), reverse=True)


def test_hybrid_trace_records_both_retrievers(sample_index, settings, llm, store):
    out = RetrievalStack(sample_index, settings, llm, store).get("hybrid").retrieve("write-ahead log fsync", 3)
    assert "rrf" in out[0].trace and {"dense_rank", "bm25_rank"} & set(out[0].trace)


def test_reranker_reorders_candidates():
    class Base:
        name = "base"

        def retrieve(self, query, k):
            return [sc("a"), sc("b"), sc("c")][:k]

    class Reverse:
        name = "reverse"

        def score(self, query, chunks):
            return [float(i) for i in range(len(chunks))]

    out = RerankedRetriever(Base(), Reverse(), fetch_k=3).retrieve("q", 2)
    assert [o.chunk.id for o in out] == ["c", "b"]
    assert out[0].trace["pre_rerank_rank"] == 3


def test_rerank_time_is_reported_as_a_component_of_retrieve(sample_index, settings, llm, store):
    import time

    from hybridrag.generate.generator import Generator
    from hybridrag.pipeline import RAGPipeline

    class Slow:
        name = "slow"

        def score(self, query, chunks):
            time.sleep(0.05)
            return [0.0] * len(chunks)

    base = RetrievalStack(sample_index, settings, llm, store).get("hybrid")
    rr = RerankedRetriever(base, Slow(), fetch_k=10)
    assert rr.last_rerank_ms is None
    t = RAGPipeline(rr, Generator(llm)).run("How long is the bootstrap token valid?").timings_ms
    assert 50 <= t["rerank"] <= t["retrieve"]
    assert t["total"] == pytest.approx(t["retrieve"] + t["generate"])  # rerank not double-counted


def test_unknown_variant(sample_index, settings, llm, store):
    with pytest.raises(ValueError):
        RetrievalStack(sample_index, settings, llm, store).get("magic")


def test_relevance_gate_abstains_without_calling_the_model(sample_index, settings, llm, store):
    from hybridrag.generate.generator import Generator
    from hybridrag.pipeline import RAGPipeline

    rr = RetrievalStack(sample_index, settings, llm, store).get("hybrid+rerank")
    gated = RAGPipeline(rr, Generator(llm), abstain_below=1.01)  # above any score: always gates
    calls = llm.stats()["chat_calls"]
    res = gated.run("When does the bootstrap token expire?")
    assert res.answer.abstained and res.abstain_reason == "low_relevance"
    assert llm.stats()["chat_calls"] == calls and res.timings_ms["generate"] == 0.0
    events = list(gated.run_stream("When does the bootstrap token expire?"))
    assert events[-1][1].abstain_reason == "low_relevance" and llm.stats()["chat_calls"] == calls
    # off by default: the model answers
    assert RAGPipeline(rr, Generator(llm)).run("When does the bootstrap token expire?").abstain_reason is None
