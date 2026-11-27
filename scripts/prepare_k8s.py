"""Turn a checkout of kubernetes/website (Hugo markdown) into a plain-markdown corpus.

    git clone --depth 1 --filter=blob:none --sparse https://github.com/kubernetes/website data/raw/k8s-website
    git -C data/raw/k8s-website checkout 61712ddb619690242534e6e86bb5646c88f16c2e   # the commit used here
    git -C data/raw/k8s-website sparse-checkout set content/en/docs/concepts content/en/docs/tasks content/en/docs/tutorials
    python -I scripts/prepare_k8s.py data/raw/k8s-website data/k8s

Kubernetes documentation is licensed CC BY 4.0 (The Kubernetes Authors). Per page:
  * front matter -> "# <title>" first line (the loader takes the title from the H1)
  * Hugo shortcodes removed; {{< glossary_tooltip text="X" term_id="y" >}} -> X (or y)
  * HTML comments removed; [text](url) -> text, so URL paths do not leak into BM25
  * headings, prose, lists and code blocks kept as they are (structure matters for chunking)
  * pages under MIN_WORDS after cleaning (section index stubs) are skipped
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SECTIONS = ("concepts", "tasks", "tutorials")
MIN_WORDS = 150

FRONT_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)
TITLE_RE = re.compile(r"^title:\s*(.+?)\s*$", re.M)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
TOOLTIP_RE = re.compile(r"\{\{[<%]\s*glossary_tooltip\b(.*?)[>%]\}\}", re.S)
SHORTCODE_RE = re.compile(r"\{\{[<%].*?[>%]\}\}", re.S)
LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
ATTR_RE = re.compile(r'(\w+)="([^"]*)"')


def _tooltip(m: re.Match) -> str:
    attrs = dict(ATTR_RE.findall(m.group(1)))
    return attrs.get("text") or attrs.get("term_id", "")


def clean(raw: str) -> tuple[str, str]:
    title = ""
    if fm := FRONT_RE.match(raw):
        if t := TITLE_RE.search(fm.group(1)):
            title = t.group(1).strip().strip("\"'")
        raw = raw[fm.end():]
    body = COMMENT_RE.sub("", raw)
    body = TOOLTIP_RE.sub(_tooltip, body)
    body = SHORTCODE_RE.sub("", body)
    body = LINK_RE.sub(r"\1", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return title, body


def main(src: str, dst: str) -> None:
    root = Path(src) / "content" / "en" / "docs"
    out = Path(dst)
    out.mkdir(parents=True, exist_ok=True)
    kept = skipped = words = 0
    for section in SECTIONS:
        for fp in sorted((root / section).rglob("*.md")):
            title, body = clean(fp.read_text(encoding="utf-8"))
            n = len(body.split())
            if n < MIN_WORDS:
                skipped += 1
                continue
            rel = fp.relative_to(root).with_suffix("")
            parts = rel.parts[:-1] if rel.name == "_index" else rel.parts
            doc_id = "__".join(parts)
            title = title or parts[-1].replace("-", " ").title()
            (out / f"{doc_id}.md").write_text(f"# {title}\n\n{body}\n", encoding="utf-8")
            kept += 1
            words += n
    print(f"kept {kept} pages ({words:,} words, avg {words // max(kept, 1):,}), skipped {skipped} under {MIN_WORDS} words -> {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
