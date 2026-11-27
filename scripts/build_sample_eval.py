"""Convert data/sample/eval_source.json (questions + verbatim evidence quotes) into
data/sample/eval.jsonl (questions + gold character spans).

    python scripts/build_sample_eval.py

Fails loudly if a quote is not found verbatim in its document, so the labels cannot
silently drift when the corpus is edited.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hybridrag.eval.synth import locate  # noqa: E402

SAMPLE = ROOT / "data" / "sample"


def main() -> None:
    source = json.loads((SAMPLE / "eval_source.json").read_text(encoding="utf-8"))
    rows = []
    for i, item in enumerate(source):
        text = (SAMPLE / "corpus" / f"{item['doc']}.md").read_text(encoding="utf-8")
        span = locate(item["evidence"], text)
        if span is None:
            sys.exit(f"evidence not found verbatim in {item['doc']}.md: {item['evidence']!r}")
        rows.append({
            "id": f"s{i:02d}",
            "question": item["question"],
            "gold_spans": [{"doc_id": item["doc"], "start": span[0], "end": span[1]}],
            "gold_answer": item["answer"],
            "meta": {"status": "accepted", "source": "hand-written", "type": item["type"],
                     "evidence": text[span[0]:span[1]]},
        })
    out = SAMPLE / "eval.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} examples to {out}")


if __name__ == "__main__":
    main()
