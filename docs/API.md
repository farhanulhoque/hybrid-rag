# API and CLI reference

## HTTP API

Start with `rag serve` (default `127.0.0.1:8100`). The web UI is at `/`, interactive docs
at `/docs`, OpenAPI schema at `/openapi.json`.

The server keeps no conversation state. For a follow-up question, the client sends the
earlier turns in `history`; the server rewrites the question into a stand-alone one
(`generate/rewrite.py`), runs the pipeline on that, and returns it as
`standalone_question`.

### `GET /health`

Configuration summary and LLM traffic counters. `?deep=true` also pings every LLM
endpoint for both capabilities and sets `status` to `degraded` if none responds.

### `GET /indexes`

Manifests of all indexes (corpus, chunker, counts, embedding collections) and the list
of retrieval variants.

### `POST /retrieve`

Retrieval only.

| Field | Type | Default | |
|---|---|---|---|
| `question` | string | required | 1 to 2,000 characters |
| `k` | int | 5 | 1 to 50 |
| `variant` | string | `DEFAULT_VARIANT` | `dense`, `bm25`, `hybrid`, each optionally with `+rerank` |
| `index` | string | `DEFAULT_INDEX`, or the only index | |
| `history` | list | `[]` | Earlier turns, oldest first: `{"question", "answer"}`; at most 10. Non-empty: the question is rewritten before retrieval |

Returns `index`, `variant`, `latency_ms` and `results[]` with `rank`, `chunk_id`,
`doc_id`, `title`, `text`, `start`, `end`, `score`, `trace`.

`score` is the score of the last stage (cosine, BM25, RRF or reranker) and is not
comparable across variants. `trace` holds the per-stage ranks and scores.

### `POST /query`

Fields of `/retrieve`, plus:

| Field | Type | Default | |
|---|---|---|---|
| `verify` | bool | true | Check each cited sentence against its source |
| `enforce` | bool | false | Remove sentences that are not `supported`; implies verification |

Returns:

| Field | |
|---|---|
| `answer` | Text with inline `[n]` markers; `[n]` refers to `retrieved[n-1]` |
| `abstained` | True when the answer is the fixed "I don't know..." sentence |
| `citations[]` | For each marker used: `chunk_id`, `doc_id`, `title`, `start`, `end`, `text` |
| `verification` | Counts per verdict, `citation_precision`, `supported_rate` |
| `claims[]` | Per sentence: `markers`, `verdict` (`supported`, `partial`, `unsupported`, `uncited`), `reason` |
| `draft_answer` | The answer before enforcement, when enforcement changed it |
| `retrieved[]` | The chunks shown to the generator |
| `timings_ms` | `rewrite` (follow-ups only), `retrieve`, `rerank` (part of `retrieve`), `generate`, `verify`, `total` |
| `standalone_question` | The rewritten follow-up, when `history` changed the question; otherwise null |
| `llm_endpoint` | Which endpoint (`primary` or `fallback`) served the last embedding and chat call |

`/query` and `/query/stream` also take `check`: `"thorough"` (default; the judge model checks
citations) or `"fast"` (the generator model, already loaded: faster, less accurate).

### Collections

| Endpoint | Does |
|---|---|
| `POST /collections` | multipart: `files` (.md/.txt/.pdf, 25 MB each, 200 MB total), `name`, optional `add_to` (an uploaded collection). Returns a job (202) |
| `GET /jobs/{id}` | `status` (`queued`, `indexing`, `embedding`, `suggesting`, `ready`, `error`), `done`/`total` while embedding, `index` when ready |
| `PATCH /collections/{index}` | `{"display_name": "..."}`: rename any collection |
| `DELETE /collections/{index}` | delete an uploaded collection: files, index and vectors |

`GET /indexes` includes `display_name`, `examples` (suggested questions) and `uploaded`.
Names and examples live in `DATA_DIR/collections.json`; uploads in `DATA_DIR/uploads/`.

### `POST /query/stream`

Same request body as `/query`. Responds with server-sent events (`text/event-stream`):

| Event | Data |
|---|---|
| `retrieved` | `index`, `variant`, `standalone_question`, `retrieved[]`: sent as soon as retrieval ends |
| `token` | `text`: the next piece of the answer as it is generated |
| `done` | exactly the `/query` response, including verification |
| `error` | `status`, `detail`: a failure after the stream started (earlier failures are normal HTTP errors) |

The web UI uses it so sources appear in under a second and text a few seconds later, while
citation verification (the slow part) finishes. Evaluations use the non-streaming path;
`tests/test_e2e.py` checks that both produce the same answer, citations and verdicts.

### Errors

| Status | When |
|---|---|
| 400 | Unknown variant, ambiguous index |
| 404 | Unknown index, or no index built yet |
| 422 | Request validation |
| 503 | A `+rerank` variant was requested but the reranker is not installed |
| 502 | No LLM endpoint could serve the request (body lists the attempts) |

## CLI

```
rag demo                                   offline smoke test of the whole pipeline
rag doctor                                 check endpoints, vector store, reranker, indexes

rag ingest CORPUS [--chunker SPEC] [--name NAME] [--force]
rag indexes
rag query QUESTION [--index NAME] [--variant V] [-k N] [--no-verify] [--enforce] [--retrieve-only]

rag eval CONFIG.yaml [--out DIR] [--limit N] [--answers/--no-answers]

rag data beir NAME [--split test]
rag evalset build --index NAME --out FILE [--n 100] [--seed 0] [--min-words 40]
                  [--max-per-doc 2] [--paraphrase] [--pool-depth 0]
rag evalset review FILE [--n 30] [--seed 0]
rag evalset stats FILE

rag serve [--host 127.0.0.1] [--port 8100] [--reload]
```

Chunker specs: `fixed:SIZE:OVERLAP`, `sentence:MAX_WORDS:OVERLAP_SENTENCES`,
`structural:MAX_WORDS`. Sizes are in words.

## Experiment config

```yaml
name: my-experiment              # results/<name>/<timestamp>/
corpus: data/mycorpus            # directory or .jsonl
eval_set: data/mycorpus_eval.jsonl
chunkers: ["fixed:200:0", "structural:300"]    # or  chunker: "fixed:200:0"
variants: [dense, bm25, hybrid, hybrid+rerank]
baseline: dense                  # a variant (first chunker) or a full row label "fixed:200:0 / dense"
ks: [1, 3, 5, 10]
limit: null                      # score a seeded sample of N queries
reviewed_only: false             # only eval items with meta.status == accepted
bootstrap_samples: 2000
seed: 0
answers:
  enabled: false
  limit: 50                      # queries sampled for answer metrics
  top_k: 5                       # chunks given to the generator
  variants: []                   # default: the baseline's variant and the last variant
  verify: true
  enforce: true                  # adds "<variant> + enforce" rows
```

Rows are the product of `chunkers` and `variants`. With one chunker, row labels are the
variant names.

## Settings

All settings are environment variables (or `.env`). LLM settings are in
[GATEWAY.md](GATEWAY.md). The rest:

| Variable | Default | |
|---|---|---|
| `DATA_DIR` | `data` | Indexes, caches, embedded Qdrant |
| `QDRANT_URL` | empty | Empty = embedded; else the server URL |
| `RERANKER_MODEL` | `BAAI/bge-reranker-v2-m3` | Any sentence-transformers cross-encoder |
| `RERANKER_DEVICE` | auto | `cpu` or `cuda` |
| `RERANKER_BATCH_SIZE` | 32 | |
| `RRF_K` | 60 | RRF constant |
| `FETCH_K` | 50 | Candidates per first-stage retriever, and candidates reranked |
| `BM25_STEMMING` | true | |
| `DEFAULT_INDEX` | empty | Index used when a request names none |
| `DEFAULT_VARIANT` | `hybrid+rerank` | |
