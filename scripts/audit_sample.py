"""Draw a random sample of citation-verifier verdicts from an answers.jsonl and write an
audit sheet: each claim, the judge's verdict and reason, and the full text of the cited
source(s), with a blank column for the auditor's own verdict.

    python scripts/audit_sample.py results/scifact-ladder/<run>/answers.jsonl \
        data/indexes/scifact__fixed-400-0/chunks.jsonl --n 30 --seed 0 > audit.md

Only verdicts on cited sentences are sampled ("uncited" is mechanical: no [n] marker).
Fill in the auditor column, then score it with --score audit.md.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter


def candidates(answers_path: str) -> list[dict]:
    out = []
    with open(answers_path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            for v in r["answer"].get("verification") or []:
                if v["verdict"] != "uncited" and v["markers"]:
                    out.append({"row": r["row"], "query_id": r["query_id"], "question": r["question"],
                                "contexts": r["contexts"], **v})
    return out


def score(sheet: str) -> None:
    rows = re.findall(r"^\| (\d+) \| (\w+) \| (\w+) \|", open(sheet, encoding="utf-8").read(), re.M)
    by_class: Counter = Counter()
    agree: Counter = Counter()
    for _, judge, auditor in rows:
        by_class[judge] += 1
        agree[judge] += judge == auditor
    n, a = sum(by_class.values()), sum(agree.values())
    print(f"agreement {a}/{n} = {a / n:.0%}")
    for k in sorted(by_class):
        print(f"  judge said {k:<12} auditor agreed {agree[k]}/{by_class[k]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("answers", nargs="?")
    ap.add_argument("chunks", nargs="?")
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--score", help="score a filled-in audit sheet instead")
    a = ap.parse_args()
    if a.score:
        return score(a.score)
    chunks = {}
    with open(a.chunks, encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            chunks[c["id"]] = c["text"]
    pool = candidates(a.answers)
    sample = random.Random(a.seed).sample(pool, min(a.n, len(pool)))
    print(f"# Judge audit: {a.n} of {len(pool)} cited-sentence verdicts (seed {a.seed})\n")
    print(f"Source: `{a.answers}`. Verdict distribution in the pool: "
          f"{dict(Counter(v['verdict'] for v in pool))}\n")
    for i, v in enumerate(sample, 1):
        print(f"## {i}. row `{v['row']}`, query {v['query_id']}\n")
        print(f"**Claim:** {v['claim']}\n")
        print(f"**Judge:** {v['verdict']}: {v['reason']}\n")
        for m in v["markers"]:
            cid = v["contexts"][m - 1] if 1 <= m <= len(v["contexts"]) else None
            print(f"**Source [{m}] `{cid}`:** {chunks.get(cid, '(invalid marker)')}\n")
    print("## Verdicts\n\n| # | judge | auditor | note |\n|---|---|---|---|")
    for i, v in enumerate(sample, 1):
        print(f"| {i} | {v['verdict']} | ? | |")


if __name__ == "__main__":
    main()
