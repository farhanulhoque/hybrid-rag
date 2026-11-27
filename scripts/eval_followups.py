"""Does rewriting follow-up questions help retrieval? Three versions of every follow-up are
retrieved with the same retriever and scored against the same span labels:

    raw        the follow-up exactly as typed ("Are they encrypted by default?")
    rewritten  the stand-alone question produced by generate/rewrite.py from the history
    ideal      a hand-written stand-alone question: the ceiling for any rewriter

    QDRANT_URL=http://127.0.0.1:6333 python scripts/eval_followups.py \
        --eval data/k8s_followups.jsonl --index k8s__structural-300 --variants dense hybrid+rerank

Writes results/k8s-followups/<timestamp>/ (results.md, per_query.jsonl with every rewrite).
Metrics and intervals use the harness's own code (span-level relevance, paired bootstrap).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from hybridrag.config import get_settings
from hybridrag.eval.bootstrap import bootstrap_ci, paired_bootstrap_delta
from hybridrag.eval.dataset import EvalExample, ranked_units
from hybridrag.eval.metrics import all_metrics
from hybridrag.generate.rewrite import Turn, rewrite_followup
from hybridrag.ingest.index import load_index
from hybridrag.llm.factory import build_llm
from hybridrag.retrieval.factory import RetrievalStack
from hybridrag.vectorstore import get_vectorstore

FORMS = ("raw", "rewritten", "ideal")
METRICS = ("recall@10", "ndcg@10", "hit@1")
DEPTH = 30  # same over-fetch as the harness: several chunks can collapse into one gold span


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", default="data/k8s_followups.jsonl")
    ap.add_argument("--index", default="k8s__structural-300")
    ap.add_argument("--variants", nargs="+", default=["dense", "hybrid+rerank"])
    ap.add_argument("--out", default="results/k8s-followups")
    ap.add_argument("--prompt", help="file with an alternative rewrite system prompt (prompt tuning)")
    a = ap.parse_args()
    prompt_name = "built-in (generate/prompts.py)"
    if a.prompt:
        import hybridrag.generate.rewrite as rewrite_module
        rewrite_module.REWRITE_SYSTEM = Path(a.prompt).read_text(encoding="utf-8").strip()
        prompt_name = a.prompt

    settings = get_settings()
    llm = build_llm(settings)
    stack = RetrievalStack(load_index(settings, a.index), settings, llm, get_vectorstore())
    rows = [json.loads(line) for line in open(a.eval, encoding="utf-8")]

    # 1) rewrite every follow-up once (same model and settings as the API)
    rewrites, rewrite_ms = {}, []
    for r in rows:
        t0 = time.perf_counter()
        rewrites[r["id"]] = rewrite_followup(llm, r["question"], [Turn(**t) for t in r["history"]],
                                             model=settings.chat_model)
        rewrite_ms.append((time.perf_counter() - t0) * 1000)

    # 2) retrieve and score each form with each variant
    per_query, scores = [], {}  # scores[(variant, form, metric)] -> list over queries
    for variant in a.variants:
        retriever = stack.get(variant)
        for r in rows:
            ex = EvalExample(id=r["id"], question=r["question"], gold_spans=r["gold_spans"])
            texts = {"raw": r["question"], "rewritten": rewrites[r["id"]], "ideal": r["standalone"]}
            rec = {"variant": variant, "id": r["id"], "type": r["meta"]["type"], "history": r["history"], **texts}
            for form in FORMS:
                m = all_metrics(ranked_units(ex, retriever.retrieve(texts[form], DEPTH)), ex.gold_units(), [1, 10])
                for k in METRICS:
                    scores.setdefault((variant, form, k), []).append(m[k])
                rec[f"{form}_metrics"] = {k: m[k] for k in METRICS}
            per_query.append(rec)

    # 3) report
    out = Path(a.out) / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    with (out / "per_query.jsonl").open("w", encoding="utf-8") as f:
        for rec in per_query:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    changed = sum(rewrites[r["id"]] != r["question"] for r in rows)
    selfc = [r for r in rows if r["meta"]["type"] == "self-contained"]
    dependent = [r for r in rows if r["meta"]["type"] != "self-contained"]
    unresolved = sum(rewrites[r["id"]] == r["question"] for r in dependent)
    md = [f"# Follow-up rewriting: {len(rows)} conversations",
          "",
          f"- Eval set: `{a.eval}` (hand-written, evidence verified verbatim)  |  index `{a.index}`",
          f"- Rewriter: `{settings.chat_model}`, temperature 0; rewrite p50 "
          f"{np.percentile(rewrite_ms, 50):.0f} ms, p95 {np.percentile(rewrite_ms, 95):.0f} ms",
          f"- Rewrite prompt: `{prompt_name}`",
          f"- Rewrites that changed the question: {changed} of {len(rows)}; context-dependent follow-ups left "
          f"unresolved (unchanged): {unresolved} of {len(dependent)}; self-contained follow-ups left "
          f"unchanged: {sum(rewrites[r['id']] == r['question'] for r in selfc)} of {len(selfc)}",
          "- Intervals: 95% bootstrap over conversations; `*` = paired interval excludes 0", ""]
    for variant in a.variants:
        md += [f"## {variant}", "", "| question form | " + " | ".join(METRICS) + " |",
               "|---|" + "---|" * len(METRICS)]
        for form in FORMS:
            cells = []
            for k in METRICS:
                ci = bootstrap_ci(np.array(scores[(variant, form, k)])).as_dict()
                cells.append(f"{ci['mean']:.3f} [{ci['lo']:.3f}, {ci['hi']:.3f}]")
            md.append(f"| {form} | " + " | ".join(cells) + " |")
        md += ["", "| comparison | " + " | ".join(f"Δ {k}" for k in METRICS) + " |", "|---|" + "---|" * len(METRICS)]
        for cand, base in (("rewritten", "raw"), ("ideal", "rewritten"), ("ideal", "raw")):
            cells = []
            for k in METRICS:
                d = paired_bootstrap_delta(np.array(scores[(variant, cand, k)]), np.array(scores[(variant, base, k)])).as_dict()
                cells.append(f"{d['delta']:+.3f} [{d['lo']:+.3f}, {d['hi']:+.3f}]{' *' if d['significant'] else ''}")
            md.append(f"| {cand} vs {base} | " + " | ".join(cells) + " |")
        md.append("")
    md += ["## Rewrites", "", "| id | type | follow-up | rewritten | ideal |", "|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['id']} | {r['meta']['type']} | {r['question']} | {rewrites[r['id']]} | {r['standalone']} |")
    (out / "results.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (Path(a.out) / "latest.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
