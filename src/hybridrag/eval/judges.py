"""LLM-judged answer-quality metrics.

  faithfulness   Decompose the answer into atomic claims, then check each claim against
                 the retrieved context. Score = supported claims / claims. Measures
                 hallucination *relative to what was retrieved* (not truth in the world).
  relevance      1-5 rubric for "does this answer the question that was asked",
                 rescaled to 0-1. An abstention scores 0 here by design - that is the
                 price side of the faithfulness/abstention trade-off.
  correctness    Against a gold answer, when the eval set has one: correct=1,
                 partial=0.5, incorrect=0.

These are model judgments, not ground truth. Mitigations built in: temperature 0, strict
rubrics, JSON outputs, fail-closed parsing (an unparseable verdict counts against the
system), and every judgment is written to answers.jsonl so a human can audit a sample.
See docs/EVALUATION.md for the known biases.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hybridrag.generate.generator import is_abstention
from hybridrag.generate.prompts import (
    CORRECTNESS_SYSTEM,
    DECOMPOSE_SYSTEM,
    FAITHFULNESS_SYSTEM,
    RELEVANCE_SYSTEM,
)
from hybridrag.llm.base import LLM


@dataclass
class Faithfulness:
    score: float | None  # None when the answer makes no claims (e.g. abstention)
    claims: list[str] = field(default_factory=list)
    supported: list[bool] = field(default_factory=list)


class AnswerJudge:
    def __init__(self, llm: LLM, model: str | None = None):
        self.llm = llm
        self.model = model

    def _json(self, system: str, user: str, meta: dict) -> dict:
        try:
            out = self.llm.chat_json(
                [{"role": "system", "content": system}, {"role": "user", "content": user}],
                model=self.model, temperature=0.0, meta=meta,
            )
            return out if isinstance(out, dict) else {}
        except ValueError:
            return {}  # unparseable judge output -> fail closed in the callers

    def faithfulness(self, answer: str, contexts: list[str]) -> Faithfulness:
        if is_abstention(answer) or not answer.strip():
            return Faithfulness(None)
        dec = self._json(DECOMPOSE_SYSTEM, f"Answer:\n{answer}", {"task": "decompose_claims", "answer": answer})
        claims = [str(c).strip() for c in dec.get("claims") or [] if str(c).strip()]
        if not claims:
            return Faithfulness(None)
        context = "\n\n".join(contexts)
        numbered = "\n".join(f"{i}. {c}" for i, c in enumerate(claims))
        res = self._json(
            FAITHFULNESS_SYSTEM,
            f"CONTEXT:\n{context}\n\nCLAIMS:\n{numbered}",
            {"task": "judge_faithfulness", "claims": claims, "context": context},
        )
        verdict: dict[int, bool] = {}
        for v in res.get("verdicts") or []:
            try:
                verdict[int(v["id"])] = bool(v["supported"])
            except (KeyError, TypeError, ValueError):
                continue
        supported = [verdict.get(i, False) for i in range(len(claims))]
        return Faithfulness(sum(supported) / len(claims), claims, supported)

    def relevance(self, question: str, answer: str) -> float:
        res = self._json(
            RELEVANCE_SYSTEM,
            f"QUESTION: {question}\n\nANSWER: {answer}",
            {"task": "judge_relevance", "question": question, "answer": answer},
        )
        try:
            score = min(5.0, max(1.0, float(res.get("score", 1))))
        except (TypeError, ValueError):
            score = 1.0
        return (score - 1.0) / 4.0

    def correctness(self, question: str, answer: str, gold: str) -> float:
        res = self._json(
            CORRECTNESS_SYSTEM,
            f"QUESTION: {question}\n\nREFERENCE: {gold}\n\nANSWER: {answer}",
            {"task": "judge_correctness", "question": question, "answer": answer, "gold": gold},
        )
        return {"correct": 1.0, "partial": 0.5}.get(str(res.get("verdict", "")).lower(), 0.0)
