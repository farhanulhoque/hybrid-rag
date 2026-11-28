"""HTTP API.

    GET  /                  the web UI (static page in api/static/index.html)
    GET  /health            liveness + configuration summary (?deep=true also pings the LLM endpoints)
    GET  /indexes           available indexes and how they were built
    POST /retrieve          retrieval only, with per-stage ranking provenance
    POST /query             retrieve -> generate -> verify: a grounded, cited answer

Run:  rag serve     (or: uvicorn hybridrag.api.app:app --port 8100)
UI:   http://127.0.0.1:8100/        API docs: http://127.0.0.1:8100/docs
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from hybridrag import __version__
from hybridrag.api.collections import Collections, UploadError, load_registry, rename
from hybridrag.config import Settings, get_settings
from hybridrag.generate.generator import Generator
from hybridrag.generate.rewrite import Turn, rewrite_followup
from hybridrag.generate.verify import CitationVerifier
from hybridrag.ingest.index import collection_name, list_indexes, load_index, resolve_index_name
from hybridrag.llm.base import LLM, LLMError
from hybridrag.llm.factory import build_llm
from hybridrag.pipeline import RAGPipeline
from hybridrag.retrieval.factory import VARIANTS, RetrievalStack
from hybridrag.retrieval.rerank import RerankerUnavailable
from hybridrag.vectorstore import VectorStore


class TurnIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field("", max_length=8000)


class RetrieveRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[TurnIn] = Field(default_factory=list, max_length=10, description=(
        "Earlier turns of this conversation, oldest first. When present, the question is rewritten "
        "into a stand-alone question before retrieval. The server keeps no conversation state."))
    k: int = Field(5, ge=1, le=50)
    variant: str | None = Field(None, description=f"One of: {', '.join(VARIANTS)}. Default: DEFAULT_VARIANT.")
    index: str | None = Field(None, description="Index name. Default: DEFAULT_INDEX, or the only index.")


class QueryRequest(RetrieveRequest):
    verify: bool = Field(True, description="Check every cited sentence against the chunk it cites.")
    enforce: bool = Field(False, description="Drop sentences that fail verification from the answer.")
    check: str = Field("thorough", pattern="^(thorough|fast)$", description=(
        "Which model checks citations: 'thorough' = the judge model (JUDGE_MODEL), 'fast' = the "
        "generator model, already loaded, so no model swap. See docs/RESULTS_LOG.md for agreement."))


class RenameRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)


class ChunkOut(BaseModel):
    rank: int
    chunk_id: str
    doc_id: str
    title: str
    text: str
    start: int
    end: int
    score: float
    trace: dict[str, float]


class CitationOut(BaseModel):
    marker: int
    chunk_id: str
    doc_id: str
    title: str
    start: int
    end: int
    text: str


class ClaimOut(BaseModel):
    sentence: str
    markers: list[int]
    verdict: str
    reason: str


class RetrieveResponse(BaseModel):
    index: str
    variant: str
    results: list[ChunkOut]
    latency_ms: float
    standalone_question: str | None = Field(None, description="The rewritten follow-up, when history changed it.")


class QueryResponse(BaseModel):
    index: str
    variant: str
    answer: str
    abstained: bool
    citations: list[CitationOut]
    verification: dict[str, Any] | None = None
    claims: list[ClaimOut] | None = None
    draft_answer: str | None = Field(None, description="Pre-enforcement answer, when enforcement changed it.")
    retrieved: list[ChunkOut]
    timings_ms: dict[str, float]
    llm_endpoint: dict[str, str] = Field(default_factory=dict, description="Which endpoint served each call type.")
    standalone_question: str | None = Field(None, description="The rewritten follow-up, when history changed it.")
    abstain_reason: str | None = Field(None, description=(
        "Why the answer is 'I don't know': 'low_relevance' (no passage passed ABSTAIN_BELOW; the model "
        "was not called) or 'model' (the model declined). Null when it answered."))


class AppState:
    """Process-wide singletons. Built once at startup; retrieval stacks are built lazily
    per index (BM25 index + reranker model are the expensive parts)."""

    def __init__(self, settings: Settings, llm: LLM, store: VectorStore):
        self.settings = settings
        self.llm = llm
        self.store = store
        self.generator = Generator(llm)
        self.verifier = CitationVerifier(llm, settings.effective_judge_model if settings.llm_backend != "offline" else None)
        self.verifier_fast = CitationVerifier(llm, settings.chat_model if settings.llm_backend != "offline" else None)
        self._stacks: dict[str, RetrievalStack] = {}
        self.collections = Collections(settings, llm, store, on_change=self.forget)

    def forget(self, index_name: str) -> None:
        """Drop the cached retrieval stack (chunks, BM25) of an index that was rebuilt or deleted."""
        self._stacks.pop(index_name, None)

    def stack(self, index_name: str | None) -> RetrievalStack:
        name = resolve_index_name(self.settings, index_name)
        if name not in self._stacks:
            self._stacks[name] = RetrievalStack(load_index(self.settings, name), self.settings, self.llm, self.store)
        return self._stacks[name]


def _turns(history: list[TurnIn]) -> list[Turn]:
    return [Turn(t.question, t.answer) for t in history]


def _chunks_out(results) -> list[ChunkOut]:
    return [
        ChunkOut(rank=i, chunk_id=r.chunk.id, doc_id=r.chunk.doc_id, title=r.chunk.title, text=r.chunk.text,
                 start=r.chunk.start, end=r.chunk.end, score=r.score, trace=r.trace)
        for i, r in enumerate(results, start=1)
    ]


def create_app(settings: Settings | None = None, llm: LLM | None = None, store: VectorStore | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="hybridrag", version=__version__,
                  description="Hybrid retrieval + reranking + citation-verified answers.")
    state: dict[str, AppState] = {}

    def get_state() -> AppState:
        # Lazy so that importing the module (e.g. for OpenAPI generation) has no side effects.
        if "s" not in state:
            state["s"] = AppState(settings, llm or build_llm(settings), store or VectorStore.from_settings(settings))
        return state["s"]

    @app.exception_handler(LLMError)
    async def _llm_error(_: Request, exc: LLMError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"error": "llm_unavailable", "detail": str(exc)})

    @app.exception_handler(RerankerUnavailable)
    async def _no_reranker(_: Request, exc: RerankerUnavailable) -> JSONResponse:
        # 503, not 500: the request is valid, this deployment lacks the component.
        return JSONResponse(status_code=503, content={"error": "reranker_unavailable", "detail": str(exc)})

    @app.exception_handler(FileNotFoundError)
    async def _not_found(_: Request, exc: FileNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": "not_found", "detail": str(exc)})

    @app.exception_handler(UploadError)
    async def _upload_error(_: Request, exc: UploadError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"error": "upload", "detail": str(exc)})

    @app.exception_handler(ValueError)
    async def _bad_request(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"error": "bad_request", "detail": str(exc)})

    ui_page = Path(__file__).parent / "static" / "index.html"

    @app.get("/", include_in_schema=False)
    def ui() -> HTMLResponse:
        # Read per request so edits show up on reload; the page is ~40 KB.
        return HTMLResponse(ui_page.read_text(encoding="utf-8"))

    @app.get("/health")
    def health(deep: bool = False) -> dict[str, Any]:
        st = get_state()
        out: dict[str, Any] = {
            "status": "ok",
            "version": __version__,
            "llm_backend": settings.llm_backend,
            "llm_base_url": settings.llm_base_url if settings.llm_backend == "openai" else None,
            "llm_fallback_base_url": settings.llm_fallback_base_url or None,
            "chat_model": st.llm.chat_model,
            "embedding_model": st.llm.embedding_model,
            "vector_store": settings.qdrant_url or f"embedded:{settings.qdrant_path}",
            "indexes": list_indexes(settings),
            "default_index": settings.default_index or None,
            "default_variant": settings.default_variant,
            "abstain_below": settings.abstain_below,
            "llm_stats": st.llm.stats(),
        }
        if deep:
            ping = st.llm.ping()  # type: ignore[attr-defined]
            out["llm_endpoints"] = ping
            if not any(v["ok"] for v in ping.values()):
                out["status"] = "degraded"
        return out

    @app.get("/indexes")
    def indexes() -> dict[str, Any]:
        st = get_state()
        registry = load_registry(settings)
        out = []
        for n in list_indexes(settings):
            m = load_index(settings, n).manifest
            # Usable only if this vector store holds its vectors (e.g. built in embedded mode,
            # served from the Qdrant server). `rag sync` loads them.
            coll = collection_name(n, st.llm.embedding_model)
            meta = registry.get(n, {})
            out.append({**m, "available": st.store.count(coll) == m["num_chunks"],
                        "display_name": meta.get("display_name"), "examples": meta.get("examples", []),
                        "uploaded": bool(meta.get("uploaded"))})
        return {"indexes": out, "variants": list(VARIANTS)}

    @app.post("/collections", status_code=202)
    async def add_collection(files: list[UploadFile] = File(...), name: str = Form(""),
                             add_to: str | None = Form(None)) -> dict[str, Any]:
        """Upload .md/.txt/.pdf files as a new collection (or into one created here) and index
        them in the background. Poll GET /jobs/{id} for progress."""
        data = [(f.filename or "document", await f.read()) for f in files]
        return get_state().collections.start(name, data, add_to=add_to or None).view()

    @app.get("/jobs/{job_id}")
    def job(job_id: str) -> dict[str, Any]:
        j = get_state().collections.jobs.get(job_id)
        if j is None:
            raise HTTPException(404, "unknown job")
        return j.view()

    @app.patch("/collections/{index_name}")
    def rename_collection(index_name: str, req: RenameRequest) -> dict[str, Any]:
        rename(settings, index_name, req.display_name)
        return {"index": index_name, "display_name": load_registry(settings)[index_name]["display_name"]}

    @app.delete("/collections/{index_name}", status_code=204)
    def delete_collection(index_name: str) -> None:
        get_state().collections.delete(index_name)

    @app.post("/retrieve", response_model=RetrieveResponse)
    def retrieve(req: RetrieveRequest) -> RetrieveResponse:
        import time

        st = get_state()
        stack = st.stack(req.index)
        retriever = stack.get(req.variant or settings.default_variant)
        question = req.question
        if req.history:
            question = rewrite_followup(st.llm, req.question, _turns(req.history), model=st.generator.model)
        t0 = time.perf_counter()
        results = retriever.retrieve(question, req.k)
        return RetrieveResponse(index=stack.index.name, variant=retriever.name, results=_chunks_out(results),
                                latency_ms=(time.perf_counter() - t0) * 1000,
                                standalone_question=question if question != req.question else None)

    def _response(st: AppState, stack: RetrievalStack, res) -> QueryResponse:
        a = res.answer
        if res.verification is None:
            summary, claims = None, None
        else:
            summary = res.verification.summary()
            claims = [ClaimOut(sentence=c.sentence, markers=c.markers, verdict=c.verdict, reason=c.reason)
                      for c in res.verification.claims]
        return QueryResponse(
            index=stack.index.name, variant=res.variant, answer=a.text, abstained=a.abstained,
            citations=[CitationOut(**vars(c)) for c in a.citations],
            verification=summary, claims=claims,
            draft_answer=res.draft.text if res.draft else None,
            retrieved=_chunks_out(res.retrieved), timings_ms={k: round(v, 1) for k, v in res.timings_ms.items()},
            llm_endpoint=st.llm.stats().get("last_endpoint", {}),
            standalone_question=res.standalone_question,
            abstain_reason=res.abstain_reason,
        )

    def _pipeline(req: QueryRequest) -> tuple[AppState, RetrievalStack, RAGPipeline]:
        st = get_state()
        stack = st.stack(req.index)
        verifier = st.verifier_fast if getattr(req, "check", "thorough") == "fast" else st.verifier
        return st, stack, RAGPipeline(stack.get(req.variant or settings.default_variant), st.generator, verifier,
                                      abstain_below=settings.abstain_below)

    @app.post("/query", response_model=QueryResponse)
    def query(req: QueryRequest) -> QueryResponse:
        st, stack, pipe = _pipeline(req)
        res = pipe.run(req.question, k=req.k, verify=req.verify, enforce_citations=req.enforce,
                       history=_turns(req.history))
        return _response(st, stack, res)

    @app.post("/query/stream")
    def query_stream(req: QueryRequest) -> StreamingResponse:
        """Server-sent events: `retrieved` (passages, as soon as retrieval ends), `token` (answer
        text as it is generated), then `done` with exactly the /query response. Errors after the
        stream has started arrive as an `error` event."""
        st, stack, pipe = _pipeline(req)  # unknown index / variant fail here, as a normal HTTP error

        def sse(event: str, data: Any) -> str:
            return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

        def events():
            try:
                for kind, payload in pipe.run_stream(req.question, k=req.k, verify=req.verify,
                                                     enforce_citations=req.enforce, history=_turns(req.history)):
                    if kind == "retrieved":
                        standalone, chunks = payload
                        yield sse("retrieved", {
                            "index": stack.index.name, "variant": pipe.retriever.name,
                            "standalone_question": standalone if standalone != req.question else None,
                            "retrieved": [c.model_dump() for c in _chunks_out(chunks)]})
                    elif kind == "token":
                        yield sse("token", {"text": payload})
                    else:
                        yield sse("done", _response(st, stack, payload).model_dump())
            except Exception as e:  # noqa: BLE001 - the HTTP status is already sent; report in-band
                status = 502 if isinstance(e, LLMError) else 503 if isinstance(e, RerankerUnavailable) else 500
                yield sse("error", {"status": status, "detail": str(e)})

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return app


app = create_app()
