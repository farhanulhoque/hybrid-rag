import json

import httpx
import pytest

from hybridrag.config import Settings
from hybridrag.llm.base import LLMError, parse_json_loose
from hybridrag.llm.cache import EmbeddingCache
from hybridrag.llm.client import OpenAICompatLLM

GATEWAY, PROVIDER = "http://gateway.test/v1", "http://provider.test/v1"


def make(handler, tmp_path=None, **overrides) -> OpenAICompatLLM:
    s = Settings(_env_file=None, llm_base_url=GATEWAY, llm_fallback_base_url=PROVIDER, llm_max_retries=1,
                 embedding_query_prefix="q: ", embedding_doc_prefix="d: ", embedding_batch_size=2, **overrides)
    cache = EmbeddingCache(tmp_path / "emb.sqlite") if tmp_path else None
    llm = OpenAICompatLLM(s, transport=httpx.MockTransport(handler), cache=cache)
    return llm


def chat_ok(content="hello"):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                     "usage": {"prompt_tokens": 3, "completion_tokens": 1}})


def embed_ok(request: httpx.Request) -> httpx.Response:
    inputs = json.loads(request.content)["input"]
    # reversed on purpose: the client must order by `index`
    data = [{"index": i, "embedding": [float(len(t)), float(i)]} for i, t in enumerate(inputs)][::-1]
    return httpx.Response(200, json={"data": data, "usage": {"prompt_tokens": len(inputs)}})


def test_uses_gateway_when_it_is_up():
    seen = []

    def handler(req):
        seen.append(str(req.url))
        assert req.headers["authorization"].startswith("Bearer ")
        return chat_ok()

    llm = make(handler)
    assert llm.chat([{"role": "user", "content": "hi"}]) == "hello"
    assert seen == [f"{GATEWAY}/chat/completions"]
    assert llm.stats()["last_endpoint"]["chat"] == "primary" and llm.stats()["failovers"] == 0


def test_fails_over_when_gateway_is_down_and_skips_it_during_cooldown():
    seen = []

    def handler(req):
        seen.append(req.url.host)
        if req.url.host == "gateway.test":
            raise httpx.ConnectError("connection refused")
        return chat_ok("from provider")

    llm = make(handler)
    assert llm.chat([{"role": "user", "content": "hi"}]) == "from provider"
    assert seen == ["gateway.test", "provider.test"]
    assert llm.stats()["last_endpoint"]["chat"] == "fallback"
    llm.chat([{"role": "user", "content": "again"}])
    assert seen == ["gateway.test", "provider.test", "provider.test"]  # gateway cooling down: not retried


def test_retries_5xx_then_fails_over(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    seen = []

    def handler(req):
        seen.append(req.url.host)
        return httpx.Response(503, text="overloaded") if req.url.host == "gateway.test" else chat_ok()

    assert make(handler).chat([{"role": "user", "content": "hi"}]) == "hello"
    assert seen == ["gateway.test", "gateway.test", "provider.test"]


def test_gateway_without_embeddings_route_falls_through_to_provider():
    def handler(req):
        if req.url.host == "gateway.test":
            return httpx.Response(404, text="not found")
        return embed_ok(req)

    assert make(handler).embed_query("abc") == [6.0, 0.0]  # len("q: abc") == 6


def test_bad_request_is_not_retried_elsewhere():
    seen = []

    def handler(req):
        seen.append(req.url.host)
        return httpx.Response(400, text="bad model")

    with pytest.raises(LLMError, match="rejected"):
        make(handler).chat([{"role": "user", "content": "hi"}])
    assert seen == ["gateway.test"]


def test_all_endpoints_down_reports_every_attempt():
    def handler(req):
        raise httpx.ConnectError("refused")

    with pytest.raises(LLMError) as e:
        make(handler).chat([{"role": "user", "content": "hi"}])
    assert "primary" in str(e.value) and "fallback" in str(e.value)


def test_embeddings_batched_ordered_prefixed_and_cached(tmp_path):
    calls = []

    def handler(req):
        calls.append(json.loads(req.content)["input"])
        return embed_ok(req)

    llm = make(handler, tmp_path)
    vecs = llm.embed_documents(["a", "bbb", "cc"])
    assert calls == [["d: a", "d: bbb"], ["d: cc"]]  # batch size 2, document prefix applied
    assert [v[0] for v in vecs] == [4.0, 6.0, 5.0]  # order preserved despite reversed response
    llm.embed_documents(["a", "bbb", "cc", "dddd"])
    assert calls[-1] == ["d: dddd"] and len(calls) == 3  # only the new text hits the network
    assert llm.stats()["embed_cache_hits"] == 3


def test_separate_embedding_endpoint():
    def handler(req):
        assert req.url.host == "embed.test"
        return embed_ok(req)

    assert make(handler, embedding_base_url="http://embed.test/v1").embed_query("x")


def test_json_mode_degrades_when_server_rejects_response_format():
    def handler(req):
        if "response_format" in json.loads(req.content):
            return httpx.Response(400, text="response_format unsupported")
        return chat_ok('```json\n{"ok": true}\n```')

    assert make(handler).chat_json([{"role": "user", "content": "hi"}]) == {"ok": True}


def test_chat_json_retries_once_on_garbage():
    replies = iter(["sorry, here you go", '{"score": 4}'])
    llm = make(lambda req: chat_ok(next(replies)))
    assert llm.chat_json([{"role": "user", "content": "hi"}]) == {"score": 4}


@pytest.mark.parametrize("text,expected", [
    ('{"a": 1}', {"a": 1}),
    ('```json\n{"a": 1}\n```', {"a": 1}),
    ('Sure! Here is the JSON: {"a": {"b": "}"}} hope that helps', {"a": {"b": "}"}}),
    ("[1, 2]", [1, 2]),
])
def test_parse_json_loose(text, expected):
    assert parse_json_loose(text) == expected


def test_parse_json_loose_raises():
    with pytest.raises(ValueError):
        parse_json_loose("no json here")
