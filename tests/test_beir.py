import json
import urllib.error

import pytest

from hybridrag.eval import beir

RAW_CORPUS = [{"_id": "d1", "title": "T1", "text": "x"}, {"_id": "d2", "title": None, "text": "y"}]
RAW_QUERIES = {"q1": "first?", "q2": "second?", "q3": "no positives"}
RAW_QRELS = "query-id\tcorpus-id\tscore\nq1\td1\t1\nq2\td2\t2\nq3\td1\t0\nq9\td1\t1\n"


def _fake(source):
    def fetch(name, split, log):
        return list(RAW_CORPUS), dict(RAW_QUERIES), RAW_QRELS, {"source": source}
    return fetch


def test_auto_falls_back_to_hf_when_ukp_is_unreachable(tmp_path, monkeypatch):
    def down(name, split, log):
        raise urllib.error.URLError("timed out")

    monkeypatch.setattr(beir, "_fetch_ukp", down)
    monkeypatch.setattr(beir, "_fetch_hf", _fake("hf"))
    logs = []
    corpus, ev = beir.download_beir("toy", tmp_path, log=logs.append)
    assert any("falling back" in m for m in logs)
    assert json.loads((tmp_path / "toy" / "source.json").read_text())["source"] == "hf"
    assert [json.loads(l)["title"] for l in corpus.open()] == ["T1", ""]  # None -> ""
    rows = [json.loads(l) for l in ev.open()]
    # score-0 pairs dropped; qrels for unknown queries (q9) dropped
    assert {r["id"]: r["gold_docs"] for r in rows} == {"q1": {"d1": 1.0}, "q2": {"d2": 2.0}}


def test_explicit_ukp_source_does_not_fall_back(tmp_path, monkeypatch):
    def down(name, split, log):
        raise urllib.error.URLError("timed out")

    monkeypatch.setattr(beir, "_fetch_ukp", down)
    monkeypatch.setattr(beir, "_fetch_hf", _fake("hf"))
    with pytest.raises(OSError):
        beir.download_beir("toy", tmp_path, source="ukp", log=lambda m: None)


def test_tuning_split_does_not_touch_the_test_eval_set(tmp_path, monkeypatch):
    monkeypatch.setattr(beir, "_fetch_ukp", _fake("ukp"))
    _, test_eval = beir.download_beir("toy", tmp_path, split="test", log=lambda m: None)
    before = test_eval.read_text()
    _, dev_eval = beir.download_beir("toy", tmp_path, split="dev", log=lambda m: None)
    assert dev_eval.name == "eval-dev.jsonl" and test_eval.read_text() == before
    assert (tmp_path / "toy" / "source-dev.json").exists() and (tmp_path / "toy" / "source.json").exists()
