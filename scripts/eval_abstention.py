"""Measure abstention, and choose the relevance-gate threshold (ABSTAIN_BELOW) honestly.

Questions: answerable = the Kubernetes eval set (every item has a gold span in the corpus);
unanswerable = data/k8s_unanswerable.jsonl (off-topic, and near-miss topics that no page of
the corpus mentions). Each class is split 50/50 into dev and test (seed 0).

1. Retrieve every question with hybrid+rerank and record the best cross-encoder score.
2. On DEV only, pick the threshold: the highest one that skips at most 1% of answerable
   questions (rule fixed before running).
3. On TEST, report: answerable questions wrongly skipped, unanswerable questions caught,
   per category, with Wilson 95% intervals.
4. Without the gate, how often does the model itself decline the unanswerable test questions?
   (One generation per question, citation verification off.)

    QDRANT_URL=http://127.0.0.1:6333 python scripts/eval_abstention.py
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from hybridrag.config import get_settings
from hybridrag.eval.review import wilson_interval
from hybridrag.generate.generator import Generator
from hybridrag.ingest.index import load_index
from hybridrag.llm.factory import build_llm
from hybridrag.pipeline import RAGPipeline
from hybridrag.retrieval.factory import RetrievalStack
from hybridrag.vectorstore import get_vectorstore

MAX_FALSE_SKIP = 0.01


def split(items: list, seed: int = 0) -> tuple[list, list]:
    items = sorted(items, key=lambda r: r["id"])
    random.Random(seed).shuffle(items)
    h = len(items) // 2
    return items[:h], items[h:]


def rate(k: int, n: int) -> str:
    lo, hi = wilson_interval(k, n)
    return f"{k}/{n} = {k / n:.0%} [{lo:.0%}, {hi:.0%}]" if n else "n/a"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--answerable", default="data/k8s_eval.jsonl")
    ap.add_argument("--unanswerable", default="data/k8s_unanswerable.jsonl")
    ap.add_argument("--index", default="k8s__structural-300")
    ap.add_argument("--out", default="results/k8s-abstention")
    a = ap.parse_args()

    settings = get_settings()
    llm = build_llm(settings)
    retriever = RetrievalStack(load_index(settings, a.index), settings, llm, get_vectorstore()).get("hybrid+rerank")
    ans = [{**json.loads(l), "category": "answerable"} for l in open(a.answerable, encoding="utf-8")]
    una = [json.loads(l) for l in open(a.unanswerable, encoding="utf-8")]
    for r in ans + una:
        r["top"] = max(x.trace["rerank"] for x in retriever.retrieve(r["question"], 5))

    ans_dev, ans_test = split(ans)
    una_dev, una_test = split(una)

    # 2) threshold on dev: highest t with false-skip rate <= MAX_FALSE_SKIP on answerable dev
    allowed = int(MAX_FALSE_SKIP * len(ans_dev))
    dev_scores = sorted(r["top"] for r in ans_dev)
    threshold = dev_scores[allowed]  # skipping strictly below this skips at most `allowed` answerable questions
    caught_dev = sum(r["top"] < threshold for r in una_dev)

    # 3) test
    false_skip = sum(r["top"] < threshold for r in ans_test)
    cats = {c: [r for r in una_test if r["category"] == c] for c in ("off-topic", "near-miss")}
    caught = {c: sum(r["top"] < threshold for r in rs) for c, rs in cats.items()}

    # 4) the model alone, no gate, on the unanswerable test questions
    pipe = RAGPipeline(retriever, Generator(llm))
    model_declined = {c: 0 for c in cats}
    answered = []
    for c, rs in cats.items():
        for r in rs:
            res = pipe.run(r["question"], k=5)
            if res.answer.abstained:
                model_declined[c] += 1
            else:
                answered.append((c, r["question"], res.answer.text[:200].replace("\n", " "), r["top"]))
    gate_or_model = {c: sum((r["top"] < threshold) or (r["question"] not in {q for _, q, _, _ in answered})
                            for r in rs) for c, rs in cats.items()}

    out = Path(a.out) / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    with (out / "per_query.jsonl").open("w", encoding="utf-8") as f:
        for r in ans + una:
            split_name = "dev" if r in ans_dev or r in una_dev else "test"
            f.write(json.dumps({"id": r["id"], "category": r["category"], "split": split_name,
                                "question": r["question"], "top_rerank": r["top"]}, ensure_ascii=False) + "\n")
    q = lambda xs, p: sorted(xs)[int(p * (len(xs) - 1))]  # noqa: E731
    md = [f"# Abstention: {len(ans)} answerable + {len(una)} unanswerable questions",
          "",
          f"- Retriever `hybrid+rerank` on `{a.index}`; score = best cross-encoder score of the top 5",
          f"- Split 50/50 per class (seed 0). Threshold chosen on dev: highest that skips at most "
          f"{MAX_FALSE_SKIP:.0%} of answerable dev questions -> **ABSTAIN_BELOW = {threshold:.4f}** "
          f"(caught {caught_dev}/{len(una_dev)} unanswerable dev questions)",
          f"- Top-score quartiles: answerable {q([r['top'] for r in ans], .25):.3f} / {q([r['top'] for r in ans], .5):.3f} / "
          f"{q([r['top'] for r in ans], .75):.3f}; near-miss {q([r['top'] for r in una if r['category'] == 'near-miss'], .5):.3f} median; "
          f"off-topic {q([r['top'] for r in una if r['category'] == 'off-topic'], .5):.4f} median",
          "",
          "## Test half (Wilson 95% intervals)",
          "",
          "| | rate |",
          "|---|---|",
          f"| answerable questions wrongly skipped by the gate | {rate(false_skip, len(ans_test))} |",
          f"| off-topic caught by the gate | {rate(caught['off-topic'], len(cats['off-topic']))} |",
          f"| near-miss caught by the gate | {rate(caught['near-miss'], len(cats['near-miss']))} |",
          f"| off-topic declined by the model alone (no gate) | {rate(model_declined['off-topic'], len(cats['off-topic']))} |",
          f"| near-miss declined by the model alone (no gate) | {rate(model_declined['near-miss'], len(cats['near-miss']))} |",
          f"| off-topic declined by gate or model | {rate(gate_or_model['off-topic'], len(cats['off-topic']))} |",
          f"| near-miss declined by gate or model | {rate(gate_or_model['near-miss'], len(cats['near-miss']))} |",
          "",
          "## Unanswerable test questions the model answered anyway (no gate)",
          "",
          "| category | top score | question | answer (first 200 chars) |",
          "|---|---|---|---|"]
    md += [f"| {c} | {s:.4f} | {qq} | {t} |" for c, qq, t, s in answered] or ["| | | none | |"]
    (out / "results.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (Path(a.out) / "latest.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md)); print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
