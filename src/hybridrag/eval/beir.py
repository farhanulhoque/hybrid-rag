"""Download a BEIR benchmark and convert it to this project's corpus / eval-set format.

BEIR datasets ship human relevance judgments (qrels), so they give trustworthy
retrieval numbers without any labeling work. Small ones that run on a laptop:

    scifact    5,183 docs,    300 test queries   scientific claims -> abstracts
    nfcorpus   3,633 docs,    323 test queries   medical/nutrition
    fiqa      57,638 docs,    648 test queries   financial Q&A
    arguana    8,674 docs,  1,406 test queries   counter-argument retrieval
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

BEIR_URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/{name}.zip"


def download_beir(name: str, out_root: str | Path, split: str = "test",
                  log: Callable[[str], None] = print) -> tuple[Path, Path]:
    """Returns (corpus.jsonl, eval.jsonl) paths under out_root/<name>/."""
    out = Path(out_root) / name
    corpus_out, eval_out = out / "corpus.jsonl", out / "eval.jsonl"
    if corpus_out.exists() and eval_out.exists():
        log(f"{name}: already present at {out}")
        return corpus_out, eval_out
    out.mkdir(parents=True, exist_ok=True)
    url = BEIR_URL.format(name=name)
    log(f"downloading {url}")
    with urllib.request.urlopen(url, timeout=120) as resp:  # noqa: S310 - fixed https URL
        blob = resp.read()
    log(f"downloaded {len(blob) / 1e6:.1f} MB; converting")
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        # Read members by name instead of extracting to disk (no path-traversal surface).
        def read(member: str) -> str:
            return zf.read(f"{name}/{member}").decode("utf-8")

        n_docs = 0
        with corpus_out.open("w", encoding="utf-8") as f:
            for line in read("corpus.jsonl").splitlines():
                if line.strip():
                    row = json.loads(line)
                    f.write(json.dumps({"id": str(row["_id"]), "title": row.get("title", ""),
                                        "text": row.get("text", "")}, ensure_ascii=False) + "\n")
                    n_docs += 1
        queries = {}
        for line in read("queries.jsonl").splitlines():
            if line.strip():
                row = json.loads(line)
                queries[str(row["_id"])] = row["text"]
        qrels: dict[str, dict[str, float]] = {}
        reader = csv.reader(io.StringIO(read(f"qrels/{split}.tsv")), delimiter="\t")
        next(reader)  # header: query-id, corpus-id, score
        for qid, did, score in reader:
            if float(score) > 0:
                qrels.setdefault(qid, {})[did] = float(score)
    with eval_out.open("w", encoding="utf-8") as f:
        for qid, gold in qrels.items():
            if qid in queries:
                f.write(json.dumps({"id": qid, "question": queries[qid], "gold_docs": gold,
                                    "meta": {"source": f"beir/{name}/{split}", "status": "accepted"}},
                                   ensure_ascii=False) + "\n")
    log(f"{name}: {n_docs} docs, {len(qrels)} {split} queries -> {out}")
    return corpus_out, eval_out
