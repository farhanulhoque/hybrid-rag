"""Follow-up questions: rewrite them into stand-alone questions before retrieval.

Retrieval sees one query, not a conversation: "what about StatefulSets?" retrieves noise.
The fix used here is query rewriting ("condense question"): an LLM resolves the follow-up
against the last few turns into a self-contained question, and the whole pipeline then
runs on that. The server keeps no conversation state; the client sends the turns.

The rewrite is a new way to fail (a wrong rewrite retrieves the wrong passages), so it is
returned to the caller and shown in the UI, and it is measured: scripts/eval_followups.py.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from hybridrag.generate.prompts import REWRITE_SYSTEM
from hybridrag.llm.base import LLM

MAX_TURNS = 3  # older turns rarely matter and cost prompt tokens
MAX_ANSWER_CHARS = 600
_MARKERS = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")


@dataclass
class Turn:
    question: str
    answer: str = ""


def format_history(history: list[Turn]) -> str:
    lines = []
    for t in history[-MAX_TURNS:]:
        lines.append(f"User: {t.question.strip()}")
        answer = _MARKERS.sub("", t.answer or "").strip()
        if answer:
            if len(answer) > MAX_ANSWER_CHARS:
                answer = answer[:MAX_ANSWER_CHARS].rsplit(" ", 1)[0] + " ..."
            lines.append(f"Assistant: {answer}")
    return "\n".join(lines)


def rewrite_followup(llm: LLM, question: str, history: list[Turn], model: str | None = None) -> str:
    """Stand-alone version of `question` given the conversation. Returns `question` itself when
    there is no history or the model's output is unusable (fail open: answer the literal question)."""
    if not history:
        return question
    messages = [
        {"role": "system", "content": REWRITE_SYSTEM},
        {"role": "user", "content": f"Conversation:\n{format_history(history)}\n\nFollow-up: {question.strip()}"},
    ]
    try:
        out = llm.chat_json(messages, model=model, temperature=0.0, max_tokens=120,
                            meta={"task": "rewrite_followup", "question": question,
                                  "history": [{"question": t.question, "answer": t.answer} for t in history]})
    except Exception:  # noqa: BLE001 - any failure: fall back to the literal question
        return question
    rewritten = str((out or {}).get("question", "") if isinstance(out, dict) else "").strip()
    if not rewritten or len(rewritten) > 3 * len(question) + 200:
        return question
    return rewritten
