"""Retrieval metrics. Each takes one query's ranked list of unit ids plus that query's
gold units ({unit_id: gain}) and returns a float; the harness averages over queries.

Definitions (stated precisely because "recall@k" means different things in different
papers):

  hit@k      1 if at least one relevant unit is in the top k, else 0.
             (a.k.a. success@k. With one gold unit per query, hit@k == recall@k.)
  recall@k   |relevant units in top k| / |relevant units|. Macro-averaged over queries,
             as in trec_eval / BEIR.
  mrr@k      1 / rank of the first relevant unit, or 0 if none is in the top k.
  ndcg@k     DCG@k / IDCG@k with DCG = sum_i gain_i / log2(i + 1), i = 1..k, and IDCG the
             DCG of the ideal ordering of the gold units. Linear gain - the trec_eval
             `ndcg_cut` definition. tests/test_metrics.py checks these against
             pytrec_eval when it is installed.

recall@k tells you whether the evidence is *available* to the generator; MRR and nDCG
tell you whether it is *near the top*. First-stage changes (BM25, fusion) mostly move
recall; rerankers mostly move MRR/nDCG. Reading the two together is how you tell which
stage a problem belongs to.
"""

from __future__ import annotations

import math
from typing import Callable

Gold = dict[str, float]


def hit_at_k(ranked: list[str], gold: Gold, k: int) -> float:
    return 1.0 if any(u in gold for u in ranked[:k]) else 0.0


def recall_at_k(ranked: list[str], gold: Gold, k: int) -> float:
    if not gold:
        return 0.0
    return sum(1 for u in ranked[:k] if u in gold) / len(gold)


def mrr_at_k(ranked: list[str], gold: Gold, k: int) -> float:
    for i, u in enumerate(ranked[:k], start=1):
        if u in gold:
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked: list[str], gold: Gold, k: int) -> float:
    dcg = sum(gold.get(u, 0.0) / math.log2(i + 1) for i, u in enumerate(ranked[:k], start=1))
    ideal = sorted(gold.values(), reverse=True)[:k]
    idcg = sum(g / math.log2(i + 1) for i, g in enumerate(ideal, start=1))
    return dcg / idcg if idcg > 0 else 0.0


METRICS: dict[str, Callable[[list[str], Gold, int], float]] = {
    "hit": hit_at_k,
    "recall": recall_at_k,
    "mrr": mrr_at_k,
    "ndcg": ndcg_at_k,
}


def all_metrics(ranked: list[str], gold: Gold, ks: list[int]) -> dict[str, float]:
    return {f"{name}@{k}": fn(ranked, gold, k) for name, fn in METRICS.items() for k in ks}
