# Architecture

## Goals and non-goals

Goals, in priority order:

1. **Measurability.** Any retrieval or chunking change can be scored against the current
   best on the same queries, with uncertainty attached.
2. **Transparency.** Every stage is plain Python you can read in one sitting. A result
   carries a trace of how it got its rank.
3. **One door to the models.** Embeddings and generation go through a single
   OpenAI-compatible client so the LLM Gateway can sit in front of all of it.
4. **Runs on a laptop.** No mandatory infrastructure; Docker is optional.

Non-goals: multi-tenant serving, incremental index updates, tens of millions of
documents, agentic or multi-hop retrieval. The section "Scaling path" says what would
change for each.

## Components

```
                 ┌────────────────────────── ingest ──────────────────────────┐
 corpus ──load──▶ Document ──Chunker──▶ Chunk[] ──▶ chunks.jsonl + manifest.json
                                           │
                                           ├─ embed (LLM client) ─▶ Qdrant collection
                                           └─ (at load time) ─────▶ BM25 index, in memory

                 ┌────────────────────────── query ───────────────────────────┐
 question ─▶ Retriever ─▶ ScoredChunk[] ─▶ Generator ─▶ CitedAnswer ─▶ CitationVerifier
             (composed)                                                  │
                                                         enforce() ◀─────┘
```

| Module | Responsibility |
|---|---|
| `core.py` | `Document`, `Chunk` (with `start`/`end` offsets into the document), `ScoredChunk` (with a `trace`) |
| `ingest/loaders.py` | Directory of `.md`/`.txt`/`.pdf`, or BEIR-style `.jsonl` |
| `ingest/chunkers.py` | Four strategies behind one `split(doc) -> list[Chunk]` interface, selected by a spec string |
| `ingest/index.py` | Builds and loads an index; idempotent; one Qdrant collection per embedding model |
| `vectorstore.py` | Qdrant wrapper; embedded or server mode |
| `retrieval/*` | `DenseRetriever`, `BM25Retriever`, `FusionRetriever`, `RerankedRetriever`, and a factory |
| `generate/generator.py` | Prompt with numbered sources; resolves `[n]` markers to chunks |
| `generate/verify.py` | Sentence-level citation check and `enforce()` |
| `pipeline.py` | The query path, with per-stage timings |
| `llm/*` | The `LLM` interface, the gateway-backed client, the embedding cache, the offline double |
| `eval/*` | Metrics, bootstrap, relevance mapping, judges, experiment runner, reports, eval-set tooling |
| `api/app.py`, `cli.py` | Two thin front ends over the same objects |

## The retrieval interface

```python
class Retriever(Protocol):
    name: str
    def retrieve(self, query: str, k: int) -> list[ScoredChunk]: ...
```

Four implementations:

```python
DenseRetriever(index, llm, store)                    # embed query, cosine search in Qdrant
BM25Retriever(index, stemming=True)                  # bm25s over the same chunks
FusionRetriever([dense, bm25], k_rrf=60, fetch_k=50) # RRF over the two rankings
RerankedRetriever(base, reranker, fetch_k=50)        # rescore base's top fetch_k
```

Variants are assembled by name in `retrieval/factory.py`:

| Variant | Composition |
|---|---|
| `dense` | `DenseRetriever` |
| `bm25` | `BM25Retriever` |
| `hybrid` | `FusionRetriever([dense, bm25])` |
| `dense+rerank`, `bm25+rerank`, `hybrid+rerank` | `RerankedRetriever(<base>)` |

Because fusion and reranking are wrappers, the harness needs no special cases, and
ablations such as `dense+rerank` (how much of the gain is the reranker alone?) cost
nothing to add.

Each `ScoredChunk.trace` accumulates provenance as it passes through stages, for example
`{"dense_rank": 4, "bm25_rank": 1, "rrf": 0.0320, "pre_rerank_rank": 2, "rerank": 0.98}`.
The API returns it and `rag query --retrieve-only` prints it.

## Data model on disk

```
data/
  indexes/<index>/chunks.jsonl     one chunk per line: id, doc_id, text, start, end, title, meta
  indexes/<index>/manifest.json    corpus, chunker spec, counts, embedding collections, timings
  qdrant/                          embedded Qdrant storage (when QDRANT_URL is empty)
  cache/embeddings.sqlite          (model, text) -> vector
results/<experiment>/<timestamp>/  summary.json, results.md, per_query.jsonl, answers.jsonl
```

An index name is `<corpus>__<chunker>`, for example `scifact__fixed-400-0`. Its vectors
live in the collection `<index>__<embedding-model>`, so one set of chunks can carry
vectors from several embedding models and you can compare them without re-chunking.

`chunks.jsonl` is the single source of truth for what the chunks are. Qdrant stores only
vectors plus `chunk_id`/`doc_id`; BM25 is rebuilt from the file at load time.

## Design decisions

**No orchestration framework.** The pipeline is about 300 lines of retrieval code. A
framework would hide the parts the project exists to measure, and add version churn. The
cost is writing the plumbing; the benefit is that every stage can be explained and
changed.

**Qdrant, embedded by default.** The embedded mode needs no service and uses the same
client API as the server, so moving to a container is a one-line config change. Chroma
would also work at this scale; Qdrant was chosen for the server path (HNSW, filtering,
quantization) being the same code. Trade-off: embedded mode is single-process and exact
search only.

**`bm25s` instead of Elasticsearch/OpenSearch.** A search cluster is real operational
weight for one feature. An in-process BM25 keeps lexical retrieval inspectable and fast
to rebuild. Trade-off: the index is in memory and not incrementally updatable.

**Fusion in application code.** Qdrant can fuse dense and sparse results server-side.
Doing RRF here keeps the two rankings observable (the trace) and lets BM25 be measured on
its own. Trade-off: two retrieval calls instead of one.

**Rank fusion rather than score fusion.** Cosine similarities and BM25 scores are on
unrelated scales; a weighted sum needs normalization and a tuned weight, which needs
training data. RRF uses ranks only and has one insensitive constant.

**Local cross-encoder.** Free to run, no data leaves the machine, and its latency is
visible in the table. The `Reranker` protocol is one method, so an API reranker is a
small adapter.

**httpx instead of an SDK.** Two endpoints (`/embeddings`, `/chat/completions`) do not
need a dependency, and the failover logic is easier to test against a mock transport.

**Chunk offsets everywhere.** They make citations point at exact source locations and,
more importantly, make relevance labels independent of chunking (see
[EVALUATION.md](EVALUATION.md)).

**Offline backend.** A deterministic stand-in for the models lets the full pipeline run
in tests and in `rag demo`. It is selected by `LLM_BACKEND=offline` and labels its own
output as not being a quality measurement.

## Citation verification

Generation with citations makes an answer look grounded; verification checks it.

1. The answer is split into sentences. Markers written after the period
   (`Fact. [1]`) are moved inside the sentence first.
2. Each factual sentence is paired with the text of the sources it cites. Sentences with
   no valid citation are marked `uncited` without calling the model.
3. One LLM call judges all cited sentences of the answer: `supported`, `partial` or
   `unsupported`, each against only its own cited sources.
4. Anything the judge fails to return a verdict for stays `unsupported` (fail closed).
5. Optionally `enforce()` rebuilds the answer from supported sentences only, or abstains.

Cost: one extra chat call per query. The trade-off of enforcement (fewer unsupported
sentences, more abstentions and shorter answers) is measured by the answer-quality table.

## Failure modes

| Failure | Behaviour |
|---|---|
| Gateway down | Client fails over to `LLM_FALLBACK_BASE_URL`; the gateway is skipped for `LLM_COOLDOWN_S` seconds, then retried |
| All endpoints down | `LLMError` listing every attempt; API returns 502 |
| Gateway has no `/embeddings` route | 404 triggers failover for embeddings only; or set `EMBEDDING_BASE_URL` |
| Model returns malformed JSON | Tolerant parser, one corrective retry, then the judgment counts against the system |
| Model cites a source that was not provided | Recorded in `invalid_markers`; the sentence is `uncited` |
| Embedding model changed after indexing | `DenseRetriever` refuses to start and says to re-ingest |
| Index name reused with a different corpus or chunker | `ingest` refuses; use `--name` or `--force` |
| Query with no lexical match | BM25 returns nothing; fusion proceeds with the dense list |

## Scaling path

| Pressure | Change |
|---|---|
| More than ~100k chunks | Qdrant server mode (HNSW); consider scalar quantization |
| More than a few million chunks | Move BM25 to Qdrant sparse vectors or OpenSearch behind the same `Retriever` interface |
| Concurrent serving | Qdrant server; async endpoints; batch the reranker across requests |
| Reranker latency | Smaller model, fewer candidates (`FETCH_K`), GPU, or ONNX/quantized weights |
| Frequent corpus updates | Per-document upserts keyed by content hash; incremental lexical index |
| Multi-hop questions | Query decomposition as another `Retriever` wrapper, evaluated the same way |
| Access control | Payload filters in Qdrant plus a filter on the BM25 side |
