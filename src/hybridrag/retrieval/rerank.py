from __future__ import annotations

import threading
import time
from typing import Protocol

from hybridrag.core import Chunk, ScoredChunk
from hybridrag.retrieval.base import Retriever
from hybridrag.text import containment


class RerankerUnavailable(RuntimeError):
    """A "+rerank" variant was requested but the cross-encoder dependency is not installed."""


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

    def __init__(self, model_name: str, device: str = "", batch_size: int = 32, max_length: int = 512,
                 fp16: bool = True):
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as e:
            raise RerankerUnavailable(
                'Reranking needs the optional dependency: pip install -e ".[rerank]"  '
                "(install a CUDA build of torch first if you want GPU inference)"
            ) from e
        self.batch_size = batch_size
        self._model = CrossEncoder(model_name, device=device or None, max_length=max_length)
        self.device = str(self._model.device)
        # fp16 only where it helps: on CUDA it uses tensor cores; on CPU it is slow or unsupported.
        self.fp16 = fp16 and self.device.startswith("cuda")
        if self.fp16:
            self._model.model.half()
        # The name lands in eval reports, so it records the precision that produced the numbers.
        self.name = f"{model_name} ({self.device}, {'fp16' if self.fp16 else 'fp32'})"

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
        # Per-thread, because the API serves concurrent requests from a thread pool.
        self._local = threading.local()

    @property
    def last_rerank_ms(self) -> float | None:
        """Wall time of the scoring step in this thread's most recent retrieve() call."""
        return getattr(self._local, "rerank_ms", None)

    def retrieve(self, query: str, k: int) -> list[ScoredChunk]:
        candidates = self.base.retrieve(query, max(self.fetch_k, k))
        t0 = time.perf_counter()
        scores = self.reranker.score(query, [c.chunk for c in candidates])  # returns floats: GPU is synced
        self._local.rerank_ms = (time.perf_counter() - t0) * 1000
        # Stable sort: ties keep first-stage order.
        order = sorted(range(len(candidates)), key=lambda i: -scores[i])
        return [
            ScoredChunk(candidates[i].chunk, scores[i], {**candidates[i].trace, "rerank": scores[i], "pre_rerank_rank": i + 1})
            for i in order[:k]
        ]
