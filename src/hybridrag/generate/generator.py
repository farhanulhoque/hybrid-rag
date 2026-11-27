"""Grounded answer generation with inline citations tied to source chunks."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from hybridrag.core import Chunk
from hybridrag.generate.prompts import ABSTAIN, GENERATE_SYSTEM, GENERATE_USER
from hybridrag.llm.base import LLM

CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def extract_markers(text: str) -> list[int]:
    """All citation numbers in text, in order of appearance. Handles [1], [1][2] and [1, 2]."""
    out: list[int] = []
    for m in CITATION_RE.finditer(text):
        out.extend(int(x) for x in m.group(1).split(","))
    return out


def strip_markers(text: str) -> str:
    return re.sub(r"\s+([.,;:!?])", r"\1", CITATION_RE.sub("", text)).strip()


_TRAILING_RE = re.compile(r"([.!?])\s*((?:\[\d+(?:\s*,\s*\d+)*\])+)")


def normalize_citation_placement(text: str) -> str:
    """Models often write "Fact. [1] Next fact. [2]". Move each marker inside the sentence
    it belongs to ("Fact [1]. Next fact [2].") so sentence-level verification attributes
    it to the right claim."""
    return _TRAILING_RE.sub(r" \2\1", text)


def is_abstention(text: str) -> bool:
    return text.strip().lower().startswith("i don't know")


@dataclass
class Citation:
    marker: int  # the [n] used in the answer text
    chunk_id: str
    doc_id: str
    title: str
    start: int  # character offsets of the cited chunk in the source document
    end: int
    text: str


@dataclass
class CitedAnswer:
    question: str
    text: str
    citations: list[Citation]  # only sources actually cited, in marker order
    contexts: list[Chunk]  # everything the model was shown; contexts[n-1] is source [n]
    abstained: bool = False
    invalid_markers: list[int] = field(default_factory=list)  # e.g. [7] when only 5 sources were given


def format_sources(chunks: list[Chunk]) -> str:
    blocks = []
    for n, c in enumerate(chunks, start=1):
        header = f"[{n}] {c.title}".rstrip()
        if c.meta.get("section") and c.meta["section"] != c.title:
            header += f" - {c.meta['section']}"
        blocks.append(f"{header}\n{c.text.strip()}")
    return "\n\n".join(blocks)


class Generator:
    def __init__(self, llm: LLM, model: str | None = None, max_tokens: int = 400):
        self.llm = llm
        self.model = model
        self.max_tokens = max_tokens

    def _request(self, question: str, contexts: list[Chunk]) -> tuple[list, dict]:
        messages = [
            {"role": "system", "content": GENERATE_SYSTEM},
            {"role": "user", "content": GENERATE_USER.format(sources=format_sources(contexts), question=question)},
        ]
        kwargs = {"model": self.model, "temperature": 0.0, "max_tokens": self.max_tokens,
                  "meta": {"task": "generate", "question": question, "contexts": [c.text for c in contexts]}}
        return messages, kwargs

    def answer(self, question: str, contexts: list[Chunk]) -> CitedAnswer:
        if not contexts:
            return CitedAnswer(question, ABSTAIN, [], [], abstained=True)
        messages, kwargs = self._request(question, contexts)
        return build_cited_answer(question, self.llm.chat(messages, **kwargs).strip(), contexts)

    def stream(self, question: str, contexts: list[Chunk]) -> Iterator[str]:
        """Yield the answer text as it is generated (same prompt as answer()). Falls back to
        one chunk when the LLM cannot stream. Build the CitedAnswer from the joined text."""
        if not contexts:
            yield ABSTAIN
            return
        messages, kwargs = self._request(question, contexts)
        if hasattr(self.llm, "chat_stream"):
            yield from self.llm.chat_stream(messages, **kwargs)
        else:
            yield self.llm.chat(messages, **kwargs)


def build_cited_answer(question: str, text: str, contexts: list[Chunk]) -> CitedAnswer:
    """Resolve [n] markers against the context list. Markers that point at a source that
    was never provided are a (cheap to detect) form of hallucinated citation."""
    text = normalize_citation_placement(text)
    markers = extract_markers(text)
    valid = sorted({m for m in markers if 1 <= m <= len(contexts)})
    invalid = sorted({m for m in markers if not 1 <= m <= len(contexts)})
    citations = [
        Citation(m, contexts[m - 1].id, contexts[m - 1].doc_id, contexts[m - 1].title,
                 contexts[m - 1].start, contexts[m - 1].end, contexts[m - 1].text)
        for m in valid
    ]
    return CitedAnswer(question, text, citations, contexts, abstained=is_abstention(text), invalid_markers=invalid)
