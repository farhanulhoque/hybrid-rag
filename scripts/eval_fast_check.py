"""Can the generator model check citations instead of the judge model? ("Fast" vs "Thorough")

Re-runs citation verification on the answers behind the 30 hand-audited verdicts
(results/scifact-ladder/<run>/judge_audit.md) with both models, and compares each with the
auditor's labels. Same answers, same cited passages, temperature 0.

    python scripts/eval_fast_check.py
"""

from __future__ import annotations

import argparse
import json
import random
import re
import time
from collections import defaultdict
from pathlib import Path

from hybridrag.config import get_settings
from hybridrag.core import Chunk
from hybridrag.eval.review import wilson_interval
from hybridrag.generate.generator import build_cited_answer
from hybridrag.generate.verify import CitationVerifier
from hybridrag.llm.factory import build_llm

RUN = "results/scifact-ladder/20261127-102839"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default=RUN)
    ap.add_argument("--chunks", default="data/indexes/scifact__fixed-400-0/chunks.jsonl")
    ap.add_argument("--out", default="results/fast-check")
    a = ap.parse_args()
    s = get_settings()
    llm = build_llm(s)

    # the same 30 verdicts as the audit sheet (scripts/audit_sample.py, seed 0)
    rows = [json.loads(l) for l in open(f"{a.run}/answers.jsonl", encoding="utf-8")]
    pool = [(r, v) for r in rows for v in (r["answer"].get("verification") or []) if v["verdict"] != "uncited" and v["markers"]]
    sample = random.Random(0).sample(pool, 30)
    sheet = Path(f"{a.run}/judge_audit.md").read_text(encoding="utf-8")
    labels = {int(i): (judge, auditor) for i, judge, auditor in re.findall(r"^\| (\d+) \| (\w+) \| (\w+) \|", sheet, re.M)}
    assert len(labels) == 30 and all(labels[i + 1][0] == sample[i][1]["verdict"] for i in range(30)), "sample does not match the audit sheet"

    chunks = {c["id"]: Chunk.from_dict(c) for c in map(json.loads, open(a.chunks, encoding="utf-8"))}
    answers = {}  # (row, query_id) -> CitedAnswer, rebuilt from the stored text and contexts
    for r, _ in sample:
        key = (r["row"], r["query_id"])
        if key not in answers:
            answers[key] = build_cited_answer(r["question"], r["answer"]["text"], [chunks[c] for c in r["contexts"]])

    verdicts, seconds = defaultdict(dict), defaultdict(list)
    for name, model in (("fast", s.chat_model), ("thorough", s.effective_judge_model)):
        verifier = CitationVerifier(llm, model)
        verifier.verify(next(iter(answers.values())))  # load the model before timing
        for key, ans in answers.items():
            t0 = time.perf_counter()
            res = verifier.verify(ans)
            seconds[name].append(time.perf_counter() - t0)
            for c in res.claims:
                verdicts[name][(key, c.sentence.strip())] = c.verdict

    out = Path(a.out) / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    per, agree = [], defaultdict(int)
    for i, (r, v) in enumerate(sample, 1):
        key, sent = (r["row"], r["query_id"]), v["sentence"].strip()
        rec = {"n": i, "sentence": sent, "auditor": labels[i][1], "original_judge": labels[i][0],
               "fast": verdicts["fast"].get((key, sent)), "thorough_rerun": verdicts["thorough"].get((key, sent))}
        for m in ("original_judge", "fast", "thorough_rerun"):
            agree[m] += rec[m] == rec["auditor"]
        agree["fast_vs_thorough"] += rec["fast"] == rec["thorough_rerun"]
        per.append(rec)
    (out / "per_claim.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in per) + "\n", encoding="utf-8")

    def line(name: str, k: int) -> str:
        lo, hi = wilson_interval(k, 30)
        return f"| {name} | {k}/30 = {k / 30:.0%} [{lo:.0%}, {hi:.0%}] |"
    med = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
    md = [f"# Fast vs thorough citation check: 30 audited verdicts ({len(answers)} answers)", "",
          f"- Fast = `{s.chat_model}` (the generator, already loaded); thorough = `{s.effective_judge_model}`",
          f"- Verification time per answer, model already loaded: fast median {med(seconds['fast']):.1f} s, "
          f"thorough median {med(seconds['thorough']):.1f} s", "",
          "| agreement with the auditor | rate [Wilson 95% CI] |", "|---|---|",
          line("thorough (original run)", agree["original_judge"]), line("thorough (re-run now)", agree["thorough_rerun"]),
          line("fast", agree["fast"]), "", f"Fast and thorough (re-run) agree with each other on {agree['fast_vs_thorough']}/30.", "",
          "| # | auditor | thorough | fast | sentence |", "|---|---|---|---|---|"]
    md += [f"| {x['n']} | {x['auditor']} | {x['thorough_rerun']} | {x['fast']} | {x['sentence'][:90]} |" for x in per]
    (out / "results.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:11])); print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
