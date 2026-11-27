from pathlib import Path

import pytest

from hybridrag.config import Settings
from hybridrag.ingest.index import ingest
from hybridrag.llm.offline import OfflineLLM
from hybridrag.vectorstore import VectorStore

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CORPUS = ROOT / "data" / "sample" / "corpus"
SAMPLE_EVAL = ROOT / "data" / "sample" / "eval.jsonl"


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(_env_file=None, llm_backend="offline", data_dir=tmp_path / "data")


@pytest.fixture
def llm() -> OfflineLLM:
    return OfflineLLM()


@pytest.fixture
def store() -> VectorStore:
    return VectorStore.in_memory()


@pytest.fixture
def sample_index(settings, llm, store):
    return ingest(SAMPLE_CORPUS, "fixed:120:0", settings=settings, llm=llm, store=store)
