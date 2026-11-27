# LLM access and the gateway

Every embedding and every chat completion leaves the process through one class,
`OpenAICompatLLM` in `src/hybridrag/llm/client.py`. Nothing else in the codebase knows a
URL, a key or a provider. Pointing the system at the LLM Gateway, at Ollama or at a
hosted provider is configuration only.

## Wire protocol

Two calls, in the OpenAI format:

```
POST {base_url}/embeddings          {"model": "...", "input": ["...", "..."]}
POST {base_url}/chat/completions    {"model": "...", "messages": [...], "temperature": 0, "max_tokens": N,
                                     "response_format": {"type": "json_object"}}   # judges only
```

with `Authorization: Bearer {api_key}`. Streaming is not used. `base_url` includes the
`/v1` suffix.

What the gateway must support for full coverage: both routes, non-streaming. If it does
not proxy embeddings yet, see "Embeddings elsewhere" below.

## Configuration

| Variable | Meaning | Default |
|---|---|---|
| `LLM_BACKEND` | `openai` (any compatible endpoint) or `offline` (test double) | `openai` |
| `LLM_BASE_URL`, `LLM_API_KEY` | Primary endpoint: the gateway | `http://localhost:8000/v1` |
| `LLM_FALLBACK_BASE_URL`, `LLM_FALLBACK_API_KEY` | Used when the primary fails; empty disables | `http://localhost:11434/v1` |
| `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY` | Send embeddings to a different endpoint | unset |
| `CHAT_MODEL`, `EMBEDDING_MODEL`, `JUDGE_MODEL` | Model names as the endpoint knows them | `llama3.1:8b`, `nomic-embed-text`, chat model |
| `EMBEDDING_QUERY_PREFIX`, `EMBEDDING_DOC_PREFIX` | Task prefixes some embedding models expect | `search_query: `, `search_document: ` |
| `LLM_TIMEOUT_S`, `LLM_MAX_RETRIES`, `LLM_COOLDOWN_S` | Per-request timeout, retries per endpoint, cooldown | 120, 2, 30 |

The gateway's port is an assumption (8000). Set `LLM_BASE_URL` to wherever it listens.
The RAG API itself listens on 8100 to stay out of its way.

### Profiles

Through the gateway, falling back to Ollama (default):

```
LLM_BASE_URL=http://localhost:8000/v1
LLM_FALLBACK_BASE_URL=http://localhost:11434/v1
```

Straight to Ollama:

```
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_FALLBACK_BASE_URL=
```

Straight to a hosted OpenAI-compatible provider:

```
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-...
CHAT_MODEL=gpt-4o-mini
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_QUERY_PREFIX=
EMBEDDING_DOC_PREFIX=
LLM_FALLBACK_BASE_URL=
```

Model names change often; use whatever your endpoint lists.

### Embedding prefixes

Some embedding models are trained with a task prefix on every input
(`nomic-embed-text` uses `search_query: ` and `search_document: `; E5 models use
`query: ` and `passage: `). Others, including OpenAI's, use none. The wrong setting
does not raise an error; it lowers dense retrieval quality. Check the model card, and
when in doubt run the ladder both ways and keep the better `dense` row.

## Failover semantics

For each request the client walks the endpoint chain (primary, then fallback):

| Outcome at an endpoint | Action |
|---|---|
| 200 | Return. Record which endpoint served it. |
| Connection error or timeout | Mark the endpoint down; try the next one |
| 408, 409, 425, 429, 5xx | Retry on the same endpoint with backoff (`LLM_MAX_RETRIES`), then try the next one |
| 401, 403, 404, 405, 501 | No retry; try the next endpoint (covers a missing route or key) |
| Any other 4xx | Raise immediately: the request is wrong, another endpoint will not fix it |

An endpoint that failed is skipped for `LLM_COOLDOWN_S` seconds so that a stopped
gateway does not add a connection timeout to every call. After the cooldown it is tried
again, so the system returns to the gateway on its own. If every endpoint is cooling
down, they are tried anyway. When all fail, `LLMError` lists every attempt.

This is deliberately minimal. Circuit breaking, rate limiting, caching, cost accounting
and provider routing are the gateway's job; the client only needs to survive the
gateway's absence.

Observability from this side: `GET /health` returns call counts, token counts, failover
count and the last endpoint used per call type; `/query` responses include
`llm_endpoint`; each eval report ends with a traffic summary.

## Two things to get right

**Use the same embedding model on both endpoints.** Vectors from different models are
not comparable. If the fallback serves a different model under the same name, an index
built during a failover is silently corrupted. Collections are keyed by
`EMBEDDING_MODEL`, which protects you when the name changes, not when the name lies.

**Mind the generator's context window.** Five chunks of 300 to 400 words plus the
prompt is roughly 2,500 to 3,500 tokens. Some local servers default to a smaller
context and truncate silently, which looks like the model ignoring sources. With
Ollama, raise the context length (a `num_ctx` parameter in a Modelfile, or the server's
context-length setting) and confirm with a query whose answer is in the last source.

**Use `127.0.0.1`, not `localhost`, on Windows.** Windows resolves `localhost` to IPv6
`::1` first; Ollama (and many local servers) listen on IPv4 only, so every *new*
connection waits ~2 s before falling back (measured: 2,047 ms vs 8 ms). httpx drops idle
keep-alive connections after ~5 s, so a served API pays it again after any pause, and it
lands in the reported retrieval latency. `.env.example` uses `127.0.0.1` for this reason.

## Embeddings elsewhere

If the gateway handles chat only:

```
EMBEDDING_BASE_URL=http://localhost:11434/v1
EMBEDDING_API_KEY=ollama
```

Without this, a 404 from the gateway on `/embeddings` triggers failover to the fallback
for embeddings, which also works but costs one failed request per cooldown window.

## Caching

`data/cache/embeddings.sqlite` maps `sha256(model, text)` to a vector. Re-ingesting a
corpus or re-running an eval only embeds new text. It is independent of any cache in the
gateway and works when the gateway is bypassed. Delete the file to force fresh
embeddings. Chat completions are not cached here; the gateway's exact and semantic
caches are the place for that, and with temperature 0 they will make repeated eval runs
much cheaper.

## Testing without any model

```bash
python scripts/mock_openai_server.py --port 9001
LLM_BASE_URL=http://localhost:9999/v1 LLM_FALLBACK_BASE_URL=http://localhost:9001/v1 rag doctor
```

The primary is down, the mock answers as the fallback, and `doctor` shows both facts.
`tests/test_llm_client.py` covers the same behaviour with a mock transport.
