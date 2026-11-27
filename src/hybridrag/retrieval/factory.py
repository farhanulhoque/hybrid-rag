"""Builds retrieval variants by name.

    dense | bm25 | hybrid            first-stage retrievers (hybrid = RRF(dense, bm25))
    <any of those>+rerank            ... followed by the cross-encoder

Components are built lazily and shared, so asking for "hybrid" and "hybrid+rerank" in the
same process builds the BM25 index and loads the reranker model once.
"""

from __future__ import annotations

from hybridrag.config import Settings
from hybridrag.ingest.index import Index
from hybridrag.llm.base import LLM
from hybridrag.retrieval.base import Retriever
from hybridrag.retrieval.bm25 import BM25Retriever
from hybridrag.retrieval.dense import DenseRetriever
from hybridrag.retrieval.fusion import FusionRetriever
from hybridrag.retrieval.rerank import CrossEncoderReranker, LexicalOverlapReranker, RerankedRetriever, Reranker
from hybridrag.vectorstore import VectorStore

FIRST_STAGE = ("dense", "bm25", "hybrid")
VARIANTS = tuple(v for b in FIRST_STAGE for v in (b, f"{b}+rerank"))

_reranker_cache: dict[tuple[str, str, bool], Reranker] = {}


def get_reranker(settings: Settings) -> Reranker:
    if settings.llm_backend == "offline":
        return LexicalOverlapReranker()
    key = (settings.reranker_model, settings.reranker_device, settings.reranker_fp16)
    if key not in _reranker_cache:
        _reranker_cache[key] = CrossEncoderReranker(
            settings.reranker_model, settings.reranker_device, settings.reranker_batch_size,
            fp16=settings.reranker_fp16,
        )
    return _reranker_cache[key]


class RetrievalStack:
    def __init__(self, index: Index, settings: Settings, llm: LLM, store: VectorStore, reranker: Reranker | None = None):
        self.index = index
        self.settings = settings
        self.llm = llm
        self.store = store
        self._reranker = reranker
        self._built: dict[str, Retriever] = {}

    def get(self, variant: str) -> Retriever:
        variant = variant.strip().lower()
        if variant not in VARIANTS:
            raise ValueError(f"Unknown retrieval variant {variant!r}. Choose from: {', '.join(VARIANTS)}")
        if variant in self._built:
            return self._built[variant]
        s = self.settings
        if variant == "dense":
            r: Retriever = DenseRetriever(self.index, self.llm, self.store)
        elif variant == "bm25":
            r = BM25Retriever(self.index, stemming=s.bm25_stemming)
        elif variant == "hybrid":
            r = FusionRetriever([self.get("dense"), self.get("bm25")], k_rrf=s.rrf_k, fetch_k=s.fetch_k,
                                weights=[1.0, s.rrf_bm25_weight])
        else:
            base = self.get(variant.removesuffix("+rerank"))
            if self._reranker is None:
                self._reranker = get_reranker(s)
            r = RerankedRetriever(base, self._reranker, fetch_k=s.fetch_k, name=variant)
        self._built[variant] = r
        return r
