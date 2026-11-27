"""The one interface every retrieval strategy implements.

Design idea: *improvements are composition*. Fusion is a Retriever that wraps
Retrievers; reranking is a Retriever that wraps a Retriever. Because every variant has
the same shape, the eval harness can score "dense", "bm25", "hybrid" and
"hybrid+rerank" with the same code, and each layer's lift is a row in one table.
"""

from __future__ import annotations

from typing import Protocol

from hybridrag.core import ScoredChunk


class Retriever(Protocol):
    name: str

    def retrieve(self, query: str, k: int) -> list[ScoredChunk]:
        """Return up to k chunks, best first."""
        ...
