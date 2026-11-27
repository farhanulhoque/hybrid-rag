from __future__ import annotations

from hybridrag.core import ScoredChunk
from hybridrag.retrieval.base import Retriever


def reciprocal_rank_fusion(
    ranked_lists: list[list[ScoredChunk]], k_rrf: int = 60, weights: list[float] | None = None
) -> list[ScoredChunk]:
    """Reciprocal Rank Fusion (Cormack, Clarke & Buettcher, SIGIR 2009).

        score(d) = sum over lists L of  w_L / (k_rrf + rank_L(d))        rank is 1-based

    Why RRF rather than adding scores: cosine similarities (~0.3-0.9) and BM25 scores
    (unbounded, corpus-dependent) live on incomparable scales. RRF only uses *ranks*, so
    it needs no score normalisation and no training data. k_rrf=60 is the value from the
    paper; it damps the influence of the very top ranks so that a document ranked
    moderately well by both retrievers can beat one ranked #1 by a single retriever.
    """
    weights = weights or [1.0] * len(ranked_lists)
    scores: dict[str, float] = {}
    chunks: dict[str, ScoredChunk] = {}
    traces: dict[str, dict[str, float]] = {}
    for results, w in zip(ranked_lists, weights):
        for rank, sc in enumerate(results, start=1):
            cid = sc.chunk.id
            scores[cid] = scores.get(cid, 0.0) + w / (k_rrf + rank)
            chunks.setdefault(cid, sc)
            traces.setdefault(cid, {}).update(sc.trace)
    # Sort by fused score; break exact ties by chunk id so results are deterministic.
    order = sorted(scores, key=lambda cid: (-scores[cid], cid))
    return [ScoredChunk(chunks[cid].chunk, scores[cid], {**traces[cid], "rrf": scores[cid]}) for cid in order]


class FusionRetriever:
    """Hybrid retrieval: run several retrievers and fuse their rankings with RRF."""

    def __init__(
        self,
        retrievers: list[Retriever],
        k_rrf: int = 60,
        fetch_k: int = 50,
        weights: list[float] | None = None,
        name: str = "hybrid",
    ):
        self.retrievers = retrievers
        self.k_rrf = k_rrf
        self.fetch_k = fetch_k
        self.weights = weights
        self.name = name

    def retrieve(self, query: str, k: int) -> list[ScoredChunk]:
        depth = max(self.fetch_k, k)
        lists = [r.retrieve(query, depth) for r in self.retrievers]
        return reciprocal_rank_fusion(lists, self.k_rrf, self.weights)[:k]
