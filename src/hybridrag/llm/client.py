"""OpenAI-compatible LLM client with endpoint failover.

This is the single door through which embeddings and generation leave the process.
`LLM_BASE_URL` normally points at the LLM Gateway; `LLM_FALLBACK_BASE_URL` points
straight at a provider so the RAG system keeps working when the gateway is not running.

It speaks the OpenAI wire protocol directly over httpx (POST /embeddings and
POST /chat/completions) instead of using an SDK: two endpoints do not justify a
dependency, and it keeps the failover logic explicit and testable.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx

from hybridrag.config import Settings
from hybridrag.llm.base import LLMError, Message, parse_json_loose
from hybridrag.llm.cache import EmbeddingCache

log = logging.getLogger(__name__)

# Statuses where trying again (or trying another endpoint) can help.
_RETRYABLE = {408, 409, 425, 429, 500, 502, 503, 504}
# Statuses that mean "this endpoint cannot serve this route/model at all": do not retry
# here, but do try the next endpoint (e.g. a gateway that does not proxy /embeddings).
_FAILOVER_ONLY = {401, 403, 404, 405, 501}


@dataclass
class Endpoint:
    name: str
    base_url: str
    api_key: str
    down_until: float = 0.0
    calls: int = 0
    failures: int = 0

    def available(self) -> bool:
        return time.monotonic() >= self.down_until


@dataclass
class _Stats:
    chat_calls: int = 0
    embed_calls: int = 0
    embed_texts: int = 0
    embed_cache_hits: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    failovers: int = 0
    last_endpoint: dict[str, str] = field(default_factory=dict)


class OpenAICompatLLM:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        cache: EmbeddingCache | None = None,
    ):
        self.s = settings
        self.chat_model = settings.chat_model
        self.embedding_model = settings.embedding_model
        self._http = httpx.Client(timeout=settings.llm_timeout_s, transport=transport)
        self._cache = cache

        primary = Endpoint("primary", settings.llm_base_url.rstrip("/"), settings.llm_api_key)
        chain = [primary]
        if settings.llm_fallback_base_url:
            chain.append(
                Endpoint(
                    "fallback",
                    settings.llm_fallback_base_url.rstrip("/"),
                    settings.llm_fallback_api_key or settings.llm_api_key,
                )
            )
        self._chat_endpoints = chain
        if settings.embedding_base_url:
            self._embed_endpoints = [
                Endpoint(
                    "embedding",
                    settings.embedding_base_url.rstrip("/"),
                    settings.embedding_api_key or settings.llm_api_key,
                )
            ]
        else:
            self._embed_endpoints = chain
        self._stats = _Stats()

    # ------------------------------------------------------------------ HTTP
    def _post(self, kind: str, endpoints: list[Endpoint], path: str, payload: dict) -> dict:
        """POST with per-endpoint retries, then failover down the chain.

        An endpoint that fails is put on a short cooldown so that we do not pay a
        connection timeout on every call while the gateway is down - a (very) small
        cousin of the gateway's own circuit breaker.
        """
        candidates = [e for e in endpoints if e.available()] or endpoints  # all down -> try anyway
        errors: list[str] = []
        for idx, ep in enumerate(candidates):
            for attempt in range(self.s.llm_max_retries + 1):
                ep.calls += 1
                try:
                    r = self._http.post(
                        f"{ep.base_url}{path}",
                        json=payload,
                        headers={"Authorization": f"Bearer {ep.api_key}"},
                    )
                except httpx.TransportError as e:  # connection refused, timeout, DNS...
                    errors.append(f"{ep.name} ({ep.base_url}): {type(e).__name__}: {e}")
                    break  # no point retrying a dead socket; go to next endpoint
                if r.status_code == 200:
                    ep.down_until = 0.0
                    self._stats.last_endpoint[kind] = ep.name
                    if idx > 0:
                        self._stats.failovers += 1
                    return r.json()
                body = r.text[:300]
                errors.append(f"{ep.name} ({ep.base_url}): HTTP {r.status_code}: {body}")
                if r.status_code in _RETRYABLE and attempt < self.s.llm_max_retries:
                    time.sleep(min(2.0**attempt, 8.0))
                    continue
                if r.status_code in _RETRYABLE or r.status_code in _FAILOVER_ONLY:
                    break
                # Any other 4xx is our fault (bad request); another endpoint will not fix it.
                raise LLMError(f"{kind} request rejected: {errors[-1]}")
            ep.failures += 1
            ep.down_until = time.monotonic() + self.s.llm_cooldown_s
            log.warning("LLM endpoint %s failed for %s; cooling down %.0fs", ep.name, kind, self.s.llm_cooldown_s)
        raise LLMError(f"All LLM endpoints failed for {kind}:\n  " + "\n  ".join(errors))

    # ------------------------------------------------------------ embeddings
    def _embed_raw(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        bs = self.s.embedding_batch_size
        for i in range(0, len(texts), bs):
            batch = texts[i : i + bs]
            data = self._post(
                "embeddings", self._embed_endpoints, "/embeddings", {"model": self.embedding_model, "input": batch}
            )
            self._stats.embed_calls += 1
            # The spec allows any order; `index` is authoritative.
            rows = sorted(data["data"], key=lambda d: d.get("index", 0))
            if len(rows) != len(batch):
                raise LLMError(f"Embedding endpoint returned {len(rows)} vectors for {len(batch)} inputs")
            out.extend(row["embedding"] for row in rows)
            self._stats.prompt_tokens += int((data.get("usage") or {}).get("prompt_tokens", 0) or 0)
        return out

    def _embed(self, texts: list[str]) -> list[list[float]]:
        self._stats.embed_texts += len(texts)
        if self._cache is None:
            return self._embed_raw(texts)
        keys = [EmbeddingCache.key(self.embedding_model, t) for t in texts]
        hit = self._cache.get_many(keys)
        self._stats.embed_cache_hits += sum(1 for k in keys if k in hit)
        missing: dict[str, str] = {k: t for k, t in zip(keys, texts) if k not in hit}
        if missing:
            mk = list(missing)
            vecs = self._embed_raw([missing[k] for k in mk])
            fresh = dict(zip(mk, vecs))
            self._cache.put_many(fresh)
            hit.update(fresh)
        return [hit[k] for k in keys]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        p = self.s.embedding_doc_prefix
        return self._embed([p + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._embed([self.s.embedding_query_prefix + text])[0]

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
        payload: dict[str, Any] = {
            "model": model or self.chat_model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            data = self._post("chat", self._chat_endpoints, "/chat/completions", payload)
        except LLMError as e:
            # Not every OpenAI-compatible server supports response_format; degrade gracefully.
            if json_mode and "rejected" in str(e):
                payload.pop("response_format", None)
                data = self._post("chat", self._chat_endpoints, "/chat/completions", payload)
            else:
                raise
        self._stats.chat_calls += 1
        usage = data.get("usage") or {}
        self._stats.prompt_tokens += int(usage.get("prompt_tokens", 0) or 0)
        self._stats.completion_tokens += int(usage.get("completion_tokens", 0) or 0)
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError(f"Malformed chat response: {str(data)[:300]}") from e

    def chat_stream(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        meta: dict[str, Any] | None = None,
    ) -> Iterator[str]:
        """Yield the reply as it is generated (OpenAI `stream: true`, server-sent events).

        Failover happens only before the first token: once text has reached the caller,
        switching endpoints would splice two different answers together, so a failure
        mid-stream raises instead.
        """
        payload: dict[str, Any] = {"model": model or self.chat_model, "messages": messages,
                                   "temperature": temperature, "stream": True}
        if max_tokens:
            payload["max_tokens"] = max_tokens
        endpoints = [e for e in self._chat_endpoints if e.available()] or self._chat_endpoints
        errors: list[str] = []
        for idx, ep in enumerate(endpoints):
            ep.calls += 1
            try:
                with self._http.stream("POST", f"{ep.base_url}/chat/completions", json=payload,
                                       headers={"Authorization": f"Bearer {ep.api_key}"}) as r:
                    if r.status_code != 200:
                        errors.append(f"{ep.name} ({ep.base_url}): HTTP {r.status_code}: {r.read()[:300]!r}")
                        ep.failures += 1
                        ep.down_until = time.monotonic() + self.s.llm_cooldown_s
                        continue
                    ep.down_until = 0.0
                    self._stats.last_endpoint["chat"] = ep.name
                    if idx > 0:
                        self._stats.failovers += 1
                    self._stats.chat_calls += 1
                    for line in r.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                        except ValueError:
                            continue
                        usage = chunk.get("usage") or {}
                        self._stats.prompt_tokens += int(usage.get("prompt_tokens", 0) or 0)
                        self._stats.completion_tokens += int(usage.get("completion_tokens", 0) or 0)
                        for choice in chunk.get("choices") or []:
                            delta = (choice.get("delta") or {}).get("content")
                            if delta:
                                yield delta
                    return
            except httpx.TransportError as e:
                errors.append(f"{ep.name} ({ep.base_url}): {type(e).__name__}: {e}")
                ep.failures += 1
                ep.down_until = time.monotonic() + self.s.llm_cooldown_s
                continue
        raise LLMError("All LLM endpoints failed for chat (stream):\n  " + "\n  ".join(errors))

    def chat_json(self, messages: list[Message], **kwargs: Any) -> Any:
        """Chat and parse the reply as JSON, with one corrective retry."""
        kwargs.setdefault("json_mode", True)
        reply = self.chat(messages, **kwargs)
        try:
            return parse_json_loose(reply)
        except ValueError:
            retry = messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": "That was not valid JSON. Reply again with ONLY the JSON object."},
            ]
            return parse_json_loose(self.chat(retry, **kwargs))

    # ----------------------------------------------------------------- misc
    def stats(self) -> dict[str, Any]:
        s = self._stats
        return {
            "backend": "openai-compatible",
            "chat_model": self.chat_model,
            "embedding_model": self.embedding_model,
            "chat_calls": s.chat_calls,
            "embed_calls": s.embed_calls,
            "embed_texts": s.embed_texts,
            "embed_cache_hits": s.embed_cache_hits,
            "prompt_tokens": s.prompt_tokens,
            "completion_tokens": s.completion_tokens,
            "failovers": s.failovers,
            "last_endpoint": dict(s.last_endpoint),
            "endpoints": [
                {"name": e.name, "base_url": e.base_url, "calls": e.calls, "failures": e.failures,
                 "available": e.available()}
                for e in {id(e): e for e in self._chat_endpoints + self._embed_endpoints}.values()
            ],
        }

    def ping(self) -> dict[str, Any]:
        """Check each endpoint for both capabilities. Used by `rag doctor` and /health?deep=true."""
        report: dict[str, Any] = {}
        for label, eps, path, payload in (
            ("embeddings", self._embed_endpoints, "/embeddings", {"model": self.embedding_model, "input": ["ping"]}),
            ("chat", self._chat_endpoints, "/chat/completions",
             {"model": self.chat_model, "messages": [{"role": "user", "content": "Reply with: ok"}], "max_tokens": 5}),
        ):
            for ep in eps:
                key = f"{label}@{ep.name}"
                try:
                    r = self._http.post(f"{ep.base_url}{path}", json=payload,
                                        headers={"Authorization": f"Bearer {ep.api_key}"}, timeout=30)
                    report[key] = {"ok": r.status_code == 200, "status": r.status_code, "url": ep.base_url,
                                   "detail": "" if r.status_code == 200 else r.text[:200]}
                except httpx.TransportError as e:
                    report[key] = {"ok": False, "status": None, "url": ep.base_url, "detail": f"{type(e).__name__}: {e}"}
        return report
