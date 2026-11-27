"""Ingestion pipeline: corpus -> chunks -> embeddings -> index.

An *index* is identified by (corpus, chunker). On disk it is:

    data/indexes/<name>/chunks.jsonl     every chunk, with offsets and metadata
    data/indexes/<name>/manifest.json    how it was built (provenance for results tables)

plus one Qdrant collection per embedding model. BM25 is rebuilt in memory from
chunks.jsonl at load time (well under a second for tens of thousands of chunks), so
there is exactly one source of truth for "what are the chunks".
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from hybridrag.config import Settings
from hybridrag.core import Chunk
from hybridrag.ingest.chunkers import parse_chunker
from hybridrag.ingest.loaders import load_corpus
from hybridrag.llm.base import LLM
from hybridrag.vectorstore import VectorStore


log = logging.getLogger(__name__)

def slug(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()


def default_index_name(corpus_path: str | Path, chunker_spec: str) -> str:
    p = Path(corpus_path)
    # data/beir/scifact/corpus.jsonl -> "scifact", data/sample/corpus/ -> "sample"
    stem = p.parent.name if p.stem == "corpus" and p.parent.name else p.stem
    return f"{slug(stem)}__{slug(chunker_spec)}"


def collection_name(index_name: str, embedding_model: str) -> str:
    return f"{index_name}__{slug(embedding_model)}"


@dataclass
class Index:
    name: str
    chunks: list[Chunk]
    manifest: dict
    by_id: dict[str, Chunk] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.by_id:
            self.by_id = {c.id: c for c in self.chunks}

    @property
    def chunker(self) -> str:
        return self.manifest.get("chunker", "?")


def index_dir(settings: Settings, name: str) -> Path:
    return settings.indexes_dir / name


def list_indexes(settings: Settings) -> list[str]:
    d = settings.indexes_dir
    return sorted(p.name for p in d.iterdir() if (p / "manifest.json").exists()) if d.exists() else []


def load_index(settings: Settings, name: str) -> Index:
    d = index_dir(settings, name)
    if not (d / "manifest.json").exists():
        have = ", ".join(list_indexes(settings)) or "(none)"
        raise FileNotFoundError(f"No index named {name!r}. Existing indexes: {have}. Build one with `rag ingest`.")
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    with (d / "chunks.jsonl").open(encoding="utf-8") as f:
        chunks = [Chunk.from_dict(json.loads(line)) for line in f if line.strip()]
    return Index(name=name, chunks=chunks, manifest=manifest)


def resolve_index_name(settings: Settings, name: str | None) -> str:
    """Pick the index to use: explicit name > DEFAULT_INDEX > the only index that exists."""
    if name:
        return name
    if settings.default_index:
        return settings.default_index
    have = list_indexes(settings)
    if len(have) == 1:
        return have[0]
    if not have:
        raise FileNotFoundError("No indexes found. Build one with `rag ingest <corpus>` (or run `rag demo`).")
    raise ValueError(f"Several indexes exist ({', '.join(have)}); pass --index or set DEFAULT_INDEX.")


def ingest(
    corpus_path: str | Path,
    chunker_spec: str,
    *,
    settings: Settings,
    llm: LLM,
    store: VectorStore,
    name: str | None = None,
    force: bool = False,
    progress: Callable[[int, int], None] | None = None,
) -> Index:
    """Build (or reuse) the index for (corpus, chunker) and its vectors for the current
    embedding model. Idempotent: if chunks and vectors are already there, it is a no-op,
    which lets the experiment runner call it unconditionally."""
    chunker = parse_chunker(chunker_spec)
    name = name or default_index_name(corpus_path, chunker.spec)
    d = index_dir(settings, name)
    manifest_path = d / "manifest.json"

    index: Index | None = None
    if manifest_path.exists() and not force:
        index = load_index(settings, name)
        same_corpus = Path(index.manifest.get("corpus", "")).resolve() == Path(corpus_path).resolve()
        if index.manifest.get("chunker") != chunker.spec or not same_corpus:
            raise ValueError(
                f"Index {name!r} already exists with corpus={index.manifest.get('corpus')!r}, "
                f"chunker={index.manifest.get('chunker')!r}. Use a different --name or --force."
            )
        built_with = index.manifest.get("chunker_version", 1)
        if built_with != getattr(chunker, "version", 1):
            # Same spec string, different chunking code: the stored chunks are stale.
            log.warning("index %s was built with %s version %s; this code is version %s: rebuilding",
                        name, chunker.spec, built_with, getattr(chunker, "version", 1))
            index, force = None, True

    if index is None:
        t0 = time.time()
        chunks: list[Chunk] = []
        n_docs = 0
        for doc in load_corpus(corpus_path):
            n_docs += 1
            chunks.extend(chunker.split(doc))
        if not chunks:
            raise ValueError(f"Corpus {corpus_path} produced no chunks.")
        d.mkdir(parents=True, exist_ok=True)
        with (d / "chunks.jsonl").open("w", encoding="utf-8") as f:
            for c in chunks:
                f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
        words = [len(c.text.split()) for c in chunks]
        manifest = {
            "name": name,
            "corpus": Path(corpus_path).as_posix(),
            "chunker": chunker.spec,
            "chunker_version": getattr(chunker, "version", 1),
            "num_docs": n_docs,
            "num_chunks": len(chunks),
            "avg_chunk_words": round(sum(words) / len(words), 1),
            "max_chunk_words": max(words),
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "chunk_seconds": round(time.time() - t0, 2),
            "collections": {},
        }
        index = Index(name=name, chunks=chunks, manifest=manifest)

    # --- dense vectors for the current embedding model ---------------------
    coll = collection_name(name, llm.embedding_model)
    if force or store.count(coll) != len(index.chunks):
        t0 = time.time()
        bs = 128
        total = len(index.chunks)
        for i in range(0, total, bs):
            batch = index.chunks[i : i + bs]
            vectors = llm.embed_documents([c.index_text() for c in batch])
            if i == 0:
                store.recreate(coll, dim=len(vectors[0]))
            store.upsert(coll, [c.id for c in batch], vectors, [c.doc_id for c in batch])
            if progress:
                progress(min(i + bs, total), total)
        index.manifest.setdefault("collections", {})[llm.embedding_model] = {
            "collection": coll,
            "count": total,
            "embed_seconds": round(time.time() - t0, 2),
        }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(index.manifest, indent=2), encoding="utf-8")
    return index
