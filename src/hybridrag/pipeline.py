"""The end-to-end query path: retrieve -> generate -> (verify) -> (enforce)."""

from __future__ import annotations

import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from hybridrag.core import ScoredChunk
from hybridrag.generate.generator import CitedAnswer, Generator, build_cited_answer
from hybridrag.generate.prompts import ABSTAIN
from hybridrag.generate.rewrite import Turn, rewrite_followup
from hybridrag.generate.verify import CitationVerifier, Verification, enforce
from hybridrag.retrieval.base import Retriever


@dataclass
class RAGResult:
    question: str
    variant: str
    answer: CitedAnswer  # final answer (after enforcement, if enabled)
    retrieved: list[ScoredChunk]
    verification: Verification | None = None
    draft: CitedAnswer | None = None  # pre-enforcement answer, when enforcement changed it
    timings_ms: dict[str, float] = field(default_factory=dict)
    standalone_question: str | None = None  # the rewritten follow-up, when history changed it
    # Why the answer is "I don't know": "low_relevance" (gate: no passage scored high enough,
    # the model was not called) or "model" (the model declined). None when it answered.
    abstain_reason: str | None = None


class RAGPipeline:
    def __init__(self, retriever: Retriever, generator: Generator, verifier: CitationVerifier | None = None,
                 abstain_below: float = 0.0):
        self.retriever = retriever
        self.generator = generator
        self.verifier = verifier
        # Relevance gate: if every reranked passage scores below this, answer "I don't know"
        # without calling the model. 0 disables it. Only applies to "+rerank" variants (the
        # cross-encoder score is comparable across queries; RRF and cosine scores are not).
        self.abstain_below = abstain_below

    def _gated(self, retrieved: list[ScoredChunk]) -> bool:
        scores = [r.trace.get("rerank") for r in retrieved]
        return (self.abstain_below > 0 and bool(scores) and all(x is not None for x in scores)
                and max(scores) < self.abstain_below)

    def _retrieve(self, question: str, k: int, history: list[Turn] | None, t: dict[str, float]):
        if history:
            t0 = time.perf_counter()
            question = rewrite_followup(self.generator.llm, question, history, model=self.generator.model)
            t["rewrite"] = (time.perf_counter() - t0) * 1000
        t0 = time.perf_counter()
        retrieved = self.retriever.retrieve(question, k)
        t["retrieve"] = (time.perf_counter() - t0) * 1000
        # "rerank" is a component of "retrieve", not an extra stage.
        rerank_ms = getattr(self.retriever, "last_rerank_ms", None)
        if rerank_ms is not None:
            t["rerank"] = rerank_ms
        return question, retrieved

    def _finish(self, asked: str, question: str, answer: CitedAnswer, retrieved: list[ScoredChunk],
                t: dict[str, float], verify: bool, enforce_citations: bool, gated: bool = False) -> RAGResult:
        verification, draft = None, None
        if (verify or enforce_citations) and self.verifier is not None:
            t0 = time.perf_counter()
            verification = self.verifier.verify(answer)
            t["verify"] = (time.perf_counter() - t0) * 1000
            if enforce_citations:
                final = enforce(answer, verification)
                if final.text != answer.text:
                    draft, answer = answer, final
        t["total"] = t.get("rewrite", 0.0) + t["retrieve"] + t["generate"] + t.get("verify", 0.0)
        reason = "low_relevance" if gated else "model" if answer.abstained else None
        return RAGResult(asked, self.retriever.name, answer, retrieved, verification, draft, t,
                         standalone_question=question if question != asked else None, abstain_reason=reason)

    def run(self, question: str, k: int = 5, verify: bool = False, enforce_citations: bool = False,
            history: list[Turn] | None = None) -> RAGResult:
        t: dict[str, float] = {}
        standalone, retrieved = self._retrieve(question, k, history, t)
        if self._gated(retrieved):
            t["generate"] = 0.0
            answer = CitedAnswer(standalone, ABSTAIN, [], [r.chunk for r in retrieved], abstained=True)
            return self._finish(question, standalone, answer, retrieved, t, verify, enforce_citations, gated=True)
        t0 = time.perf_counter()
        answer = self.generator.answer(standalone, [r.chunk for r in retrieved])
        t["generate"] = (time.perf_counter() - t0) * 1000
        return self._finish(question, standalone, answer, retrieved, t, verify, enforce_citations)

    def run_stream(self, question: str, k: int = 5, verify: bool = False, enforce_citations: bool = False,
                   history: list[Turn] | None = None) -> Iterator[tuple[str, Any]]:
        """Same pipeline as run(), as events: ("retrieved", (standalone, chunks)), then
        ("token", text) while the answer is generated, then ("done", RAGResult). Evaluations
        use run(); this exists so a UI can show sources and text before verification ends."""
        t: dict[str, float] = {}
        standalone, retrieved = self._retrieve(question, k, history, t)
        yield "retrieved", (standalone, retrieved)
        contexts = [r.chunk for r in retrieved]
        if self._gated(retrieved):
            t["generate"] = 0.0
            yield "token", ABSTAIN
            answer = CitedAnswer(standalone, ABSTAIN, [], contexts, abstained=True)
            yield "done", self._finish(question, standalone, answer, retrieved, t, verify, enforce_citations, gated=True)
            return
        t0 = time.perf_counter()
        parts: list[str] = []
        for delta in self.generator.stream(standalone, contexts):
            parts.append(delta)
            yield "token", delta
        answer = build_cited_answer(standalone, "".join(parts).strip(), contexts)
        t["generate"] = (time.perf_counter() - t0) * 1000
        yield "done", self._finish(question, standalone, answer, retrieved, t, verify, enforce_citations)
