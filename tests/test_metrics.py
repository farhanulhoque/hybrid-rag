import math
import random

import pytest

from hybridrag.eval.metrics import all_metrics, hit_at_k, mrr_at_k, ndcg_at_k, recall_at_k


def test_hand_computed_values():
    ranked = ["a", "x", "b", "y", "c"]
    gold = {"a": 1.0, "b": 1.0, "z": 1.0}
    assert hit_at_k(ranked, gold, 1) == 1.0
    assert recall_at_k(ranked, gold, 1) == pytest.approx(1 / 3)
    assert recall_at_k(ranked, gold, 5) == pytest.approx(2 / 3)
    assert mrr_at_k(ranked, gold, 5) == 1.0
    assert mrr_at_k(["x", "y", "b"], gold, 5) == pytest.approx(1 / 3)
    assert mrr_at_k(["x", "y", "b"], gold, 2) == 0.0
    dcg = 1 / math.log2(2) + 1 / math.log2(4)
    idcg = 1 / math.log2(2) + 1 / math.log2(3) + 1 / math.log2(4)
    assert ndcg_at_k(ranked, gold, 5) == pytest.approx(dcg / idcg)


def test_perfect_and_empty_rankings():
    gold = {"a": 1.0, "b": 1.0}
    assert ndcg_at_k(["a", "b"], gold, 10) == pytest.approx(1.0)
    assert all(v == 0.0 for v in all_metrics([], gold, [1, 10]).values())
    assert ndcg_at_k(["a"], {}, 10) == 0.0


def test_graded_gains_prefer_higher_grade_first():
    gold = {"hi": 2.0, "lo": 1.0}
    assert ndcg_at_k(["hi", "lo"], gold, 10) == pytest.approx(1.0)
    assert ndcg_at_k(["lo", "hi"], gold, 10) < 1.0


def test_agrees_with_trec_eval():
    """Cross-check recall and nDCG against the reference implementation (trec_eval)."""
    pytrec_eval = pytest.importorskip("pytrec_eval")
    rng = random.Random(7)
    docs = [f"d{i}" for i in range(40)]
    qrels, run, mine = {}, {}, {}
    for q in range(60):
        gold = {d: rng.choice([1, 1, 2]) for d in rng.sample(docs, rng.randint(1, 5))}
        ranked = rng.sample(docs, 25)
        qrels[f"q{q}"] = gold
        # distinct, strictly decreasing scores -> no tie-breaking ambiguity
        run[f"q{q}"] = {d: float(100 - i) for i, d in enumerate(ranked)}
        mine[f"q{q}"] = (ranked, {d: float(g) for d, g in gold.items()})
    ev = pytrec_eval.RelevanceEvaluator(qrels, {"ndcg_cut.10", "recall.10", "ndcg_cut.5", "recall.5"})
    ref = ev.evaluate(run)
    for q, (ranked, gold) in mine.items():
        for k in (5, 10):
            assert ndcg_at_k(ranked, gold, k) == pytest.approx(ref[q][f"ndcg_cut_{k}"], abs=1e-4)
            assert recall_at_k(ranked, gold, k) == pytest.approx(ref[q][f"recall_{k}"], abs=1e-4)
