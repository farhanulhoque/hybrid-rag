"""The LLM-access interface every other module depends on.

Nothing outside `hybridrag.llm` knows whether calls go to the gateway, straight to a
provider, or to the offline test double.
"""

from __future__ import annotations

import json
import re
from typing import Any, Protocol

Message = dict[str, str]


class LLMError(RuntimeError):
    pass


class LLM(Protocol):
    embedding_model: str
    chat_model: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...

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
        """`meta` is ignored by real backends. The offline backend uses it to know which
        task a prompt belongs to so it can return a deterministic, well-formed reply."""
        ...

    def chat_json(self, messages: list[Message], **kwargs: Any) -> Any: ...

    def stats(self) -> dict[str, Any]: ...


_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def parse_json_loose(text: str) -> Any:
    """Parse JSON from a model reply, tolerating code fences and surrounding prose.

    Small/local models routinely wrap JSON in ``` fences or add a sentence before it, so a
    strict json.loads would make every judge flaky.
    """
    cleaned = _FENCE_RE.sub("", text.strip()).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    # Fall back to the first balanced {...} or [...] block.
    for opener, closer in (("{", "}"), ("[", "]")):
        start = cleaned.find(opener)
        if start == -1:
            continue
        depth, in_str, esc = 0, False, False
        for i in range(start, len(cleaned)):
            ch = cleaned[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == opener:
                depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(cleaned[start : i + 1])
                    except json.JSONDecodeError:
                        break
    raise ValueError(f"Could not parse JSON from model output: {text[:200]!r}")
