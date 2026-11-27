"""Thin wrapper around Qdrant.

Two modes, same code path:
  * embedded (default): QDRANT_URL empty -> on-disk Qdrant inside this process. Zero
    setup, exact (brute-force) search; fine up to roughly 100k vectors.
  * server: QDRANT_URL=http://localhost:6333 -> the Qdrant container from
    docker-compose, with HNSW indexing and concurrent access.

Note: the embedded mode locks its directory, so only one process can use it at a time
(e.g. stop the API before running an eval, or switch to server mode).
"""

from __future__ import annotations

import uuid
from functools import lru_cache
from typing import Iterable

from qdrant_client import QdrantClient, models

from hybridrag.config import Settings, get_settings

_NS = uuid.UUID("6f1d3c1e-9f0a-4d0b-9a57-2b8a3a8f5c11")


def _point_id(chunk_id: str) -> str:
    # Qdrant point ids must be ints or UUIDs; derive a stable UUID from our chunk id.
    return str(uuid.uuid5(_NS, chunk_id))


class VectorStore:
    def __init__(self, client: QdrantClient):
        self.client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> "VectorStore":
        if settings.qdrant_url:
            return cls(QdrantClient(url=settings.qdrant_url, timeout=60))
        settings.qdrant_path.mkdir(parents=True, exist_ok=True)
        return cls(QdrantClient(path=str(settings.qdrant_path)))

    @classmethod
    def in_memory(cls) -> "VectorStore":
        return cls(QdrantClient(":memory:"))

    def exists(self, collection: str) -> bool:
        return self.client.collection_exists(collection)

    def count(self, collection: str) -> int:
        return self.client.count(collection, exact=True).count if self.exists(collection) else 0

    def recreate(self, collection: str, dim: int) -> None:
        if self.exists(collection):
            self.client.delete_collection(collection)
        self.client.create_collection(
            collection, vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE)
        )

    def upsert(self, collection: str, chunk_ids: list[str], vectors: list[list[float]], doc_ids: list[str]) -> None:
        points = [
            models.PointStruct(id=_point_id(cid), vector=vec, payload={"chunk_id": cid, "doc_id": did})
            for cid, vec, did in zip(chunk_ids, vectors, doc_ids)
        ]
        self.client.upsert(collection, points=points, wait=True)

    def search(self, collection: str, vector: list[float], k: int) -> list[tuple[str, float]]:
        res = self.client.query_points(collection, query=vector, limit=k, with_payload=True)
        return [(p.payload["chunk_id"], float(p.score)) for p in res.points]

    def collections(self) -> Iterable[str]:
        return [c.name for c in self.client.get_collections().collections]


@lru_cache
def get_vectorstore() -> VectorStore:
    return VectorStore.from_settings(get_settings())
