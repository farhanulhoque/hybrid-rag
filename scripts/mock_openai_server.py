"""A tiny OpenAI-compatible server for local development and failover drills.

It serves /v1/embeddings and /v1/chat/completions using the offline test double, so you
can exercise the real HTTP client, the embedding cache and the failover path without a
gateway, Ollama or an API key:

    python scripts/mock_openai_server.py --port 9001
    LLM_BACKEND=openai LLM_BASE_URL=http://localhost:9999/v1 \\
      LLM_FALLBACK_BASE_URL=http://localhost:9001/v1 rag doctor     # primary down -> fallback

Chat replies are canned ("mock reply"), so use it to test plumbing, not answer quality.
"""

import argparse

import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

from hybridrag.llm.offline import hash_embed

app = FastAPI(title="mock-openai")


class EmbReq(BaseModel):
    model: str
    input: list[str] | str


class ChatReq(BaseModel):
    model: str
    messages: list[dict]
    temperature: float | None = None
    max_tokens: int | None = None
    response_format: dict | None = None


@app.post("/v1/embeddings")
def embeddings(req: EmbReq):
    texts = [req.input] if isinstance(req.input, str) else req.input
    return {
        "object": "list",
        "model": req.model,
        "data": [{"object": "embedding", "index": i, "embedding": hash_embed(t)} for i, t in enumerate(texts)],
        "usage": {"prompt_tokens": sum(len(t.split()) for t in texts), "total_tokens": 0},
    }


@app.post("/v1/chat/completions")
def chat(req: ChatReq):
    content = '{"verdicts": [], "claims": [], "score": 3}' if req.response_format else "mock reply [1]."
    return {
        "id": "mock", "object": "chat.completion", "model": req.model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=9001)
    uvicorn.run(app, host="127.0.0.1", port=p.parse_args().port, log_level="warning")
