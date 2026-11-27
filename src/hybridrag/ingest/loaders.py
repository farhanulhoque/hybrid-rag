"""Corpus loaders. A corpus is either

  * a directory of .md / .txt / .pdf files (one document per file), or
  * a .jsonl file with one document per line: {"id" | "_id", "title", "text"}
    (this is the BEIR corpus format, so benchmark corpora load unchanged).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterator

from hybridrag.core import Document

_H1_RE = re.compile(r"^\s*#\s+(.+?)\s*$", re.MULTILINE)


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:  # pragma: no cover
        raise RuntimeError('PDF support needs: pip install -e ".[pdf]"') from e
    return "\n\n".join((page.extract_text() or "") for page in PdfReader(str(path)).pages)


def load_corpus(path: str | Path) -> Iterator[Document]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Corpus not found: {path}")
    if path.is_file() and path.suffix == ".jsonl":
        with path.open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                row = json.loads(line)
                doc_id = str(row.get("id", row.get("_id")))
                yield Document(
                    id=doc_id,
                    text=row.get("text", ""),
                    title=row.get("title", "") or "",
                    meta={k: v for k, v in (row.get("metadata") or {}).items()},
                )
        return
    if path.is_dir():
        for fp in sorted(path.rglob("*")):
            if fp.suffix.lower() not in {".md", ".txt", ".pdf"}:
                continue
            text = _read_pdf(fp) if fp.suffix.lower() == ".pdf" else fp.read_text(encoding="utf-8")
            m = _H1_RE.search(text) if fp.suffix.lower() == ".md" else None
            title = m.group(1) if m else fp.stem.replace("_", " ").replace("-", " ").title()
            yield Document(
                id=fp.relative_to(path).with_suffix("").as_posix(),
                text=text,
                title=title,
                meta={"source": fp.relative_to(path).as_posix()},
            )
        return
    raise ValueError(f"Unsupported corpus path: {path} (expected a directory or a .jsonl file)")
