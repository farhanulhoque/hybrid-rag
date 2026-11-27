"""Render experiment results as a console table and as markdown."""

from __future__ import annotations

from rich.console import Console
from rich.table import Table

from hybridrag.eval.harness import RunResult

ANSWER_COLS = ["faithfulness", "relevance", "correctness", "citation_precision", "uncited_rate", "abstained"]


def _cell(s: dict | None) -> str:
    if not s or s.get("mean") is None or s["mean"] != s["mean"]:
        return "-"
    return f"{s['mean']:.3f} [{s['lo']:.3f}, {s['hi']:.3f}]"


def _delta(d: dict | None) -> str:
    if not d:
        return "-"
    return f"{d['delta']:+.3f} [{d['lo']:+.3f}, {d['hi']:+.3f}]" + (" *" if d["significant"] else "")


def _retrieval_tables(result: RunResult) -> tuple[list[str], list[list[str]], list[str], list[list[str]]]:
    cols = result.headline
    head = ["variant", *cols, "p50 ms", "p95 ms"]
    body = []
    for r in result.rows:
        lat = r.summary["latency_ms"]
        name = r.label + (" (baseline)" if r.label == result.baseline else "")
        body.append([name, *[_cell(r.summary.get(c)) for c in cols], f"{lat['p50']:.1f}", f"{lat['p95']:.1f}"])
    dhead = ["variant", *[f"Δ {c}" for c in cols]]
    dbody = [[r.label, *[_delta(r.deltas.get(c)) for c in cols]] for r in result.rows if r.label != result.baseline]
    return head, body, dhead, dbody


def _answer_tables(result: RunResult):
    present = [c for c in ANSWER_COLS if any(c in r.summary for r in result.answer_rows)]
    head = ["variant", *present, "n"]
    body = [[r.label, *[_cell(r.summary.get(c)) for c in present],
             str(len(next(iter(r.per_query.values()))))] for r in result.answer_rows]
    dhead = ["variant", *[f"Δ {c}" for c in present]]
    dbody = [[r.label, *[_delta(r.deltas.get(c)) for c in present]] for r in result.answer_rows[1:]]
    return head, body, dhead, dbody


def render_console(result: RunResult, console: Console) -> None:
    def table(title: str, head: list[str], body: list[list[str]]) -> None:
        t = Table(title=title, title_justify="left", header_style="bold")
        for h in head:
            t.add_column(h, no_wrap=(h == "variant"))
        for row in body:
            t.add_row(*row)
        console.print(t)

    head, body, dhead, dbody = _retrieval_tables(result)
    m = result.meta
    console.print(f"\n[bold]{result.config.name}[/bold]  |  {result.num_queries} queries  |  "
                  f"{result.relevance_mode}-level relevance  |  embed={m['embedding_model']}  "
                  f"rerank={m['reranker']}")
    table("Retrieval: mean [95% bootstrap CI]", head, body)
    if dbody:
        table(f"Paired delta vs baseline '{result.baseline}'  (* = 95% CI excludes 0)", dhead, dbody)
    if result.answer_rows:
        head, body, dhead, dbody = _answer_tables(result)
        table("Answer quality (LLM-judged): mean [95% bootstrap CI]", head, body)
        if dbody:
            table(f"Paired delta vs '{result.answer_rows[0].label}'  (* = 95% CI excludes 0)", dhead, dbody)
    if m["llm_backend"] == "offline":
        console.print("[yellow]LLM_BACKEND=offline: these numbers validate the plumbing only. "
                      "They are not retrieval-quality results.[/yellow]")
    if result.out_dir:
        console.print(f"Wrote {result.out_dir}")


def _md_table(head: list[str], body: list[list[str]]) -> str:
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join(["---"] * len(head)) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in body]
    return "\n".join(lines)


def _latency_note(result: RunResult) -> str:
    """Say what the latency columns measure, so they are not read as end-to-end numbers."""
    q = result.meta.get("query_embed_ms")
    rr = [f"{r.label} {r.summary['latency_ms']['rerank_p50']:.0f}"
          for r in result.rows if "rerank_p50" in r.summary.get("latency_ms", {})]
    parts = ["- Latency columns: retrieval only, query embeddings computed beforehand"]
    if q:
        parts.append(f"(query embedding measured separately: p50 {q['p50']:.1f} ms, p95 {q['p95']:.1f} ms; "
                     "near 0 when served from the embedding cache)")
    if rr:
        parts.append(f"| rerank p50 ms (included in the row): {', '.join(rr)}")
    return " ".join(parts)


def to_markdown(result: RunResult) -> str:
    cfg, m = result.config, result.meta
    head, body, dhead, dbody = _retrieval_tables(result)
    out = [f"# {cfg.name}", ""]
    if m["llm_backend"] == "offline":
        out += ["> **LLM_BACKEND=offline** - smoke-test run with the deterministic test double. "
                "These numbers validate the plumbing only and are not retrieval-quality results.", ""]
    out += [
        f"- Run: {m['timestamp']}  (hybridrag {m['hybridrag_version']}, Python {m['python']})",
        f"- Corpus: `{cfg.corpus}`  |  Eval set: `{cfg.eval_set}`  |  **{result.num_queries} queries**, "
        f"{result.relevance_mode}-level relevance",
        f"- Embedding model: `{m['embedding_model']}`  |  Reranker: `{m['reranker']}`  |  "
        f"Generator: `{m['chat_model']}`  |  Judge: `{m['judge_model']}`",
        f"- RRF k={m['rrf_k']}, BM25 weight={m.get('rrf_bm25_weight', 1.0)}, first-stage depth={m['fetch_k']}, BM25 stemming={m['bm25_stemming']}, "
        f"scored on the top {m['retrieval_depth']} chunks per query",
        f"- Intervals: 95% percentile bootstrap over queries, {cfg.bootstrap_samples} resamples, seed {cfg.seed}",
        _latency_note(result),
        "",
        "## Retrieval",
        "",
        "Mean [95% CI].",
        "",
        _md_table(head, body),
        "",
    ]
    if dbody:
        out += [f"### Lift over baseline `{result.baseline}`", "",
                "Paired bootstrap on per-query differences. `*` = the 95% CI excludes 0.", "",
                _md_table(dhead, dbody), ""]
    if len(cfg.chunkers) > 1:
        seen, rows = set(), []
        for r in result.rows:
            if r.chunker not in seen:
                seen.add(r.chunker)
                rows.append([r.chunker, str(r.index_stats["num_chunks"]), str(r.index_stats["avg_chunk_words"])])
        out += ["### Indexes", "", _md_table(["chunker", "chunks", "avg words/chunk"], rows), ""]
    # full metric grid
    all_cols = [c for c in result.rows[0].summary if c != "latency_ms"]
    out += ["### All metrics (means)", "",
            _md_table(["variant", *all_cols],
                      [[r.label, *[f"{r.summary[c]['mean']:.3f}" for c in all_cols]] for r in result.rows]), ""]
    if result.answer_rows:
        head, body, dhead, dbody = _answer_tables(result)
        out += ["## Answer quality (LLM-judged)", "",
                f"Sample of {body[0][-1]} queries, top-{cfg.answers.top_k} chunks to the generator. "
                "`+ enforce` = after dropping sentences that failed citation verification.", "",
                _md_table(head, body), ""]
        if dbody:
            out += [f"### Change vs `{result.answer_rows[0].label}`", "", _md_table(dhead, dbody), ""]
    s = m.get("llm_stats", {})
    if s.get("backend") != "offline":
        out += ["## Cost / traffic", "",
                f"- chat calls: {s.get('chat_calls')}, embedding requests: {s.get('embed_calls')} "
                f"({s.get('embed_cache_hits')} of {s.get('embed_texts')} texts served from the local cache)",
                f"- tokens: {s.get('prompt_tokens')} prompt, {s.get('completion_tokens')} completion",
                f"- endpoint failovers: {s.get('failovers')}  |  last endpoint used: {s.get('last_endpoint')}", ""]
    return "\n".join(out)
