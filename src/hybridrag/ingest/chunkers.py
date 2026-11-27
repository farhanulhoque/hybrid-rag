"""Chunking strategies.

Every chunker returns chunks whose text is an exact slice `doc.text[start:end]`.
Sizes are measured in whitespace-delimited words: model-agnostic, fast, and stable
across embedding models (token counts are roughly 1.3x words for English prose).

A chunker is selected by a spec string so that it can be named in experiment configs
and results tables:

    fixed:200:0        fixed window of 200 words, no overlap          (naive baseline)
    fixed:200:50       fixed window of 200 words, 50-word overlap
    sentence:200:1     whole sentences packed up to 200 words, 1 sentence of overlap
    structural:300     markdown sections / paragraphs packed up to 300 words
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from hybridrag.core import Chunk, Document
from hybridrag.text import count_words, sentence_spans, word_spans


class Chunker(Protocol):
    # Implementations may define `version` (int, default 1): bump it when the same spec
    # would now produce different chunks. ingest() rebuilds indexes built by an older version.
    spec: str

    def split(self, doc: Document) -> list[Chunk]: ...


def _make(doc: Document, spans: list[tuple[int, int]], meta_per_chunk: list[dict] | None = None) -> list[Chunk]:
    chunks: list[Chunk] = []
    for i, (s, e) in enumerate(spans):
        text = doc.text[s:e]
        if not text.strip():
            continue
        meta = dict(doc.meta)
        if meta_per_chunk:
            meta.update(meta_per_chunk[i])
        chunks.append(
            Chunk(id=f"{doc.id}::{len(chunks)}", doc_id=doc.id, text=text, start=s, end=e, title=doc.title, meta=meta)
        )
    return chunks


@dataclass
class FixedChunker:
    """Fixed-size word windows. Ignores sentence and section boundaries on purpose:
    this is the 'naive tutorial' strategy every other chunker has to beat."""

    size: int = 200
    overlap: int = 0

    def __post_init__(self) -> None:
        if self.size <= 0 or not 0 <= self.overlap < self.size:
            raise ValueError("need size > 0 and 0 <= overlap < size")
        self.spec = f"fixed:{self.size}:{self.overlap}"

    def split(self, doc: Document) -> list[Chunk]:
        words = word_spans(doc.text)
        step = self.size - self.overlap
        spans = []
        for i in range(0, len(words), step):
            window = words[i : i + self.size]
            spans.append((window[0][0], window[-1][1]))
            if i + self.size >= len(words):
                break
        return _make(doc, spans)


def _pack(units: list[tuple[int, int]], text: str, max_words: int, overlap_units: int) -> list[tuple[int, int]]:
    """Greedily pack consecutive (start, end) units into spans of at most max_words words.
    A single unit larger than max_words becomes its own span (never dropped, never cut)."""
    spans: list[tuple[int, int]] = []
    cur: list[tuple[int, int]] = []
    cur_words = 0
    for u in units:
        w = count_words(text[u[0] : u[1]])
        if cur and cur_words + w > max_words:
            spans.append((cur[0][0], cur[-1][1]))
            keep = cur[-overlap_units:] if overlap_units else []
            # Drop the overlap if carrying it would leave no room for the new unit.
            if keep and sum(count_words(text[a:b]) for a, b in keep) + w > max_words:
                keep = []
            cur = list(keep)
            cur_words = sum(count_words(text[a:b]) for a, b in cur)
        cur.append(u)
        cur_words += w
    if cur:
        spans.append((cur[0][0], cur[-1][1]))
    return spans


@dataclass
class SentenceChunker:
    """Packs whole sentences, so no chunk starts or ends mid-sentence."""

    max_words: int = 200
    overlap_sentences: int = 1

    def __post_init__(self) -> None:
        self.spec = f"sentence:{self.max_words}:{self.overlap_sentences}"

    def split(self, doc: Document) -> list[Chunk]:
        return _make(doc, _pack(sentence_spans(doc.text), doc.text, self.max_words, self.overlap_sentences))


_HEADING_RE = re.compile(r"^ {0,3}#{1,6}\s+(.*)$")  # CommonMark: at most 3 spaces of indent
_BLOCK_RE = re.compile(r"\S(?:.*\S)?(?:\n(?!\s*\n).*\S.*)*")  # runs of non-blank lines
_FENCE_RE = re.compile(r"^ {0,3}(```|~~~)")


def _fenced_ranges(text: str) -> list[tuple[int, int]]:
    """Character ranges of fenced code blocks (``` or ~~~), fence lines included. A `# comment`
    inside one is code, not a heading. An unclosed fence runs to the end of the text."""
    ranges: list[tuple[int, int]] = []
    pos, open_at, marker = 0, None, ""
    for line in text.split("\n"):
        m = _FENCE_RE.match(line)
        if m and open_at is None:
            open_at, marker = pos, m.group(1)
        elif m and m.group(1) == marker:
            ranges.append((open_at, pos + len(line)))
            open_at = None
        pos += len(line) + 1
    if open_at is not None:
        ranges.append((open_at, len(text)))
    return ranges


@dataclass
class StructuralChunker:
    # Bump when the chunking behaviour changes, so existing indexes are rebuilt.
    # 2: lines inside fenced code blocks are no longer treated as headings.
    version = 2

    """Respects document structure: never crosses a markdown heading, keeps paragraphs
    whole, and records the section title in chunk metadata. Paragraphs longer than
    max_words are split on sentence boundaries. On text without headings this
    degrades to paragraph packing."""

    max_words: int = 300

    def __post_init__(self) -> None:
        self.spec = f"structural:{self.max_words}"

    def split(self, doc: Document) -> list[Chunk]:
        text = doc.text
        fences = _fenced_ranges(text)

        def fence_id(pos: int) -> int | None:
            return next((i for i, (a, b) in enumerate(fences) if a <= pos < b), None)

        # 1) paragraphs = blocks of consecutive non-blank lines; a heading line is its own block.
        #    Lines inside fenced code are never headings.
        blocks: list[tuple[int, int, bool]] = []
        for m in _BLOCK_RE.finditer(text):
            pos = m.start()
            run_start = None
            for line in m.group(0).split("\n"):
                line_start, line_end = pos, pos + len(line)
                pos = line_end + 1
                if _HEADING_RE.match(line) and fence_id(line_start) is None:
                    if run_start is not None:
                        blocks.append((run_start, prev_end, False))
                        run_start = None
                    blocks.append((line_start, line_end, True))
                else:
                    if run_start is None:
                        run_start = line_start
                    prev_end = line_end
            if run_start is not None:
                blocks.append((run_start, prev_end, False))

        # A fenced code block with blank lines inside is still one unit: merge its pieces.
        merged: list[tuple[int, int, bool]] = []
        for b in blocks:
            fid = fence_id(b[0])
            if merged and not b[2] and not merged[-1][2] and fid is not None and fid == fence_id(merged[-1][1] - 1):
                merged[-1] = (merged[-1][0], b[1], False)
            else:
                merged.append(b)
        blocks = merged

        # 2) group into sections at headings; pack paragraphs inside each section.
        spans: list[tuple[int, int]] = []
        metas: list[dict] = []
        section_title = ""
        section_units: list[tuple[int, int]] = []

        def flush() -> None:
            if not section_units:
                return
            for sp in _pack(section_units, text, self.max_words, 0):
                spans.append(sp)
                metas.append({"section": section_title} if section_title else {})
            section_units.clear()

        for s, e, is_heading in blocks:
            if is_heading:
                flush()
                section_title = _HEADING_RE.match(text[s:e]).group(1).strip()  # type: ignore[union-attr]
                section_units.append((s, e))  # heading travels with the first chunk of its section
            elif count_words(text[s:e]) > self.max_words:
                section_units.extend(sentence_spans(text[s:e], base=s))
            else:
                section_units.append((s, e))
        flush()
        return _make(doc, spans, metas)


def parse_chunker(spec: str) -> Chunker:
    parts = spec.strip().split(":")
    kind, args = parts[0], [int(p) for p in parts[1:]]
    try:
        if kind == "fixed":
            return FixedChunker(*args)
        if kind == "sentence":
            return SentenceChunker(*args)
        if kind == "structural":
            return StructuralChunker(*args)
    except TypeError as e:
        raise ValueError(f"Bad chunker spec {spec!r}: {e}") from e
    raise ValueError(f"Unknown chunker {kind!r} in spec {spec!r} (expected fixed | sentence | structural)")
