from __future__ import annotations

from functools import lru_cache

from hybridrag.config import Settings, get_settings
from hybridrag.llm.base import LLM
from hybridrag.llm.cache import EmbeddingCache


def build_llm(settings: Settings) -> LLM:
    if settings.llm_backend == "offline":
        from hybridrag.llm.offline import OfflineLLM

        return OfflineLLM()
    if settings.llm_backend == "openai":
        from hybridrag.llm.client import OpenAICompatLLM

        return OpenAICompatLLM(settings, cache=EmbeddingCache(settings.cache_dir / "embeddings.sqlite"))
    raise ValueError(f"Unknown LLM_BACKEND={settings.llm_backend!r} (expected 'openai' or 'offline')")


@lru_cache
def get_llm() -> LLM:
    return build_llm(get_settings())
