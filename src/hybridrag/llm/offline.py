"""Offline LLM backend: a deterministic test double. NOT a model.

Purpose: let the entire system (ingest -> retrieve -> generate -> verify -> eval) run
with no network, no API key and no GPU, so that
  * `rag demo` works the minute you clone the repo,
  * the test-suite exercises real code paths end to end, and
  * CI never depends on a provider being up.

Embeddings are feature-hashed bag-of-words vectors (so "dense" retrieval is really a
second lexical retriever), and chat replies are produced by simple lexical heuristics.
Numbers produced with this backend validate the plumbing only. Never report them as
retrieval-quality results.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from typing import Any

from hybridrag.llm.base import Message
from hybridrag.text import containment, content_tokens, normalize_ws, sentences

DIM = 384
ABSTAIN = "I don't know based on the provided sources."


def _hash(token: str) -> tuple[int, float]:
    h = int.from_bytes(hashlib.md5(token.encode()).digest()[:8], "little")
    return h % DIM, 1.0 if (h >> 63) & 1 else -1.0


def hash_embed(text: str) -> list[float]:
    vec = [0.0] * DIM
    for tok, tf in Counter(content_tokens(text)).items():
        idx, sign = _hash(tok)
        vec[idx] += sign * (1.0 + math.log(tf))
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class OfflineLLM:
    embedding_model = f"offline-hash-{DIM}"
    chat_model = "offline-heuristic"

    def __init__(self) -> None:
        self._chat_calls = 0
        self._embed_texts = 0

    # ------------------------------------------------------------ embeddings
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self._embed_texts += len(texts)
        return [hash_embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        self._embed_texts += 1
        return hash_embed(text)

    # ------------------------------------------------------------------ chat
    def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        json_mode: bool = False,
        meta: dict[str, Any] | None = None,
    ) -> str:
        self._chat_calls += 1
        meta = meta or {}
        handler = getattr(self, f"_task_{meta.get('task', '')}", None)
        if handler is None:
            return "{}" if json_mode else "offline backend: no handler for this prompt"
        out = handler(meta)
        return out if isinstance(out, str) else json.dumps(out)

    def chat_json(self, messages: list[Message], **kwargs: Any) -> Any:
        kwargs["json_mode"] = True
        return json.loads(self.chat(messages, **kwargs))

    def chat_stream(self, messages: list[Message], **kwargs: Any):
        """The same reply as chat(), delivered a few words at a time (tests the streaming path)."""
        text = self.chat(messages, **kwargs)
        words = text.split(" ")
        for i in range(0, len(words), 3):
            yield " ".join(words[i:i + 3]) + (" " if i + 3 < len(words) else "")

    def stats(self) -> dict[str, Any]:
        return {
            "backend": "offline",
            "chat_model": self.chat_model,
            "embedding_model": self.embedding_model,
            "chat_calls": self._chat_calls,
            "embed_texts": self._embed_texts,
        }

    def ping(self) -> dict[str, Any]:
        return {"offline": {"ok": True, "status": 200, "url": "in-process", "detail": ""}}

    # --------------------------------------------------------- task handlers
    @staticmethod
    def _task_generate(meta: dict) -> str:
        """Extractive 'answer': the best-matching sentence from each of the top sources."""
        q = meta["question"]
        picked: list[tuple[float, str]] = []
        for n, ctx in enumerate(meta["contexts"][:3], start=1):
            best = max(sentences(ctx) or [ctx], key=lambda s: containment(q, s))
            score = containment(q, best)
            if score >= 0.34:
                picked.append((score, f"{normalize_ws(best).rstrip('.')} [{n}]."))
        if not picked:
            return ABSTAIN
        return " ".join(s for _, s in picked[:2])

    @staticmethod
    def _task_verify_citations(meta: dict) -> dict:
        verdicts = []
        for c in meta["claims"]:
            score = containment(c["text"], " ".join(c["sources"]))
            verdict = "supported" if score >= 0.8 else "partial" if score >= 0.5 else "unsupported"
            verdicts.append({"id": c["id"], "verdict": verdict, "reason": f"lexical containment {score:.2f}"})
        return {"verdicts": verdicts}

    @staticmethod
    def _task_decompose_claims(meta: dict) -> dict:
        import re

        text = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", "", meta["answer"])
        return {"claims": [normalize_ws(s) for s in sentences(text) if len(content_tokens(s)) >= 2]}

    @staticmethod
    def _task_judge_faithfulness(meta: dict) -> dict:
        ctx = meta["context"]
        return {"verdicts": [{"id": i, "supported": containment(c, ctx) >= 0.8} for i, c in enumerate(meta["claims"])]}

    @staticmethod
    def _task_judge_relevance(meta: dict) -> dict:
        if meta["answer"].strip().startswith(ABSTAIN[:12]):
            return {"score": 1, "reason": "abstained"}
        score = containment(meta["question"], meta["answer"])
        return {"score": 1 + round(4 * min(1.0, score / 0.6)), "reason": f"lexical containment {score:.2f}"}

    @staticmethod
    def _task_judge_correctness(meta: dict) -> dict:
        score = containment(meta["gold"], meta["answer"])
        verdict = "correct" if score >= 0.7 else "partial" if score >= 0.35 else "incorrect"
        return {"verdict": verdict, "reason": f"lexical containment {score:.2f}"}

    @staticmethod
    def _task_synth_question(meta: dict) -> dict:
        sents = [s for s in sentences(meta["chunk_text"]) if len(content_tokens(s)) >= 5]
        if not sents:
            return {"skip": True}
        # Deterministic pick: the sentence with the most distinct content tokens.
        ev = max(sents, key=lambda s: len(set(content_tokens(s))))
        terms = sorted(set(content_tokens(ev)), key=lambda t: (-len(t), t))[:3]
        topic = f" in {meta['title']}" if meta.get("title") else ""
        return {
            "question": f"What is stated about {', '.join(terms)}{topic}?",
            "answer": normalize_ws(ev),
            "evidence": ev,
        }

    @staticmethod
    def _task_suggest_question(meta: dict) -> dict:
        words = content_tokens(meta["chunk_text"])[:3]
        return {"question": f"What does the documentation say about {' '.join(words)}?"}

    @staticmethod
    def _task_rewrite_followup(meta: dict) -> dict:
        # Deterministic stand-in: attach the previous question so retrieval sees the topic.
        return {"question": f"{meta['question']} ({meta['history'][-1]['question']})"}

    @staticmethod
    def _task_paraphrase(meta: dict) -> dict:
        return {"question": meta["question"]}

    @staticmethod
    def _task_pool_judge(meta: dict) -> dict:
        return {"answers": containment(meta["gold"], meta["passage"]) >= 0.9}
