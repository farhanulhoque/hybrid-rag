"""The end-to-end query path: retrieve -> generate -> (verify) -> (enforce)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from hybridrag.core import ScoredChunk
from hybridrag.generate.generator import CitedAnswer, Generator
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


class RAGPipeline:
    def __init__(self, retriever: Retriever, generator: Generator, verifier: CitationVerifier | None = None):
        self.retriever = retriever
        self.generator = generator
        self.verifier = verifier

    def run(self, question: str, k: int = 5, verify: bool = False, enforce_citations: bool = False,
            history: list[Turn] | None = None) -> RAGResult:
        t: dict[str, float] = {}
        asked = question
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

        t0 = time.perf_counter()
        answer = self.generator.answer(question, [r.chunk for r in retrieved])
        t["generate"] = (time.perf_counter() - t0) * 1000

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
        return RAGResult(asked, self.retriever.name, answer, retrieved, verification, draft, t,
                         standalone_question=question if question != asked else None)
