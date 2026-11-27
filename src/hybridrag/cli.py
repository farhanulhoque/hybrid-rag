"""Command-line interface.  `rag --help`"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.markup import escape
from rich.progress import Progress, track
from rich.table import Table

from hybridrag.config import Settings, get_settings

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Hybrid-retrieval RAG with an evaluation harness.")
evalset_app = typer.Typer(no_args_is_help=True, help="Build and review labeled eval sets.")
data_app = typer.Typer(no_args_is_help=True, help="Download benchmark corpora.")
app.add_typer(evalset_app, name="evalset")
app.add_typer(data_app, name="data")

# Windows defaults piped/redirected stdout to the ANSI code page (cp1252), which cannot
# encode characters the reports print (e.g. "Δ"). Force UTF-8 before the Console binds.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower().replace("-", "") != "utf8":
        _stream.reconfigure(encoding="utf-8", errors="replace")

console = Console()
logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")


def _track(items, desc):
    return track(items, description=desc, console=console, transient=True)


def _runtime(settings: Settings | None = None):
    from hybridrag.llm.factory import build_llm
    from hybridrag.vectorstore import VectorStore

    settings = settings or get_settings()
    return settings, build_llm(settings), VectorStore.from_settings(settings)


def _fail(msg: str) -> None:
    console.print(f"[red]error:[/red] {escape(msg)}")
    raise typer.Exit(1)


# ------------------------------------------------------------------ ingest
@app.command()
def ingest(
    corpus: Path = typer.Argument(..., help="Directory of .md/.txt/.pdf files, or a .jsonl corpus."),
    chunker: str = typer.Option("fixed:200:0", help="fixed:SIZE:OVERLAP | sentence:MAX:OVERLAP_SENTS | structural:MAX"),
    name: Optional[str] = typer.Option(None, help="Index name (default: <corpus>__<chunker>)."),
    force: bool = typer.Option(False, help="Rebuild even if the index exists."),
):
    """Chunk a corpus, embed it, and build an index."""
    from hybridrag.ingest.index import ingest as do_ingest

    settings, llm, store = _runtime()
    try:
        with Progress(console=console, transient=True) as prog:
            task = prog.add_task("embedding", total=None)
            index = do_ingest(corpus, chunker, settings=settings, llm=llm, store=store, name=name, force=force,
                              progress=lambda done, total: prog.update(task, completed=done, total=total))
    except Exception as e:  # noqa: BLE001 - CLI boundary
        _fail(str(e))
    m = index.manifest
    console.print(f"[green]index ready:[/green] {index.name}  ({m['num_docs']} docs -> {m['num_chunks']} chunks, "
                  f"avg {m['avg_chunk_words']} words, embeddings: {llm.embedding_model})")


@app.command()
def indexes():
    """List indexes."""
    from hybridrag.ingest.index import list_indexes, load_index

    settings = get_settings()
    t = Table("name", "corpus", "chunker", "docs", "chunks", "avg words", "embedding models")
    for n in list_indexes(settings):
        m = load_index(settings, n).manifest
        t.add_row(n, m["corpus"], m["chunker"], str(m["num_docs"]), str(m["num_chunks"]),
                  str(m["avg_chunk_words"]), ", ".join(m.get("collections", {})))
    console.print(t)


@app.command()
def sync():
    """Make every built index usable with the current vector store: load its vectors where they
    are missing or incomplete (embeddings come from the local cache), and rebuild indexes made
    by an older chunker version. Run it after switching QDRANT_URL."""
    from hybridrag.ingest.index import ingest as do_ingest
    from hybridrag.ingest.index import list_indexes, load_index

    settings, llm, store = _runtime()
    for n in list_indexes(settings):
        m = load_index(settings, n).manifest
        if not Path(m["corpus"]).exists():
            console.print(f"[yellow]skip[/yellow] {n}: corpus {m['corpus']} is missing")
            continue
        try:
            with Progress(console=console, transient=True) as prog:
                task = prog.add_task(n, total=None)
                idx = do_ingest(m["corpus"], m["chunker"], settings=settings, llm=llm, store=store, name=n,
                                progress=lambda done, total: prog.update(task, completed=done, total=total))
        except Exception as e:  # noqa: BLE001 - report and continue with the next index
            console.print(f"[red]fail[/red] {n}: {e}")
            continue
        console.print(f"[green]ok[/green]   {n}: {idx.manifest['num_chunks']:,} chunks")


# ------------------------------------------------------------------- query
@app.command()
def query(
    question: str,
    index: Optional[str] = typer.Option(None),
    variant: Optional[str] = typer.Option(None, help="dense | bm25 | hybrid, optionally +rerank"),
    k: int = typer.Option(5, "--k", "-k", help="Chunks given to the generator."),
    verify: bool = typer.Option(True, help="Verify citations."),
    enforce: bool = typer.Option(False, help="Drop sentences that fail verification."),
    retrieve_only: bool = typer.Option(False, "--retrieve-only", help="Skip generation; show ranked chunks."),
):
    """Ask a question. Prints the cited answer, the verification verdicts and the sources."""
    from hybridrag.generate.generator import Generator
    from hybridrag.generate.verify import CitationVerifier
    from hybridrag.ingest.index import load_index, resolve_index_name
    from hybridrag.pipeline import RAGPipeline
    from hybridrag.retrieval.factory import RetrievalStack

    settings, llm, store = _runtime()
    try:
        idx = load_index(settings, resolve_index_name(settings, index))
        retriever = RetrievalStack(idx, settings, llm, store).get(variant or settings.default_variant)
        if retrieve_only:
            for i, r in enumerate(retriever.retrieve(question, k), start=1):
                trace = "  ".join(f"{a}={b:.3g}" for a, b in r.trace.items())
                console.print(f"[bold]{i}. {escape(r.chunk.id)}[/bold]  {escape(r.chunk.title)}  [dim]{trace}[/dim]")
                console.print(f"   {escape(' '.join(r.chunk.text.split())[:300])}")
            return
        judge_model = settings.effective_judge_model if settings.llm_backend != "offline" else None
        res = RAGPipeline(retriever, Generator(llm), CitationVerifier(llm, judge_model)).run(
            question, k=k, verify=verify, enforce_citations=enforce)
    except Exception as e:  # noqa: BLE001
        _fail(str(e))
    console.print(f"\n[bold]{escape(res.answer.text)}[/bold]\n")
    if res.draft:
        console.print(f"[dim]before enforcement: {escape(res.draft.text)}[/dim]\n")
    if res.verification and res.verification.claims:
        colors = {"supported": "green", "partial": "yellow", "unsupported": "red", "uncited": "red"}
        for c in res.verification.claims:
            console.print(f"  [{colors[c.verdict]}]{c.verdict:<11}[/] {escape(c.claim)}  [dim]{escape(c.reason)}[/dim]")
        console.print()
    for c in res.answer.citations:
        console.print(f"  \\[{c.marker}] {escape(c.title)} [dim]({escape(c.chunk_id)}, chars {c.start}-{c.end})[/dim]")
    timing = "  ".join(f"{a}={b:.0f}ms" for a, b in res.timings_ms.items())
    console.print(f"\n[dim]{idx.name} | {res.variant} | {timing}[/dim]")


# -------------------------------------------------------------------- eval
@app.command("eval")
def eval_cmd(
    config: Path = typer.Argument(..., help="Experiment YAML (see experiments/)."),
    out: Path = typer.Option(Path("results"), help="Where to write results."),
    limit: Optional[int] = typer.Option(None, help="Override: evaluate on a sample of N queries."),
    answers: Optional[bool] = typer.Option(None, "--answers/--no-answers", help="Override answers.enabled."),
):
    """Run an experiment: score every (chunker, variant) on the eval set and print the table."""
    from hybridrag.eval.harness import ExperimentConfig, run_experiment
    from hybridrag.eval.report import render_console

    cfg = ExperimentConfig.from_yaml(config)
    if limit is not None:
        cfg.limit = limit
    if answers is not None:
        cfg.answers.enabled = answers
    settings, llm, store = _runtime()
    try:
        result = run_experiment(cfg, settings=settings, llm=llm, store=store, out_root=out,
                                log=lambda s: console.print(f"[dim]{s}[/dim]"), track=_track)
    except Exception as e:  # noqa: BLE001
        _fail(str(e))
    render_console(result, console)


# ------------------------------------------------------------------ evalset
@evalset_app.command("build")
def evalset_build(
    index: str = typer.Option(..., help="Index to sample chunks from."),
    out: Path = typer.Option(..., help="Output .jsonl"),
    n: int = typer.Option(100, help="Number of questions to produce."),
    seed: int = 0,
    min_words: int = typer.Option(40, help="Skip chunks shorter than this."),
    max_per_doc: int = typer.Option(2, help="Cap questions per document (spreads coverage)."),
    paraphrase: bool = typer.Option(False, help="Second LLM pass that rewords each question (less lexical overlap)."),
    pool_depth: int = typer.Option(0, help="If > 0: check the top-N hybrid results for other answering passages."),
):
    """Generate a synthetic eval set from an index (then review it with `rag evalset review`)."""
    from hybridrag.eval.dataset import write_rows
    from hybridrag.eval.synth import build_eval_set
    from hybridrag.ingest.index import load_index
    from hybridrag.retrieval.factory import RetrievalStack

    settings, llm, store = _runtime()
    try:
        idx = load_index(settings, index)
        pool = RetrievalStack(idx, settings, llm, store).get("hybrid") if pool_depth > 0 else None
        model = settings.effective_judge_model if settings.llm_backend != "offline" else None
        rows, stats = build_eval_set(idx, llm, n, seed=seed, min_words=min_words, max_per_doc=max_per_doc,
                                     paraphrase=paraphrase, pool_retriever=pool, pool_depth=pool_depth,
                                     model=model, track=_track)
    except Exception as e:  # noqa: BLE001
        _fail(str(e))
    write_rows(out, rows)
    console.print_json(json.dumps(stats))
    console.print(f"[green]wrote {len(rows)} examples to {out}[/green]  next: rag evalset review {out}")


@evalset_app.command("review")
def evalset_review(path: Path, n: int = typer.Option(30, help="How many unreviewed items to look at."), seed: int = 0):
    """Interactively accept / reject / edit eval examples. Saves after every decision."""
    from hybridrag.eval.review import review

    console.print_json(json.dumps(review(path, n, seed, console)))


@evalset_app.command("stats")
def evalset_stats(path: Path):
    """Review status and acceptance rate (with a 95% Wilson interval) for an eval set."""
    from hybridrag.eval.dataset import read_rows
    from hybridrag.eval.review import review_stats

    console.print_json(json.dumps(review_stats(read_rows(path))))


# --------------------------------------------------------------------- data
@data_app.command("beir")
def data_beir(name: str = typer.Argument("scifact", help="scifact | nfcorpus | fiqa | arguana | ..."),
              split: str = "test",
              source: str = typer.Option("auto", help="auto (UKP, then Hugging Face on failure) | ukp | hf")):
    """Download a BEIR dataset into data/beir/<name>/ as corpus.jsonl + eval.jsonl (+ source.json)."""
    from hybridrag.eval.beir import download_beir

    try:
        corpus, ev = download_beir(name, get_settings().data_dir / "beir", split, log=console.print, source=source)
    except Exception as e:  # noqa: BLE001
        _fail(f"download failed: {e}")
    console.print(f"corpus: {corpus}\neval set: {ev}")


# ------------------------------------------------------------------ service
@app.command()
def serve(host: str = "127.0.0.1", port: int = 8100, reload: bool = False):
    """Start the HTTP API (docs at /docs)."""
    import uvicorn

    uvicorn.run("hybridrag.api.app:app", host=host, port=port, reload=reload)


@app.command()
def doctor():
    """Check configuration: LLM endpoints (gateway + fallback), vector store, reranker, indexes."""
    from hybridrag.ingest.index import list_indexes

    s = get_settings()
    ok = True
    console.print(f"LLM_BACKEND = {s.llm_backend}")
    if s.llm_backend == "openai":
        console.print(f"  primary : {s.llm_base_url}\n  fallback: {s.llm_fallback_base_url or '(none)'}")
        console.print(f"  models  : chat={s.chat_model}  embedding={s.embedding_model}  judge={s.effective_judge_model}")
    try:
        _, llm, store = _runtime(s)
        results = llm.ping()  # type: ignore[attr-defined]
        for key, r in results.items():
            mark = "[green]ok  [/green]" if r["ok"] else "[red]FAIL[/red]"
            console.print(f"  {mark} {key:<22} {r['url']}  {escape(r['detail'])}")
        for cap in ("embeddings", "chat"):
            caps = [v for k, v in results.items() if k.startswith(cap) or k == "offline"]
            if caps and not any(v["ok"] for v in caps):
                ok = False
                console.print(f"  [red]no working endpoint for {cap}[/red]")
        console.print(f"[green]ok[/green] vector store: {s.qdrant_url or 'embedded at ' + str(s.qdrant_path)} "
                      f"({len(list(store.collections()))} collections)")
    except Exception as e:  # noqa: BLE001
        ok = False
        console.print(f"[red]FAIL[/red] {e}")
    try:
        import sentence_transformers  # noqa: F401

        console.print(f"[green]ok[/green] reranker dependency installed (model: {s.reranker_model})")
    except ImportError:
        console.print('[yellow]--[/yellow] reranker not installed: "+rerank" variants need  pip install -e ".\\[rerank]"')
    console.print(f"indexes: {', '.join(list_indexes(s)) or '(none yet)'}")
    raise typer.Exit(0 if ok else 1)


@app.command()
def demo():
    """Zero-setup smoke test: run the whole pipeline on the bundled sample corpus with the
    offline backend (no network, no keys). Validates plumbing only - not retrieval quality."""
    import os
    import tempfile

    from hybridrag.eval.harness import ExperimentConfig, run_experiment
    from hybridrag.eval.report import render_console
    from hybridrag.llm.offline import OfflineLLM
    from hybridrag.vectorstore import VectorStore

    cfg_path = Path("experiments/sample_ladder.yaml")
    if not cfg_path.exists():
        _fail("run this from the project root (experiments/sample_ladder.yaml not found)")
    cfg = ExperimentConfig.from_yaml(cfg_path)
    cfg.name = "demo-offline"
    cfg.answers.enabled = True
    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(llm_backend="offline", data_dir=Path(tmp))
        result = run_experiment(cfg, settings=settings, llm=OfflineLLM(), store=VectorStore.in_memory(),
                                out_root=os.path.join(tmp, "results"), track=_track,
                                log=lambda s: console.print(f"[dim]{s}[/dim]"))
        result.out_dir = None
        render_console(result, console)
    console.print("\n[green]Pipeline works end to end.[/green] Next: configure .env and run "
                  "`rag doctor`, then follow the README quickstart for real numbers.")


if __name__ == "__main__":
    app()
