"""Convert data/k8s_followups_source.json (hand-written two-turn conversations with verbatim
evidence quotes) into data/k8s_followups.jsonl (follow-up questions with gold character spans).

    python scripts/build_followup_eval.py          # test set; needs data/k8s (scripts/prepare_k8s.py)
    python scripts/build_followup_eval.py --source data/k8s_followups_dev_source.json \
        --out data/k8s_followups_dev.jsonl --prefix d     # dev set, for prompt tuning

Each item: the earlier turn (question + short answer), the follow-up as a user would type
it, a hand-written stand-alone version of it (the ceiling for any rewriter), and one or more
verbatim evidence quotes. Fails loudly if a quote is not found in its document.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hybridrag.eval.synth import locate  # noqa: E402

SOURCE = ROOT / "data" / "k8s_followups_source.json"
CORPUS = ROOT / "data" / "k8s"
OUT = ROOT / "data" / "k8s_followups.jsonl"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=SOURCE)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--prefix", default="f")
    a = ap.parse_args()
    rows = []
    for i, item in enumerate(json.loads(a.source.read_text(encoding="utf-8"))):
        spans = []
        for doc, quote in item["evidence"]:
            path = CORPUS / f"{doc}.md"
            if not path.exists():
                sys.exit(f"missing document {path} (run scripts/prepare_k8s.py)")
            text = path.read_text(encoding="utf-8")
            span = locate(quote, text)
            if span is None:
                sys.exit(f"item {i}: evidence not found verbatim in {doc}.md: {quote!r}")
            spans.append({"doc_id": doc, "start": span[0], "end": span[1]})
        rows.append({
            "id": f"{a.prefix}{i:02d}",
            "question": item["followup"],
            "history": [{"question": hq, "answer": ha} for hq, ha in item["history"]],
            "standalone": item["standalone"],
            "gold_spans": spans,
            "gold_answer": item["answer"],
            "meta": {"status": "accepted", "source": "hand-written (Claude Opus 5.5; evidence verified verbatim)",
                     "type": item["type"]},
        })
    with a.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} conversations, {sum(len(r['gold_spans']) for r in rows)} gold spans -> {a.out}")


if __name__ == "__main__":
    main()
