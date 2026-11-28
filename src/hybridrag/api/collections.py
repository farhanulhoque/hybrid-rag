"""Collections managed from the web UI: upload documents, index them in the background,
name them, suggest example questions, delete uploaded ones.

Uploaded files live in DATA_DIR/uploads/<slug>/ and are indexed with the same `ingest()`
as `rag ingest`. Display names, example questions and an "uploaded" flag live in a small
registry, DATA_DIR/collections.json, so built-in indexes can be renamed too without touching
their manifests.
"""

from __future__ import annotations

import json
import random
import re
import shutil
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from hybridrag.config import Settings
from hybridrag.ingest.index import collection_name, default_index_name, index_dir, ingest, load_index, slug
from hybridrag.llm.base import LLM
from hybridrag.vectorstore import VectorStore

ALLOWED = {".md", ".txt", ".pdf"}
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_TOTAL_BYTES = 200 * 1024 * 1024
MAX_FILES = 1000
MAX_NAME = 60

SUGGEST_SYSTEM = """You suggest example questions for a document search app. Given one passage, write ONE short, natural question (at most 14 words) that a user might ask and that this passage answers. Do not mention "the passage" or "the document".

Reply with JSON only: {"question": "..."}"""


class UploadError(ValueError):
    """A problem with the uploaded files or names; reported to the user as a 400."""


# --------------------------------------------------------------------- registry
_lock = threading.Lock()


def _registry_path(settings: Settings) -> Path:
    return settings.data_dir / "collections.json"


def load_registry(settings: Settings) -> dict[str, dict[str, Any]]:
    p = _registry_path(settings)
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


def _update(settings: Settings, index: str, **fields: Any) -> None:
    with _lock:
        reg = load_registry(settings)
        reg.setdefault(index, {}).update(fields)
        p = _registry_path(settings)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(p)


def _forget(settings: Settings, index: str) -> None:
    with _lock:
        reg = load_registry(settings)
        reg.pop(index, None)
        _registry_path(settings).write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name or "").strip()
    if not name:
        raise UploadError("Give the collection a name.")
    if len(name) > MAX_NAME:
        raise UploadError(f"Names can be at most {MAX_NAME} characters.")
    return name


def rename(settings: Settings, index: str, display_name: str) -> None:
    load_index(settings, index)  # raises FileNotFoundError for an unknown index
    _update(settings, index, display_name=clean_name(display_name))


# ------------------------------------------------------------------------ files
def safe_filename(raw: str) -> str:
    """Base name only (no directories, no traversal), safe characters, allowed type."""
    name = Path(raw.replace("\\", "/")).name
    stem, suffix = Path(name).stem, Path(name).suffix.lower()
    if suffix not in ALLOWED:
        raise UploadError(f"{name or raw!r}: only .md, .txt and .pdf files can be added.")
    stem = re.sub(r"[^A-Za-z0-9._ -]+", "_", stem).strip(" .") or "document"
    return f"{stem[:120]}{suffix}"


def save_files(folder: Path, files: list[tuple[str, bytes]]) -> list[str]:
    if not files:
        raise UploadError("Choose at least one file.")
    if len(files) > MAX_FILES:
        raise UploadError(f"At most {MAX_FILES} files at a time.")
    if sum(len(b) for _, b in files) > MAX_TOTAL_BYTES:
        raise UploadError(f"At most {MAX_TOTAL_BYTES // 2**20} MB per upload.")
    prepared = []
    for raw, data in files:
        name = safe_filename(raw)
        if len(data) > MAX_FILE_BYTES:
            raise UploadError(f"{name}: files can be at most {MAX_FILE_BYTES // 2**20} MB.")
        if not data.strip():
            raise UploadError(f"{name} is empty.")
        prepared.append((name, data))
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    for name, data in prepared:
        target = folder / name
        n = 2
        while target.exists():  # never overwrite an earlier upload
            target = folder / f"{Path(name).stem} ({n}){Path(name).suffix}"
            n += 1
        target.write_bytes(data)
        saved.append(target.name)
    return saved


def chunker_for(folder: Path) -> str:
    """Markdown with headings is split by section; everything else in fixed windows."""
    suffixes = {p.suffix.lower() for p in folder.iterdir() if p.is_file()}
    return "structural:300" if suffixes == {".md"} else "fixed:200:0"


# ------------------------------------------------------------------------- jobs
@dataclass
class Job:
    id: str
    display_name: str
    status: str = "queued"  # queued | indexing | embedding | suggesting | ready | error
    done: int = 0
    total: int = 0
    index: str | None = None
    files: list[str] = field(default_factory=list)
    error: str | None = None
    started: float = field(default_factory=time.time)

    def view(self) -> dict[str, Any]:
        return asdict(self)


class Collections:
    """Background indexing of uploaded documents. One job runs at a time (embedding is the
    bottleneck and shares the model server with queries)."""

    def __init__(self, settings: Settings, llm: LLM, store: VectorStore, on_change: Callable[[str], None]):
        self.settings, self.llm, self.store = settings, llm, store
        self.on_change = on_change  # drop cached retrieval stacks for an index
        self.jobs: dict[str, Job] = {}
        self._run_lock = threading.Lock()

    @property
    def uploads(self) -> Path:
        return self.settings.data_dir / "uploads"

    def start(self, display_name: str, files: list[tuple[str, bytes]], add_to: str | None = None) -> Job:
        reg = load_registry(self.settings)
        if add_to:
            entry = reg.get(add_to) or {}
            if not entry.get("uploaded"):
                raise UploadError("Files can only be added to collections created here.")
            folder = Path(entry["folder"])
            display_name = entry.get("display_name") or display_name
        else:
            display_name = clean_name(display_name)
            base = slug(display_name) or "collection"
            folder, n = self.uploads / base, 2
            while folder.exists():
                folder, n = self.uploads / f"{base}-{n}", n + 1
        saved = save_files(folder, files)
        job = Job(id=uuid.uuid4().hex[:12], display_name=display_name, files=saved)
        self.jobs[job.id] = job
        threading.Thread(target=self._run, args=(job, folder, add_to), daemon=True).start()
        return job

    def _run(self, job: Job, folder: Path, add_to: str | None) -> None:
        with self._run_lock:
            try:
                job.status = "indexing"
                spec = chunker_for(folder)
                name = add_to or default_index_name(folder, spec)
                if add_to:
                    old = load_index(self.settings, add_to).manifest.get("chunker")
                    if old != spec:  # e.g. a PDF added to a markdown collection: rebuild it
                        self._drop_index(add_to)
                        name = default_index_name(folder, spec)

                def progress(done: int, total: int) -> None:
                    job.status, job.done, job.total = "embedding", done, total

                index = ingest(folder, spec, settings=self.settings, llm=self.llm, store=self.store,
                               name=name, force=bool(add_to), progress=progress)
                job.index = index.name
                entry = load_registry(self.settings).get(add_to or "", {})
                _update(self.settings, index.name, display_name=job.display_name, uploaded=True,
                        folder=folder.as_posix(), examples=entry.get("examples", []))
                if add_to and add_to != index.name:
                    _forget(self.settings, add_to)
                self.on_change(index.name)
                job.status = "suggesting"
                examples = self._suggest(index)
                if examples:
                    _update(self.settings, index.name, examples=examples)
                job.status = "ready"
            except Exception as e:  # noqa: BLE001 - surfaced to the UI through the job
                job.status, job.error = "error", str(e) or type(e).__name__

    def _suggest(self, index, n: int = 4) -> list[str]:
        """Example questions for the start screen, written by the chat model from random
        passages. Best effort: any failure just means fewer suggestions."""
        chunks = [c for c in index.chunks if len(c.text.split()) >= 40]
        random.Random(0).shuffle(chunks)
        out: list[str] = []
        for c in chunks[: n * 2]:
            try:
                res = self.llm.chat_json(
                    [{"role": "system", "content": SUGGEST_SYSTEM},
                     {"role": "user", "content": f"PASSAGE ({c.title}):\n{c.text[:2500]}"}],
                    temperature=0.0, max_tokens=60, meta={"task": "suggest_question", "chunk_text": c.text})
                q = str((res or {}).get("question", "")).strip() if isinstance(res, dict) else ""
            except Exception:  # noqa: BLE001
                continue
            if 8 <= len(q) <= 140 and q.endswith("?") and q.lower() not in {x.lower() for x in out}:
                out.append(q)
            if len(out) >= n:
                break
        return out

    def _drop_index(self, index: str) -> None:
        coll = collection_name(index, self.llm.embedding_model)
        if self.store.exists(coll):
            self.store.client.delete_collection(coll)
        shutil.rmtree(index_dir(self.settings, index), ignore_errors=True)
        self.on_change(index)

    def delete(self, index: str) -> None:
        entry = load_registry(self.settings).get(index) or {}
        if not entry.get("uploaded"):
            raise UploadError("Only collections created here can be deleted.")
        self._drop_index(index)
        folder = Path(entry.get("folder", ""))
        if folder.is_dir() and self.uploads.resolve() in folder.resolve().parents:
            shutil.rmtree(folder, ignore_errors=True)
        _forget(self.settings, index)
