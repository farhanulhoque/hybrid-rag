import json

import pytest
from fastapi.testclient import TestClient

from hybridrag.api.app import create_app
from hybridrag.eval.harness import AnswerEvalConfig, ExperimentConfig, run_experiment
from hybridrag.eval.review import review_stats, wilson_interval
from hybridrag.eval.synth import build_eval_set, locate
from hybridrag.ingest.index import ingest, load_index
from hybridrag.retrieval.factory import RetrievalStack

from .conftest import SAMPLE_CORPUS, SAMPLE_EVAL


def test_ingest_is_idempotent_and_persisted(settings, llm, store):
    a = ingest(SAMPLE_CORPUS, "fixed:120:0", settings=settings, llm=llm, store=store)
    embedded = llm.stats()["embed_texts"]
    b = ingest(SAMPLE_CORPUS, "fixed:120:0", settings=settings, llm=llm, store=store)
    assert llm.stats()["embed_texts"] == embedded  # second call embedded nothing
    assert a.name == b.name == "sample__fixed-120-0"
    loaded = load_index(settings, a.name)
    assert len(loaded.chunks) == len(a.chunks) and loaded.manifest["num_docs"] == 14
    with pytest.raises(ValueError):
        ingest(SAMPLE_CORPUS, "fixed:50:0", settings=settings, llm=llm, store=store, name=a.name)


def test_experiment_end_to_end(settings, llm, store, tmp_path):
    cfg = ExperimentConfig(
        name="t", corpus=str(SAMPLE_CORPUS), eval_set=str(SAMPLE_EVAL),
        chunkers=["fixed:120:0", "structural:150"], variants=["dense", "bm25", "hybrid", "hybrid+rerank"],
        baseline="dense", ks=[1, 5, 10], bootstrap_samples=200,
        answers=AnswerEvalConfig(enabled=True, limit=6, top_k=3),
    )
    res = run_experiment(cfg, settings=settings, llm=llm, store=store, out_root=tmp_path / "results")
    assert len(res.rows) == 8 and res.baseline == "fixed:120:0 / dense" and res.num_queries == 36
    for r in res.rows:
        s = r.summary["ndcg@10"]
        assert 0 <= s["lo"] <= s["mean"] <= s["hi"] <= 1 and s["n"] == 36
        assert r.summary["recall@10"]["mean"] >= r.summary["recall@1"]["mean"]
        assert (r.label == res.baseline) == (not r.deltas)
    by = {r.label: r for r in res.rows}
    # lexical retrieval must find the identifier-style questions in this corpus
    assert by["fixed:120:0 / bm25"].summary["recall@10"]["mean"] > 0.8
    assert [a.label for a in res.answer_rows][:2] == ["fixed:120:0 / dense", "fixed:120:0 / dense + enforce"]
    assert {"faithfulness", "relevance", "correctness", "citation_precision", "abstained"} <= set(res.answer_rows[0].summary)

    out = res.out_dir
    summary = json.loads((out / "summary.json").read_text())
    assert summary["rows"][1]["delta_vs_baseline"]["ndcg@10"]["significant"] in (True, False)
    md = (out / "results.md").read_text()
    assert "LLM_BACKEND=offline" in md and "Lift over baseline" in md and "Answer quality" in md
    assert len((out / "per_query.jsonl").read_text().splitlines()) == 8 * 36
    answers = [json.loads(l) for l in (out / "answers.jsonl").read_text().splitlines()]
    assert len(answers) == 4 * 6
    assert {"relevance", "abstained"} <= set(answers[0]["answer"]["scores"])  # auditable per query


def test_api(settings, llm, store, sample_index):
    client = TestClient(create_app(settings, llm, store))
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["indexes"] == [sample_index.name]
    assert client.get("/indexes").json()["indexes"][0]["chunker"] == "fixed:120:0"

    r = client.post("/retrieve", json={"question": "What is error TW-4012?", "variant": "bm25", "k": 3}).json()
    assert r["variant"] == "bm25" and r["results"][0]["doc_id"] in {"compaction", "troubleshooting"}
    assert r["results"][0]["rank"] == 1 and "bm25_rank" in r["results"][0]["trace"]

    q = client.post("/query", json={"question": "When does the bootstrap token expire?", "variant": "hybrid+rerank"})
    body = q.json()
    assert q.status_code == 200 and body["citations"] and "bootstrap token" in body["answer"]
    assert body["verification"]["num_claims"] >= 1 and body["claims"][0]["verdict"] == "supported"
    assert {"retrieve", "generate", "verify", "total"} <= set(body["timings_ms"])

    assert client.post("/query", json={"question": "x", "variant": "nope"}).status_code == 400
    assert client.post("/query", json={"question": "x", "index": "missing"}).status_code == 404
    assert client.post("/query", json={"question": ""}).status_code == 422


def test_api_follow_up_is_rewritten_and_reported(settings, llm, store, sample_index):
    client = TestClient(create_app(settings, llm, store))
    history = [{"question": "When does the bootstrap token expire?", "answer": "30 minutes after start [1]."}]
    body = client.post("/query", json={"question": "And how do I get a new one?", "history": history}).json()
    assert body["standalone_question"] and "bootstrap token" in body["standalone_question"]
    t = body["timings_ms"]
    assert t["rewrite"] >= 0 and t["total"] == pytest.approx(t["rewrite"] + t["retrieve"] + t["generate"] + t["verify"], abs=0.5)
    plain = client.post("/query", json={"question": "When does the bootstrap token expire?"}).json()
    assert plain["standalone_question"] is None and "rewrite" not in plain["timings_ms"]
    r = client.post("/retrieve", json={"question": "And how do I get a new one?", "history": history}).json()
    assert r["standalone_question"] == body["standalone_question"]
    assert client.post("/query", json={"question": "x", "history": [{"question": ""}]}).status_code == 422


def _sse(text):
    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_stream_ends_with_the_same_response_as_query(settings, llm, store, sample_index):
    client = TestClient(create_app(settings, llm, store))
    body = {"question": "When does the bootstrap token expire?", "variant": "hybrid+rerank"}
    events = _sse(client.post("/query/stream", json=body).text)
    kinds = [k for k, _ in events]
    assert kinds[0] == "retrieved" and kinds[-1] == "done" and "token" in kinds
    streamed = "".join(d["text"] for k, d in events if k == "token").strip()
    done = events[-1][1]
    plain = client.post("/query", json=body).json()
    assert streamed == done["answer"] == plain["answer"]
    for key in ("citations", "claims", "verification", "retrieved", "abstained"):
        assert done[key] == plain[key], key
    assert events[0][1]["retrieved"] == plain["retrieved"]
    # follow-up: the rewrite is reported before any text
    hist = {**body, "question": "And how do I get a new one?", "history": [{"question": body["question"], "answer": plain["answer"]}]}
    first = _sse(client.post("/query/stream", json=hist).text)[0][1]
    assert first["standalone_question"] and "bootstrap token" in first["standalone_question"]
    assert client.post("/query/stream", json={"question": "x", "variant": "nope"}).status_code == 400


def test_ui_is_served_and_health_names_default_index(settings, llm, store, sample_index):
    client = TestClient(create_app(settings, llm, store))
    page = client.get("/")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert "/indexes" in page.text and "/health" in page.text  # the page talks to the real API
    assert "default_index" in client.get("/health").json()
    assert all(m["available"] for m in client.get("/indexes").json()["indexes"])  # vectors are in this store


def test_api_reports_missing_reranker_as_503(settings, llm, store, sample_index, monkeypatch):
    import hybridrag.retrieval.factory as factory
    from hybridrag.retrieval.rerank import RerankerUnavailable

    def missing(_settings):
        raise RerankerUnavailable('Reranking needs the optional dependency: pip install -e ".[rerank]"')

    monkeypatch.setattr(factory, "get_reranker", missing)
    client = TestClient(create_app(settings, llm, store))
    r = client.post("/query", json={"question": "x", "variant": "hybrid+rerank"})
    assert r.status_code == 503 and r.json()["error"] == "reranker_unavailable"
    assert client.post("/query", json={"question": "x", "variant": "hybrid"}).status_code == 200


def test_synthetic_eval_set_labels_are_chunking_invariant(settings, llm, store, sample_index):
    pool = RetrievalStack(sample_index, settings, llm, store).get("hybrid")
    rows, stats = build_eval_set(sample_index, llm, n=10, seed=1, pool_retriever=pool, pool_depth=3)
    assert len(rows) == 10 and stats["accepted"] == 10 and 0 < stats["yield"] <= 1
    docs = {c.doc_id: None for c in sample_index.chunks}
    assert max(sum(1 for r in rows if r["gold_spans"][0]["doc_id"] == d) for d in docs) <= 2
    full = {p.stem: p.read_text(encoding="utf-8") for p in SAMPLE_CORPUS.glob("*.md")}
    for r in rows:
        sp = r["gold_spans"][0]
        # the span indexes into the DOCUMENT, not the chunk it was generated from
        assert full[sp["doc_id"]][sp["start"] : sp["end"]] == r["meta"]["evidence"]
        assert r["meta"]["status"] == "unreviewed"


def test_locate_tolerates_whitespace_case_and_trailing_punctuation():
    text = "Alpha beta.\n  Gamma   delta epsilon zeta, and more."
    s, e = locate("gamma delta  epsilon zeta.", text)
    assert text[s:e] == "Gamma   delta epsilon zeta"
    assert locate("not in the text at all", text) is None


def test_review_stats_and_wilson():
    rows = [{"meta": {"status": s}} for s in ["accepted"] * 18 + ["rejected"] * 2 + ["unreviewed"] * 5]
    st = review_stats(rows)
    assert st["acceptance_rate"] == 0.9 and st["unreviewed"] == 5
    lo, hi = wilson_interval(18, 20)
    assert 0.69 < lo < 0.70 and 0.97 < hi < 0.98
