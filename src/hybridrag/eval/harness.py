"""The experiment runner.

One experiment = one eval set x a grid of (chunker, retrieval variant). Every cell is
scored on exactly the same queries, with bootstrap CIs, and compared to a named
baseline with a paired bootstrap. Output is a results table plus per-query dumps, so
any number in the table can be traced back to the queries that produced it.

    rag eval experiments/sample_ladder.yaml
"""

from __future__ import annotations

import json
import platform
import random
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np
import yaml

from hybridrag import __version__
from hybridrag.config import Settings
from hybridrag.eval.bootstrap import bootstrap_ci, paired_bootstrap_delta
from hybridrag.eval.dataset import EvalExample, load_eval_set, ranked_units
from hybridrag.eval.judges import AnswerJudge
from hybridrag.eval.metrics import all_metrics
from hybridrag.generate.generator import Generator
from hybridrag.generate.verify import CitationVerifier, enforce
from hybridrag.ingest.index import ingest
from hybridrag.llm.base import LLM
from hybridrag.pipeline import RAGPipeline
from hybridrag.retrieval.factory import RetrievalStack
from hybridrag.retrieval.rerank import Reranker
from hybridrag.vectorstore import VectorStore

OVERFETCH = 3  # retrieve 3x max(k) chunks: several chunks can collapse into one gold unit


@dataclass
class AnswerEvalConfig:
    enabled: bool = False
    limit: int = 50  # LLM-judged metrics cost several calls per query; sample this many
    top_k: int = 5  # chunks given to the generator
    variants: list[str] = field(default_factory=list)  # default: baseline + last variant
    verify: bool = True
    enforce: bool = True  # also score the answer after dropping unverified sentences


@dataclass
class ExperimentConfig:
    name: str
    corpus: str
    eval_set: str
    chunkers: list[str] = field(default_factory=lambda: ["fixed:200:0"])
    variants: list[str] = field(default_factory=lambda: ["dense", "bm25", "hybrid", "hybrid+rerank"])
    baseline: str = ""  # row label; default = first row
    ks: list[int] = field(default_factory=lambda: [1, 3, 5, 10])
    limit: int | None = None  # evaluate on a seeded sample of this many queries
    reviewed_only: bool = False
    bootstrap_samples: int = 2000
    seed: int = 0
    answers: AnswerEvalConfig = field(default_factory=AnswerEvalConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> "ExperimentConfig":
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if "chunker" in raw:
            raw["chunkers"] = [raw.pop("chunker")]
        answers = AnswerEvalConfig(**(raw.pop("answers", None) or {}))
        return cls(answers=answers, **raw)

    def label(self, chunker: str, variant: str) -> str:
        return variant if len(self.chunkers) == 1 else f"{chunker} / {variant}"


@dataclass
class Row:
    label: str
    chunker: str
    variant: str
    per_query: dict[str, np.ndarray]  # metric -> one value per query
    latency_ms: np.ndarray
    index_stats: dict[str, Any]
    summary: dict[str, dict] = field(default_factory=dict)  # metric -> {mean, lo, hi}
    rerank_ms: np.ndarray | None = None  # scoring time alone (a component of latency_ms)
    deltas: dict[str, dict] = field(default_factory=dict)  # metric -> paired delta vs baseline


@dataclass
class AnswerRow:
    label: str
    per_query: dict[str, np.ndarray]  # NaN where a metric is undefined for a query
    summary: dict[str, dict] = field(default_factory=dict)
    deltas: dict[str, dict] = field(default_factory=dict)


@dataclass
class RunResult:
    config: ExperimentConfig
    rows: list[Row]
    answer_rows: list[AnswerRow]
    baseline: str
    num_queries: int
    relevance_mode: str
    meta: dict[str, Any]
    out_dir: Path | None = None

    @property
    def headline(self) -> list[str]:
        k = max(self.config.ks)
        cols = [f"ndcg@{k}", f"recall@{k}", f"mrr@{k}"]
        return cols + (["hit@1"] if 1 in self.config.ks else [])


def _ci(values: np.ndarray, cfg: ExperimentConfig) -> dict:
    v = values[~np.isnan(values)]
    return {**bootstrap_ci(v, cfg.bootstrap_samples, seed=cfg.seed).as_dict(), "n": int(len(v))}


def _paired(cand: np.ndarray, base: np.ndarray, cfg: ExperimentConfig) -> dict | None:
    mask = ~np.isnan(cand) & ~np.isnan(base)  # pair only queries where both are defined
    if mask.sum() < 2:
        return None
    return {**paired_bootstrap_delta(cand[mask], base[mask], cfg.bootstrap_samples, seed=cfg.seed).as_dict(),
            "n": int(mask.sum())}


def run_experiment(
    cfg: ExperimentConfig,
    *,
    settings: Settings,
    llm: LLM,
    store: VectorStore,
    reranker: Reranker | None = None,
    out_root: str | Path | None = "results",
    log: Callable[[str], None] = lambda s: None,
    track: Callable[[list, str], Any] = lambda it, desc: it,
) -> RunResult:
    examples = load_eval_set(cfg.eval_set, reviewed_only=cfg.reviewed_only)
    if cfg.limit and cfg.limit < len(examples):
        examples = random.Random(cfg.seed).sample(examples, cfg.limit)
    max_k = max(cfg.ks)
    depth = max_k * OVERFETCH
    modes = {e.mode for e in examples}
    log(f"eval set: {len(examples)} queries ({'/'.join(sorted(modes))}-level relevance)")

    rows: list[Row] = []
    per_query_dump: list[dict] = []
    stacks: dict[str, RetrievalStack] = {}

    # Embed every query once before any row is timed. Otherwise the first dense-using row
    # pays the embedding call and later rows read it from the cache, so latency columns
    # depend on row order. The embedding cost is reported on its own instead.
    query_embed_ms: list[float] = []
    if any(not v.startswith("bm25") for v in cfg.variants):
        for ex in track(examples, "embedding queries"):
            t0 = time.perf_counter()
            llm.embed_query(ex.question)
            query_embed_ms.append((time.perf_counter() - t0) * 1000)
    for chunker in cfg.chunkers:
        index = ingest(cfg.corpus, chunker, settings=settings, llm=llm, store=store)
        log(f"index {index.name}: {index.manifest['num_chunks']} chunks from {index.manifest['num_docs']} docs "
            f"(avg {index.manifest['avg_chunk_words']} words)")
        stack = stacks[chunker] = RetrievalStack(index, settings, llm, store, reranker)
        for variant in cfg.variants:
            label = cfg.label(chunker, variant)
            retriever = stack.get(variant)
            metrics: dict[str, list[float]] = {}
            latencies: list[float] = []
            rerank_latencies: list[float] = []
            for ex in track(examples, f"retrieval: {label}"):
                t0 = time.perf_counter()
                results = retriever.retrieve(ex.question, depth)
                latencies.append((time.perf_counter() - t0) * 1000)
                if (rr_ms := getattr(retriever, "last_rerank_ms", None)) is not None:
                    rerank_latencies.append(rr_ms)
                units = ranked_units(ex, results)
                m = all_metrics(units, ex.gold_units(), cfg.ks)
                for name, val in m.items():
                    metrics.setdefault(name, []).append(val)
                per_query_dump.append({
                    "row": label, "query_id": ex.id, "question": ex.question,
                    "gold": sorted(ex.gold_units()), "ranked_units": units[:max_k],
                    "top_chunks": [r.chunk.id for r in results[:max_k]],
                    "metrics": {k: m[k] for k in m if k.endswith(f"@{max_k}")},
                    "latency_ms": round(latencies[-1], 2),
                    **({"rerank_ms": round(rerank_latencies[-1], 2)} if rerank_latencies else {}),
                })
            rows.append(Row(
                label, chunker, variant,
                {k: np.asarray(v) for k, v in metrics.items()},
                np.asarray(latencies),
                {k: index.manifest[k] for k in ("num_docs", "num_chunks", "avg_chunk_words")},
                rerank_ms=np.asarray(rerank_latencies) if rerank_latencies else None,
            ))

    baseline = cfg.baseline or rows[0].label
    by_label = {r.label: r for r in rows}
    if baseline not in by_label:
        # allow `baseline: dense` in a multi-chunker run -> first chunker's dense row
        baseline = cfg.label(cfg.chunkers[0], baseline)
    if baseline not in by_label:
        raise ValueError(f"baseline {cfg.baseline!r} is not one of the rows: {', '.join(by_label)}")
    base = by_label[baseline]
    for r in rows:
        r.summary = {m: _ci(v, cfg) for m, v in r.per_query.items()}
        r.summary["latency_ms"] = {"p50": float(np.percentile(r.latency_ms, 50)),
                                   "p95": float(np.percentile(r.latency_ms, 95))}
        if r.rerank_ms is not None:
            r.summary["latency_ms"]["rerank_p50"] = float(np.percentile(r.rerank_ms, 50))
            r.summary["latency_ms"]["rerank_p95"] = float(np.percentile(r.rerank_ms, 95))
        if r is not base:
            r.deltas = {m: d for m, v in r.per_query.items() if (d := _paired(v, base.per_query[m], cfg))}

    # ------------------------------------------------------------ answers
    answer_rows: list[AnswerRow] = []
    answers_dump: list[dict] = []
    if cfg.answers.enabled:
        a = cfg.answers
        subset = examples if a.limit >= len(examples) else random.Random(cfg.seed).sample(examples, a.limit)
        wanted = a.variants or list(dict.fromkeys([base.variant, cfg.variants[-1]]))
        judge = AnswerJudge(llm, settings.effective_judge_model)
        generator = Generator(llm)
        verifier = CitationVerifier(llm, settings.effective_judge_model)
        for chunker in cfg.chunkers:
            for variant in wanted:
                label = cfg.label(chunker, variant)
                pipe = RAGPipeline(stacks[chunker].get(variant), generator, verifier)
                plain: dict[str, list[float]] = {}
                enforced: dict[str, list[float]] = {}
                for ex in track(subset, f"answers: {label}"):
                    res = pipe.run(ex.question, k=a.top_k, verify=a.verify or a.enforce)
                    ctx = [r.chunk.text for r in res.retrieved]
                    rec = {"row": label, "query_id": ex.id, "question": ex.question,
                           "gold_answer": ex.gold_answer, "contexts": [r.chunk.id for r in res.retrieved]}
                    scored = _score_answer(judge, ex, res.answer, ctx, res.verification)
                    _append(plain, scored)
                    rec["answer"] = {"text": res.answer.text, "scores": _scores(scored), **scored["detail"]}
                    if a.enforce and res.verification is not None:
                        final = enforce(res.answer, res.verification)
                        if final.text == res.answer.text:
                            scored_e = scored
                        else:
                            # Re-verify so citation metrics describe the enforced text.
                            scored_e = _score_answer(judge, ex, final, ctx, verifier.verify(final))
                        _append(enforced, scored_e)
                        rec["enforced"] = {"text": final.text, "scores": _scores(scored_e), **scored_e["detail"]}
                    answers_dump.append(rec)
                answer_rows.append(AnswerRow(label, {k: np.asarray(v, dtype=float) for k, v in plain.items()}))
                if enforced:
                    answer_rows.append(AnswerRow(f"{label} + enforce",
                                                 {k: np.asarray(v, dtype=float) for k, v in enforced.items()}))
        if answer_rows:
            abase = answer_rows[0]
            for ar in answer_rows:
                ar.summary = {m: _ci(v, cfg) for m, v in ar.per_query.items()}
                if ar is not abase:
                    ar.deltas = {m: d for m, v in ar.per_query.items() if (d := _paired(v, abase.per_query[m], cfg))}

    result = RunResult(
        config=cfg, rows=rows, answer_rows=answer_rows, baseline=baseline,
        num_queries=len(examples), relevance_mode="/".join(sorted(modes)),
        meta={
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "hybridrag_version": __version__,
            "python": platform.python_version(),
            "llm_backend": settings.llm_backend,
            "embedding_model": llm.embedding_model,
            "chat_model": llm.chat_model,
            "judge_model": settings.effective_judge_model if settings.llm_backend != "offline" else llm.chat_model,
            "reranker": stacks[cfg.chunkers[0]]._reranker.name if stacks[cfg.chunkers[0]]._reranker else None,
            "rrf_k": settings.rrf_k, "rrf_bm25_weight": settings.rrf_bm25_weight,
            "fetch_k": settings.fetch_k, "bm25_stemming": settings.bm25_stemming,
            "retrieval_depth": depth,
            # First-call cost per query (0 ms-ish if the embedding cache already held it).
            "query_embed_ms": ({"p50": float(np.percentile(query_embed_ms, 50)),
                                "p95": float(np.percentile(query_embed_ms, 95))} if query_embed_ms else None),
            "llm_stats": llm.stats(),
        },
    )
    if out_root is not None:
        _write(result, Path(out_root), per_query_dump, answers_dump)
    return result


def _scores(scored: dict) -> dict:
    """Per-query judge scores for answers.jsonl, so every judged number can be audited."""
    return {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in scored.items() if k != "detail"}


def _score_answer(judge: AnswerJudge, ex: EvalExample, answer, contexts: list[str], verification) -> dict:
    f = judge.faithfulness(answer.text, contexts)
    out = {
        "faithfulness": f.score if f.score is not None else np.nan,
        "relevance": judge.relevance(ex.question, answer.text),
        "abstained": 1.0 if answer.abstained else 0.0,
    }
    if ex.gold_answer:
        out["correctness"] = judge.correctness(ex.question, answer.text, ex.gold_answer)
    detail: dict[str, Any] = {"claims": f.claims, "claims_supported": f.supported}
    if verification is not None:
        cp = verification.citation_precision
        out["citation_precision"] = cp if cp is not None else np.nan
        n = verification.num_claims
        out["uncited_rate"] = (verification.summary()["uncited"] / n) if n else np.nan
        detail["verification"] = [asdict(c) for c in verification.claims]
    out["detail"] = detail
    return out


def _append(acc: dict[str, list[float]], scored: dict) -> None:
    for k, v in scored.items():
        if k != "detail":
            acc.setdefault(k, []).append(v)


def result_to_dict(result: RunResult) -> dict:
    return {
        "name": result.config.name,
        "config": asdict(result.config),
        "baseline": result.baseline,
        "num_queries": result.num_queries,
        "relevance_mode": result.relevance_mode,
        "meta": result.meta,
        "rows": [{"label": r.label, "chunker": r.chunker, "variant": r.variant, "index": r.index_stats,
                  "metrics": r.summary, "delta_vs_baseline": r.deltas} for r in result.rows],
        "answer_rows": [{"label": r.label, "metrics": r.summary, "delta_vs_first_row": r.deltas}
                        for r in result.answer_rows],
    }


def _write(result: RunResult, out_root: Path, per_query: list[dict], answers: list[dict]) -> None:
    from hybridrag.eval.report import to_markdown

    out = out_root / result.config.name / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)

    def clean(o):  # NaN is not valid JSON
        if isinstance(o, float) and o != o:
            return None
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        return o

    (out / "summary.json").write_text(json.dumps(clean(result_to_dict(result)), indent=2), encoding="utf-8")
    md = to_markdown(result)
    (out / "results.md").write_text(md, encoding="utf-8")
    (out_root / result.config.name / "latest.md").write_text(md, encoding="utf-8")
    with (out / "per_query.jsonl").open("w", encoding="utf-8") as f:
        for r in per_query:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if answers:
        with (out / "answers.jsonl").open("w", encoding="utf-8") as f:
            for r in answers:
                f.write(json.dumps(clean(r), ensure_ascii=False) + "\n")
    result.out_dir = out
