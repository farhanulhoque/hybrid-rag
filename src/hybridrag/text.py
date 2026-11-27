"""Small text utilities shared by chunkers, the offline backend, and eval-set filters."""

from __future__ import annotations

import re

_WORD_RE = re.compile(r"\S+")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
# Sentence boundary: ., !, ? followed by whitespace and an upper-case letter / digit / quote / bracket.
# A blank line always ends a sentence. Deliberately simple and dependency-free; good enough for
# prose and documented as a limitation (abbreviations like "e.g. Foo" produce a false split).
_SENT_END_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])|\n\s*\n")

STOPWORDS = frozenset(
    """a an and are as at be but by can do does for from has have how i if in into is it its
    not of on or so such than that the their then there these they this to was were what when
    where which who why will with would you your about after all also any been before between
    both did each had her him his may more most no nor one only other our out over same she
    should some them those through under until up very we while""".split()
)


def word_spans(text: str) -> list[tuple[int, int]]:
    """Character spans of whitespace-delimited words."""
    return [m.span() for m in _WORD_RE.finditer(text)]


def count_words(text: str) -> int:
    return len(_WORD_RE.findall(text))


def sentence_spans(text: str, base: int = 0) -> list[tuple[int, int]]:
    """Character spans of sentences in `text` (offsets shifted by `base`), whitespace-trimmed."""
    spans: list[tuple[int, int]] = []
    pos = 0
    bounds = [m.start() for m in _SENT_END_RE.finditer(text)] + [len(text)]
    ends = [m.end() for m in _SENT_END_RE.finditer(text)] + [len(text)]
    for b, nxt in zip(bounds, ends):
        seg = text[pos:b]
        stripped = seg.strip()
        if stripped:
            lead = len(seg) - len(seg.lstrip())
            spans.append((base + pos + lead, base + pos + lead + len(stripped)))
        pos = nxt
    return spans


def sentences(text: str) -> list[str]:
    return [text[s:e] for s, e in sentence_spans(text)]


def tokens(text: str) -> list[str]:
    """Lower-cased alphanumeric tokens."""
    return _TOKEN_RE.findall(text.lower())


def content_tokens(text: str) -> list[str]:
    return [t for t in tokens(text) if t not in STOPWORDS and len(t) > 1]


def containment(a: str, b: str) -> float:
    """Fraction of a's content tokens that also occur in b. Asymmetric lexical overlap."""
    ta = set(content_tokens(a))
    if not ta:
        return 0.0
    return len(ta & set(content_tokens(b))) / len(ta)


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
