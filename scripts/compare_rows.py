"""Paired bootstrap between any two rows of a run (the report only compares against the baseline).

    python scripts/compare_rows.py results/scifact-ladder/<run>/per_query.jsonl hybrid+rerank::hybrid dense+rerank::dense
    python scripts/compare_rows.py A/per_query.jsonl --other B/per_query.jsonl hybrid::hybrid   # same row, two runs

Rows are paired by query id. Uses the harness's own paired_bootstrap_delta (2000 resamples, seed 0).
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict

import numpy as np

from hybridrag.eval.bootstrap import paired_bootstrap_delta


def load(path: str) -> dict[str, dict[str, dict[str, float]]]:
    rows: dict[str, dict[str, dict[str, float]]] = defaultdict(dict)
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            rows[r["row"]][r["query_id"]] = r["metrics"]
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("per_query")
    ap.add_argument("pairs", nargs="+", help="candidate::baseline row labels (labels may contain ':')")
    ap.add_argument("--other", help="take the baseline row from this second per_query.jsonl")
    ap.add_argument("--metrics", default="ndcg@10,recall@10,mrr@10")
    a = ap.parse_args()
    cand_rows = load(a.per_query)
    base_rows = load(a.other) if a.other else cand_rows
    metrics = a.metrics.split(",")
    print(f"{'candidate vs baseline':<36}" + "".join(f"{'d ' + m:<30}" for m in metrics))
    for pair in a.pairs:
        c, b = pair.split("::")
        qids = sorted(set(cand_rows[c]) & set(base_rows[b]))
        cells = []
        for m in metrics:
            d = paired_bootstrap_delta(np.array([cand_rows[c][q][m] for q in qids]),
                                       np.array([base_rows[b][q][m] for q in qids])).as_dict()
            star = " *" if d["significant"] else ""
            cells.append(f"{d['delta']:+.3f} [{d['lo']:+.3f}, {d['hi']:+.3f}]{star}")
        print(f"{c + ' vs ' + b:<36}" + "".join(f"{x:<30}" for x in cells) + f"  (n={len(qids)})")


if __name__ == "__main__":
    main()
