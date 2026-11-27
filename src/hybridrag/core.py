"""Core data types shared by every layer."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Document:
    id: str
    text: str
    title: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Chunk:
    """A contiguous span of a document.

    `start`/`end` are character offsets into the source document's text. Keeping them
    is what makes two things possible later:
      * citations that point at an exact location in the source, and
      * span-level relevance labels that survive a change of chunking strategy
        (see eval/dataset.py) - without that you cannot compare chunkers fairly.
    """

    id: str
    doc_id: str
    text: str
    start: int
    end: int
    title: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def index_text(self) -> str:
        """Text that gets embedded / BM25-indexed: title + body (the BEIR convention)."""
        return f"{self.title}\n{self.text}" if self.title else self.text

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Chunk":
        return cls(**d)


@dataclass(frozen=True)
class ScoredChunk:
    chunk: Chunk
    score: float
    # Per-stage provenance, e.g. {"dense_rank": 3, "bm25_rank": 1, "rrf": 0.032, "rerank": 0.97}.
    # Lets you answer "why did this chunk rank here?" from an API response or an eval dump.
    trace: dict[str, float] = field(default_factory=dict)
