from __future__ import annotations

from typing import Protocol

from hybridrag.core import Chunk, ScoredChunk
from hybridrag.retrieval.base import Retriever
from hybridrag.text import containment


class Reranker(Protocol):
    name: str

    def score(self, query: str, chunks: list[Chunk]) -> list[float]:
        """One relevance score per chunk (higher = more relevant)."""
        ...


class CrossEncoderReranker:
    """Cross-encoder reranker (sentence-transformers).

    A bi-encoder (the embedding model) encodes query and document *separately*, so it is
    fast enough to search millions of vectors but only compares two summary vectors. A
    cross-encoder reads query and document *together* with full attention between them:
    far more accurate, far too slow to run over a corpus. Hence the two-stage design:
    cheap retrieval for recall, then the expensive model on ~50 candidates for precision.
    """

    def __init__(self, model_name: str, device: str = "", batch_size: int = 32, max_length: int = 512):
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as e:
            raise RuntimeError(
                'Reranking needs the optional dependency: pip install -e ".[rerank]"  '
                "(install a CUDA build of torch first if you want GPU inference)"
            ) from e
        self.name = model_name
        self.batch_size = batch_size
        self._model = CrossEncoder(model_name, device=device or None, max_length=max_length)

    def score(self, query: str, chunks: list[Chunk]) -> list[float]:
        if not chunks:
            return []
        pairs = [(query, c.index_text()) for c in chunks]
        return [float(s) for s in self._model.predict(pairs, batch_size=self.batch_size, show_progress_bar=False)]


class LexicalOverlapReranker:
    """Stand-in reranker used with LLM_BACKEND=offline so the rerank code path can run
    in tests without downloading a model. It is not a real reranker."""

    name = "offline-lexical-overlap"

    def score(self, query: str, chunks: list[Chunk]) -> list[float]:
        return [containment(query, c.index_text()) for c in chunks]


class RerankedRetriever:
    """Wrap any retriever: fetch `fetch_k` candidates from it, rescore them with a
    reranker, return the best k."""

    def __init__(self, base: Retriever, reranker: Reranker, fetch_k: int = 50, name: str | None = None):
        self.base = base
        self.reranker = reranker
        self.fetch_k = fetch_k
        self.name = name or f"{base.name}+rerank"

    def retrieve(self, query: str, k: int) -> list[ScoredChunk]:
        candidates = self.base.retrieve(query, max(self.fetch_k, k))
        scores = self.reranker.score(query, [c.chunk for c in candidates])
        # Stable sort: ties keep first-stage order.
        order = sorted(range(len(candidates)), key=lambda i: -scores[i])
        return [
            ScoredChunk(candidates[i].chunk, scores[i], {**candidates[i].trace, "rerank": scores[i], "pre_rerank_rank": i + 1})
            for i in order[:k]
        ]
