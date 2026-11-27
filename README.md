# hybridrag

A retrieval-augmented generation system built around one question: **can you prove your
retrieval is better than naive vector search?**

It answers questions over a document corpus with grounded, cited answers, using hybrid
retrieval (dense + BM25, fused with reciprocal rank fusion) and cross-encoder reranking.
Every design choice is a row in a results table: the evaluation harness scores each
retrieval variant on the same labeled queries, puts bootstrap confidence intervals on
every metric, and reports the lift over a vector-only baseline with a paired
significance test.

```
rag eval experiments/scifact_ladder.yaml

variant            ndcg@10                recall@10              mrr@10          p50 ms
dense (baseline)   0.xxx [0.xxx, 0.xxx]   ...
bm25               ...
hybrid             ...
hybrid+rerank      ...

Paired delta vs baseline 'dense'  (* = 95% CI excludes 0)
hybrid+rerank      +0.xxx [+0.xxx, +0.xxx] *
```

(The numbers are yours to produce: see [Results](#results). Nothing in this repository
reports a quality number that was not measured.)

## What is in here

| Capability | Where | Notes |
|---|---|---|
| Ingestion with four chunking strategies | `src/hybridrag/ingest/` | fixed, fixed+overlap, sentence, structural; all keep character offsets |
| Dense retrieval | `retrieval/dense.py` | Qdrant, embedded (no Docker) or server |
| BM25 retrieval | `retrieval/bm25.py` | `bm25s`, stemming on by default |
| Hybrid fusion | `retrieval/fusion.py` | reciprocal rank fusion |
| Reranking | `retrieval/rerank.py` | local cross-encoder, wraps any retriever |
| Cited answers | `generate/generator.py` | inline `[n]` citations resolved to chunk + character offsets |
| Citation verification | `generate/verify.py` | per-sentence entailment check; optional enforcement |
| Eval harness | `eval/` | recall/hit/MRR/nDCG, bootstrap CIs, paired deltas, LLM-judged answer metrics |
| Eval-set tooling | `eval/synth.py`, `eval/review.py`, `eval/beir.py` | BEIR download, synthetic generation, human review |
| One LLM client | `llm/client.py` | OpenAI-compatible, points at the LLM Gateway, fails over to a provider |
| HTTP API + CLI | `api/app.py`, `cli.py` | FastAPI on port 8100; `rag` command |

## Architecture

```mermaid
flowchart LR
    subgraph Ingest
        C[Corpus<br/>md / txt / pdf / jsonl] --> K[Chunker<br/>fixed · sentence · structural]
        K --> CH[(chunks.jsonl<br/>+ manifest)]
    end
    CH --> E[Embed]
    E --> Q[(Qdrant)]
    CH --> B[BM25 index<br/>in memory]

    subgraph Query
        U[Question] --> D[Dense retriever]
        U --> M[BM25 retriever]
        D --> F[RRF fusion]
        M --> F
        F --> R[Cross-encoder rerank]
        R --> G[Generator<br/>cited answer]
        G --> V[Citation verifier]
        V --> A[Answer + citations<br/>+ verdicts]
    end
    Q --> D
    B --> M

    subgraph LLM access
        L[LLMClient<br/>OpenAI-compatible] --> GW[LLM Gateway]
        L -. failover .-> P[Provider<br/>Ollama / OpenAI]
    end
    E --> L
    D --> L
    G --> L
    V --> L

    subgraph Evaluation
        ES[(Eval set<br/>questions + gold spans / qrels)] --> H[Harness]
        H --> T[Results table<br/>CIs + paired deltas]
    end
    H -. scores every variant .-> F
```

The key idea is that **every retrieval strategy has the same interface**
(`retrieve(query, k) -> ranked chunks`) and improvements are composition: fusion wraps
retrievers, reranking wraps a retriever. The harness therefore scores `dense`, `bm25`,
`hybrid` and `hybrid+rerank` with identical code. Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quickstart

Requires Python 3.10+.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

rag demo                             # whole pipeline, offline, ~5 seconds, no keys
pytest                               # 66 tests, offline
```

`rag demo` runs ingest → retrieve → generate → verify → eval on the bundled sample
corpus using a deterministic test double instead of a model. It proves the install
works. Its numbers mean nothing about quality.

### Connect real models

```bash
cp .env.example .env                 # then edit; three ready-made profiles inside
rag doctor                           # checks gateway, fallback, vector store, reranker
```

The default profile sends everything to the LLM Gateway at `http://localhost:8000/v1`
and falls back to Ollama at `http://localhost:11434/v1` when the gateway is not
running. For Ollama:

```bash
ollama pull nomic-embed-text
ollama pull llama3.1:8b
```

Any OpenAI-compatible endpoint works; see [docs/GATEWAY.md](docs/GATEWAY.md).

Install the reranker (pulls in PyTorch; install the CUDA build of torch first to use a GPU):

```bash
pip install -e ".[rerank]"
```

### Ask a question

```bash
rag ingest data/sample/corpus --chunker structural:150
rag query "What happens when a node cannot reach a majority of the cluster?"
rag query "TW-4012" --variant bm25 --retrieve-only        # inspect rankings and per-stage ranks
rag query "How do I recover data written after my last backup?" --enforce
```

### Get real numbers

```bash
rag data beir scifact                                     # 5,183 docs, 300 queries, human labels
rag eval experiments/scifact_ladder.yaml                  # the retrieval ladder
rag eval experiments/scifact_ladder.yaml --answers        # + LLM-judged answer metrics
```

Results land in `results/<experiment>/<timestamp>/` (`results.md`, `summary.json`,
`per_query.jsonl`, `answers.jsonl`) and `results/<experiment>/latest.md`.

### Serve the API

```bash
rag serve                            # http://localhost:8100/docs
curl -s localhost:8100/query -H 'content-type: application/json' \
  -d '{"question": "How long is the bootstrap token valid?", "variant": "hybrid+rerank", "verify": true}'
```

Response shape (abridged; values are illustrative):

```json
{
  "answer": "The bootstrap token expires 30 minutes after the server starts [1].",
  "citations": [{"marker": 1, "chunk_id": "installation::3", "doc_id": "installation", "start": 1107, "end": 1489, "text": "..."}],
  "verification": {"num_claims": 1, "supported": 1, "partial": 0, "unsupported": 0, "uncited": 0, "citation_precision": 1.0},
  "claims": [{"sentence": "...", "markers": [1], "verdict": "supported", "reason": "..."}],
  "retrieved": [{"rank": 1, "chunk_id": "installation::3", "score": 0.97, "trace": {"dense_rank": 2, "bm25_rank": 1, "rrf": 0.0325, "rerank": 0.97}}],
  "timings_ms": {"retrieve": 41.2, "generate": 612.0, "verify": 380.5, "total": 1033.7},
  "llm_endpoint": {"embeddings": "primary", "chat": "primary"}
}
```

`llm_endpoint` shows whether the gateway (`primary`) or the provider (`fallback`) served the call.

### Docker

```bash
docker compose up -d qdrant          # just Qdrant; set QDRANT_URL=http://localhost:6333 in .env
docker compose up -d --build         # Qdrant + API
```

## The build ladder

The project is meant to be read (and demoed) as a sequence of measured steps. Each step
is one retrieval variant or one config change, and each has a row in the table.

| Step | What changes | How to measure it |
|---|---|---|
| 1. Baseline | vector search only | `variants: [dense]` |
| 2. Lexical | BM25 alone | add `bm25`: where do embeddings lose to keywords? |
| 3. Fusion | RRF(dense, BM25) | add `hybrid`: expect recall to rise |
| 4. Reranking | cross-encoder on fused candidates | add `hybrid+rerank`: expect MRR / nDCG to rise |
| 5. Verification | drop sentences that fail citation checks | `--answers`: faithfulness vs relevance and abstention |
| 6. Chunking | four chunkers, same queries | `experiments/custom_template.yaml` |

The runbook with what to look for at each step is [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md).

## Results

Fill this in from `results/scifact-ladder/latest.md` after running the experiment on
your hardware and models. Record the embedding model, reranker and generator next to
the table; the numbers are only meaningful together with them.

| variant | nDCG@10 | Recall@10 | MRR@10 | Δ nDCG@10 vs dense | p50 latency |
|---|---|---|---|---|---|
| dense (baseline) | | | | n/a | |
| bm25 | | | | | |
| hybrid | | | | | |
| hybrid+rerank | | | | | |

Sanity anchor: the BEIR paper reports BM25 nDCG@10 of roughly 0.665 on SciFact and
0.236 on FiQA. Tokenization differs between implementations, so expect to land near
those values, not on them. A `bm25` row far away from them means something is wrong
with the setup, and is worth finding before trusting any other row.

## Documentation

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, interfaces, data flow, design decisions and their trade-offs, scaling path |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Exact metric definitions, relevance mapping, bootstrap method, judge metrics and their biases |
| [docs/EVAL_SET.md](docs/EVAL_SET.md) | Choosing a corpus, building and reviewing a labeled eval set |
| [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) | Step-by-step runbook for the ladder and the chunking sweep |
| [docs/GATEWAY.md](docs/GATEWAY.md) | The LLM-access layer, gateway integration, failover semantics |
| [docs/API.md](docs/API.md) | HTTP API and CLI reference |
| [docs/INTERVIEW_GUIDE.md](docs/INTERVIEW_GUIDE.md) | The questions this project invites, and how the code answers them |

## Project layout

```
src/hybridrag/
  config.py            settings (env / .env)
  core.py              Document, Chunk, ScoredChunk
  text.py              tokenization and sentence splitting helpers
  vectorstore.py       Qdrant wrapper (embedded or server)
  pipeline.py          retrieve -> generate -> verify -> enforce
  cli.py               the `rag` command
  llm/                 base.py (interface), client.py (gateway client + failover),
                       cache.py (embedding cache), offline.py (test double)
  ingest/              loaders.py, chunkers.py, index.py
  retrieval/           base.py, dense.py, bm25.py, fusion.py, rerank.py, factory.py
  generate/            prompts.py, generator.py, verify.py
  eval/                metrics.py, bootstrap.py, dataset.py, judges.py, harness.py,
                       report.py, beir.py, synth.py, review.py
  api/app.py           FastAPI application
experiments/           experiment configs (YAML)
data/sample/           fictional sample corpus + hand-written eval set
scripts/               build_sample_eval.py, mock_openai_server.py
tests/                 66 offline tests
docs/                  the documents listed above
```

## Verification status

What was run before this repository was handed over, and what was not:

| Area | Status |
|---|---|
| Unit and end-to-end tests (66) | Pass, offline backend, Python 3.13 |
| Metrics vs `trec_eval` | nDCG and recall agree with `pytrec_eval` on randomized rankings (`tests/test_metrics.py`) |
| CLI: `demo`, `doctor`, `ingest`, `indexes`, `query`, `eval` | Run end to end |
| Real HTTP client, failover, embedding cache, on-disk Qdrant | Run against a local mock OpenAI-compatible server with the primary endpoint down |
| API endpoints | Exercised through FastAPI's test client |
| Real embedding / chat models (gateway, Ollama, OpenAI) | **Not run.** No model endpoint was reachable from the build environment |
| Cross-encoder reranker (`sentence-transformers`) | **Not run.** Code path tested with a stand-in scorer only |
| `rag data beir ...` download | **Not run.** The download host was not reachable from the build environment |
| Docker image and compose file | **Not built** |
| Qdrant server mode | **Not run** (embedded mode was) |

Start with `rag doctor`; it reports exactly which endpoint fails and why.

## Limitations

- The sentence splitter is a regular expression. It mis-splits abbreviations followed by
  a capital letter ("e.g. Foo"). It is adequate for chunking; swap in a proper segmenter
  if your corpus is full of them.
- Embedded Qdrant does exact search and locks its directory to one process. Use the
  server (`docker compose up -d qdrant`) to run the API and an eval at the same time,
  or for corpora beyond roughly 100k chunks.
- BM25 lives in process memory and is rebuilt at startup. That is fine for hundreds of
  thousands of chunks, not for tens of millions.
- LLM-judged metrics (faithfulness, relevance, correctness, citation verdicts) are model
  judgments. Audit a sample by hand from `answers.jsonl` before quoting them.
- Reported retrieval latency includes the query-embedding call, which is served from the
  local cache on repeated runs. Compare latencies within a run, and use a first run for
  absolute numbers.
- No authentication, rate limiting or request caching on the API. Those belong to the
  gateway in front of the models and to whatever fronts this service.
