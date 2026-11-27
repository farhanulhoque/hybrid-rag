from __future__ import annotations

import logging

import bm25s

from hybridrag.core import ScoredChunk
from hybridrag.ingest.index import Index

logging.getLogger("bm25s").setLevel(logging.WARNING)  # it logs index builds at DEBUG via the root handler


def _stemmer(enabled: bool):
    if not enabled:
        return None
    try:
        import Stemmer  # PyStemmer

        return Stemmer.Stemmer("english")
    except ImportError:  # pragma: no cover - PyStemmer is a core dependency
        return None


class BM25Retriever:
    """Lexical retrieval with Okapi BM25 (bm25s, Lucene-style scoring).

    Catches what embeddings miss: exact identifiers, rare terms, numbers, acronyms.
    Stemming is on by default (so "replicas" matches "replica") and can be turned off
    with BM25_STEMMING=false to measure what it buys.
    """

    name = "bm25"

    def __init__(self, index: Index, stemming: bool = True, k1: float = 1.5, b: float = 0.75):
        self.index = index
        self._stem = _stemmer(stemming)
        corpus_tokens = self._tokenize([c.index_text() for c in index.chunks])
        self._bm25 = bm25s.BM25(k1=k1, b=b)
        self._bm25.index(corpus_tokens, show_progress=False)

    def _tokenize(self, texts: list[str]) -> list[list[str]]:
        return bm25s.tokenize(texts, stopwords="en", stemmer=self._stem, return_ids=False, show_progress=False)

    def retrieve(self, query: str, k: int) -> list[ScoredChunk]:
        q = self._tokenize([query])
        if not q[0]:
            return []
        k = min(k, len(self.index.chunks))
        res = self._bm25.retrieve(q, k=k, show_progress=False)
        out: list[ScoredChunk] = []
        for rank, (i, score) in enumerate(zip(res.documents[0], res.scores[0]), start=1):
            if score <= 0:  # bm25s pads with zero-score documents; those are not matches
                break
            out.append(ScoredChunk(self.index.chunks[int(i)], float(score), {"bm25_rank": rank, "bm25": float(score)}))
        return out
