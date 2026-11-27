from __future__ import annotations

from hybridrag.core import ScoredChunk
from hybridrag.ingest.index import Index, collection_name
from hybridrag.llm.base import LLM
from hybridrag.vectorstore import VectorStore


class DenseRetriever:
    """Embedding similarity search (cosine) over Qdrant. This alone is the 'naive RAG'
    baseline that everything else is measured against."""

    name = "dense"

    def __init__(self, index: Index, llm: LLM, store: VectorStore):
        self.index = index
        self.llm = llm
        self.store = store
        self.collection = collection_name(index.name, llm.embedding_model)
        if store.count(self.collection) == 0:
            raise RuntimeError(
                f"Index {index.name!r} has no vectors for embedding model {llm.embedding_model!r}. "
                f"Run `rag ingest` again with the current EMBEDDING_MODEL."
            )

    def retrieve(self, query: str, k: int) -> list[ScoredChunk]:
        vec = self.llm.embed_query(query)
        hits = self.store.search(self.collection, vec, k)
        return [
            ScoredChunk(self.index.by_id[cid], score, {"dense_rank": rank, "dense": score})
            for rank, (cid, score) in enumerate(hits, start=1)
            if cid in self.index.by_id
        ]
