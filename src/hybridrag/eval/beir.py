"""Download a BEIR benchmark and convert it to this project's corpus / eval-set format.

BEIR datasets ship human relevance judgments (qrels), so they give trustworthy
retrieval numbers without any labeling work. Small ones that run on a laptop:

    scifact    5,183 docs,    300 test queries   scientific claims -> abstracts
    nfcorpus   3,633 docs,    323 test queries   medical/nutrition
    fiqa      57,638 docs,    648 test queries   financial Q&A
    arguana    8,674 docs,  1,406 test queries   counter-argument retrieval

Two sources carry the same data, published by the BEIR authors:

    ukp  the original zip on public.ukp.informatik.tu-darmstadt.de
    hf   the Hugging Face copies BeIR/<name> (corpus + queries, parquet) and
         BeIR/<name>-qrels (TSV), pinned to a commit so "scifact" always means the same bytes

Fetching and converting are separate: each source yields the same three raw inputs
(corpus rows, queries, qrels TSV) and one converter writes the output, so both sources go
through identical filtering. `source.json` next to the output records where it came from.
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, Iterable

BEIR_URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/{name}.zip"
HF_URL = "https://huggingface.co/datasets/{repo}/resolve/{rev}/{path}"
# Pinned commits of the BeIR Hugging Face repos (dataset repo, qrels repo). Unlisted
# datasets fall back to "main"; the resolved revision is still recorded in source.json.
HF_REVISIONS: dict[str, tuple[str, str]] = {
    "scifact": ("b3b5335604bf5ee3c4447671af975ea25143d4f5", "2938d17dc3b09882fdb8c12bbbe2e2dc0e75a029"),
    "fiqa": ("979c07a7cb5ccc6ca009792241fa1250b98055dd", "252958f2d646e22cab6d0c72dd3f0d5de6d0655a"),
}

Raw = tuple[Iterable[dict], dict[str, str], str, dict]  # corpus rows, queries, qrels TSV, provenance


def _get(url: str, timeout: float = 120) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 - fixed https hosts
        return resp.read()


def _fetch_ukp(name: str, split: str, log: Callable[[str], None]) -> Raw:
    url = BEIR_URL.format(name=name)
    log(f"downloading {url}")
    blob = _get(url)
    log(f"downloaded {len(blob) / 1e6:.1f} MB")
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        # Read members by name instead of extracting to disk (no path-traversal surface).
        def read(member: str) -> str:
            return zf.read(f"{name}/{member}").decode("utf-8")

        corpus = [json.loads(line) for line in read("corpus.jsonl").splitlines() if line.strip()]
        queries = {str(r["_id"]): r["text"] for r in
                   (json.loads(line) for line in read("queries.jsonl").splitlines() if line.strip())}
        qrels = read(f"qrels/{split}.tsv")
    return corpus, queries, qrels, {"source": "ukp", "url": url}


def _fetch_hf(name: str, split: str, log: Callable[[str], None]) -> Raw:
    try:
        import pyarrow.parquet as pq
    except ImportError as e:
        raise RuntimeError('The Hugging Face source needs pyarrow: pip install -e ".[beir]"') from e
    rev, qrels_rev = HF_REVISIONS.get(name, ("main", "main"))
    repo, qrels_repo = f"BeIR/{name}", f"BeIR/{name}-qrels"

    def parquet(path: str) -> list[dict]:
        url = HF_URL.format(repo=repo, rev=rev, path=path)
        log(f"downloading {url}")
        return pq.read_table(io.BytesIO(_get(url))).to_pylist()

    corpus = parquet(f"corpus/corpus-00000-of-00001.parquet")
    queries = {str(r["_id"]): r["text"] for r in parquet("queries/queries-00000-of-00001.parquet")}
    qrels_url = HF_URL.format(repo=qrels_repo, rev=qrels_rev, path=f"{split}.tsv")
    log(f"downloading {qrels_url}")
    qrels = _get(qrels_url).decode("utf-8")
    return corpus, queries, qrels, {"source": "hf", "repo": repo, "revision": rev,
                                    "qrels_repo": qrels_repo, "qrels_revision": qrels_rev}


def _eval_name(split: str) -> str:
    """The test split is the eval set; other splits (train, dev) are for tuning and never
    overwrite it."""
    return "eval.jsonl" if split == "test" else f"eval-{split}.jsonl"


def _convert(raw: Raw, name: str, split: str, out: Path, log: Callable[[str], None]) -> tuple[Path, Path]:
    corpus, queries, qrels_tsv, provenance = raw
    corpus_out, eval_out = out / "corpus.jsonl", out / _eval_name(split)
    n_docs = 0
    if corpus_out.exists() and split != "test":
        n_docs = sum(1 for _ in corpus_out.open(encoding="utf-8"))  # same corpus for every split
    else:
        with corpus_out.open("w", encoding="utf-8") as f:
            for row in corpus:
                f.write(json.dumps({"id": str(row["_id"]), "title": row.get("title") or "",
                                    "text": row.get("text") or ""}, ensure_ascii=False) + "\n")
                n_docs += 1
    qrels: dict[str, dict[str, float]] = {}
    reader = csv.reader(io.StringIO(qrels_tsv), delimiter="\t")
    next(reader)  # header: query-id, corpus-id, score
    n_pairs = 0
    for qid, did, score in reader:
        if float(score) > 0:
            qrels.setdefault(qid, {})[did] = float(score)
            n_pairs += 1
    n_queries = 0
    with eval_out.open("w", encoding="utf-8") as f:
        for qid, gold in qrels.items():
            if qid in queries:
                f.write(json.dumps({"id": qid, "question": queries[qid], "gold_docs": gold,
                                    "meta": {"source": f"beir/{name}/{split}", "status": "accepted"}},
                                   ensure_ascii=False) + "\n")
                n_queries += 1
    counts = {"docs": n_docs, "queries": n_queries, "positive_qrels": n_pairs}
    (out / ("source.json" if split == "test" else f"source-{split}.json")).write_text(json.dumps({**provenance, "split": split, **counts}, indent=2) + "\n",
                                     encoding="utf-8")
    log(f"{name} ({provenance['source']}): {n_docs} docs, {n_queries} {split} queries, "
        f"{n_pairs} positive qrels -> {out}")
    return corpus_out, eval_out


def download_beir(name: str, out_root: str | Path, split: str = "test",
                  log: Callable[[str], None] = print, source: str = "auto") -> tuple[Path, Path]:
    """Returns (corpus.jsonl, eval.jsonl) paths under out_root/<name>/.

    source: "ukp", "hf", or "auto" (UKP first; on a network failure, say so and use HF)."""
    if source not in ("auto", "ukp", "hf"):
        raise ValueError(f"source must be auto, ukp or hf, not {source!r}")
    out = Path(out_root) / name
    corpus_out, eval_out = out / "corpus.jsonl", out / _eval_name(split)
    if corpus_out.exists() and eval_out.exists():
        log(f"{name}: already present at {out}")
        return corpus_out, eval_out
    out.mkdir(parents=True, exist_ok=True)
    if source == "hf":
        raw = _fetch_hf(name, split, log)
    else:
        try:
            raw = _fetch_ukp(name, split, log)
        except OSError as e:  # URLError, timeouts and connection errors are all OSError
            if source == "ukp":
                raise
            log(f"UKP download failed ({e}); falling back to the Hugging Face copy")
            raw = _fetch_hf(name, split, log)
    return _convert(raw, name, split, out, log)
