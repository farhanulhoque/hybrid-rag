"""Central configuration. Everything is driven by environment variables / .env.

There is deliberately ONE place where "which LLM endpoint do we talk to" is decided,
so pointing the whole system at the LLM Gateway (or straight at a provider) is a
config change, never a code change.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- LLM access -------------------------------------------------------
    llm_backend: str = "openai"  # "openai" (any OpenAI-compatible endpoint) | "offline"
    llm_base_url: str = "http://localhost:8000/v1"  # the gateway
    llm_api_key: str = "sk-gateway-dev"
    llm_fallback_base_url: str = "http://localhost:11434/v1"  # direct provider if gateway is down
    llm_fallback_api_key: str = "ollama"
    embedding_base_url: str = ""  # optional override if embeddings live elsewhere
    embedding_api_key: str = ""
    chat_model: str = "llama3.1:8b"
    embedding_model: str = "nomic-embed-text"
    judge_model: str = ""  # defaults to chat_model
    embedding_query_prefix: str = "search_query: "
    embedding_doc_prefix: str = "search_document: "
    embedding_batch_size: int = 64
    llm_timeout_s: float = 120.0
    llm_max_retries: int = 2
    llm_cooldown_s: float = 30.0  # how long a failed endpoint is skipped before being retried

    # --- storage ----------------------------------------------------------
    data_dir: Path = Path("data")
    qdrant_url: str = ""  # empty -> embedded on-disk Qdrant under data_dir/qdrant

    # --- reranker ---------------------------------------------------------
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    reranker_device: str = ""
    reranker_batch_size: int = 32
    # Half precision on CUDA (ignored on CPU). fp32 does not use tensor cores: on an RTX 5070,
    # bge-reranker-v2-m3 over 50 candidates took ~470 ms in fp32 vs ~135 ms in fp16, with
    # identical top-10 rankings on the sample queries.
    reranker_fp16: bool = True

    # --- retrieval defaults ----------------------------------------------
    rrf_k: int = 60
    # Weight of the BM25 list in RRF (dense is 1.0). Below 1 trusts keywords less; see
    # docs/RESULTS_LOG.md for how the default was chosen.
    rrf_bm25_weight: float = 1.0
    fetch_k: int = 50  # candidates pulled from each first-stage retriever before fusion / rerank
    bm25_stemming: bool = True

    # Relevance gate for "+rerank" variants: answer "I don't know" without calling the model
    # when every reranked passage scores below this. 0 = off (the default, so evaluations are
    # unaffected). The app sets it in start.ps1/start.sh; see docs/RESULTS_LOG.md for the value.
    abstain_below: float = 0.0

    # --- serving ----------------------------------------------------------
    default_index: str = ""
    default_variant: str = "hybrid+rerank"

    @property
    def effective_judge_model(self) -> str:
        return self.judge_model or self.chat_model

    @property
    def indexes_dir(self) -> Path:
        return self.data_dir / "indexes"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def qdrant_path(self) -> Path:
        return self.data_dir / "qdrant"


@lru_cache
def get_settings() -> Settings:
    return Settings()
