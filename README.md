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
rag eval experiments/scifact_ladder.yaml          # BEIR SciFact, 300 human-labeled queries

variant            ndcg@10                recall@10              mrr@10                 p50 ms
dense (baseline)   0.701 [0.659, 0.742]   0.843 [0.802, 0.882]   0.664 [0.617, 0.710]    12.4
bm25               0.685 [0.640, 0.729]   0.815 [0.769, 0.858]   0.649 [0.600, 0.695]     0.1
hybrid             0.732 [0.688, 0.772]   0.857 [0.816, 0.895]   0.700 [0.652, 0.745]    12.3
hybrid+rerank      0.746 [0.702, 0.786]   0.858 [0.819, 0.895]   0.716 [0.668, 0.760]   328.0

Paired delta vs baseline 'dense'  (* = 95% CI excludes 0)
hybrid+rerank      ndcg@10 +0.045 [+0.014, +0.075] *    (FiQA, second domain: +0.051 [+0.036, +0.067] *)
```

![The web UI: an answer whose sentences are underlined by citation verdict, the checker's reason for one sentence, and the sources it cites](docs/img/ui-answer-light.png)

Every number in this README was measured; models, hardware and run directories are in
[Results](#results) and the full experiment record is [docs/RESULTS_LOG.md](docs/RESULTS_LOG.md).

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
pytest                               # 82 tests, offline
```

`rag demo` runs ingest → retrieve → generate → verify → eval on the bundled sample
corpus using a deterministic test double instead of a model. It proves the install
works. Its numbers mean nothing about quality.

### Connect real models

```bash
cp .env.example .env                 # then edit; three ready-made profiles inside
rag doctor                           # checks gateway, fallback, vector store, reranker
```

The default profile sends everything to the LLM Gateway at `http://127.0.0.1:8000/v1`
and falls back to Ollama at `http://127.0.0.1:11434/v1` when the gateway is not
running. (`127.0.0.1`, not `localhost`: on Windows `localhost` costs ~2 s per new
connection; see [docs/GATEWAY.md](docs/GATEWAY.md).) For Ollama:

```bash
ollama pull nomic-embed-text
ollama pull llama3.1:8b
ollama pull qwen2.5:14b                                               # judge: a different model family
ollama create llama3.1:8b-8k -f ollama/llama3.1-8b-8k.Modelfile      # 8k context: the default
ollama create qwen2.5:14b-8k -f ollama/qwen2.5-14b-8k.Modelfile      # 4k silently truncates prompts
```

and set `CHAT_MODEL=llama3.1:8b-8k`, `JUDGE_MODEL=qwen2.5:14b-8k` in `.env`. Any
OpenAI-compatible endpoint works; see [docs/GATEWAY.md](docs/GATEWAY.md).

Install the reranker (pulls in PyTorch). For a GPU, install a CUDA build of torch first;
RTX 50-series (Blackwell) cards need CUDA 12.8 or newer:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cu128
pip install -e ".[rerank]"                 # runs in fp16 on CUDA (RERANKER_FP16)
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
                                                          # (falls back to the pinned Hugging Face
                                                          #  copy if the UKP host is down: .[beir])
rag eval experiments/scifact_ladder.yaml                  # the retrieval ladder
rag eval experiments/scifact_ladder.yaml --answers        # + LLM-judged answer metrics
```

Results land in `results/<experiment>/<timestamp>/` (`results.md`, `summary.json`,
`per_query.jsonl`, `answers.jsonl`) and `results/<experiment>/latest.md`. They are
committed. `scripts/compare_rows.py` runs the paired bootstrap between any two rows or
runs; `scripts/audit_sample.py` draws a judge-audit sheet from `answers.jsonl`.

### Use the web UI

```powershell
.\start.ps1                          # Windows: Qdrant + sync indexes + API/UI, opens the browser
./start.sh                           # macOS / Linux
```

On Windows, `powershell -ExecutionPolicy Bypass -File scripts\make_shortcut.ps1` puts a
**hybridrag** shortcut (with icon) on the desktop and in the Start menu: double-click to
start everything and open the browser. It starts Ollama and Docker Desktop if they are not
running; double-clicking again while it runs just opens the browser.

`start` brings up the Qdrant server, runs `rag sync` (loads every built index into it,
embedding from the local cache), and serves the app at http://127.0.0.1:8100/ with the
Kubernetes docs as the default corpus (`-Index` / `INDEX=` to change). Plain `rag serve`
also works, against whatever `.env` configures.

One page, served by the API itself (`src/hybridrag/api/static/index.html`; no build step).
A conversation: questions stack as turns, with the question box docked at the bottom.

- **Verified answers**: every sentence is underlined by its citation verdict (solid =
  supported, dashed = partial, wavy = unsupported, dotted = uncited). Hover or tap one for
  the checker's verdict and reason; the passages it cites light up with shared words marked.
- **Sources** beside each answer: the cited passages first, the rest under "Also read", each
  with its document and why it ranked (vector rank, keyword rank, reranker relevance).
- **How this answer was made** (collapsed under each answer): the steps taken, where the
  time went, and a chart of each passage's rank in vector search, keyword search, after
  fusion and after reranking, so fusion and the reranker are visible on every question.
- **Streaming**: sources appear as soon as retrieval ends, the answer is written out as it
  is generated, and the verdicts arrive when checking finishes (`POST /query/stream`).
- **Follow-ups**: rewritten into a stand-alone question before retrieval ("Searched for
  ..."). The server stores nothing; the browser sends the earlier turns.
- **History**: conversations are kept in this browser only; reopening one restores every
  turn without calling the model.
- **Add documents** from the collection menu or settings: drop .md, .txt or .pdf files, and
  they are indexed in the background with a progress bar; the new collection is selected when
  ready, with example questions written from its own passages. Collections can be renamed in
  settings; uploaded ones can be deleted. Files stay in `data/uploads/` (not committed).
- **Retry and Edit** the last question; errors are explained in plain words with a "Try
  again" button.
- **Knows when not to answer**: off-topic questions get an explanation instead of an answer,
  without calling the model when the relevance gate is on (`start.ps1` turns it on).
- Settings (gear icon): retrieval method, passages read, citation check (Off, Fast with
  the answering model, or Thorough with a second model: Fast agrees with a hand audit 77%
  of the time vs 87%, see docs/RESULTS_LOG.md), removing unsupported sentences, collections,
  theme. History can be searched and conversations renamed. The search icon finds sources without generating an answer.
  `/` focuses the question box, Esc stops a request.

Collections whose vectors are not in the current vector store are listed but disabled
("not loaded"); `rag sync` loads them.

![Start screen](docs/img/ui-home.png)

![A follow-up question, rewritten before retrieval](docs/img/ui-followup.png)

![Dark theme](docs/img/ui-answer-dark.png)

### Serve the API

```bash
rag serve                            # http://127.0.0.1:8100/docs
curl -s 127.0.0.1:8100/query -H 'content-type: application/json' \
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
  "timings_ms": {"retrieve": 330.1, "rerank": 314.0, "generate": 612.0, "verify": 380.5, "total": 1322.6},
  "llm_endpoint": {"embeddings": "primary", "chat": "primary"}
}
```

`llm_endpoint` shows whether the gateway (`primary`) or the provider (`fallback`) served the call.
`timings_ms.rerank` is a component of `retrieve`, not an extra stage.

### Docker

```bash
docker compose up -d qdrant          # just Qdrant (pinned v1.20.2); set QDRANT_URL=http://127.0.0.1:6333
docker compose up -d --build         # Qdrant + API; the API image has no reranker by default, so
                                     # the container defaults to "hybrid" and "+rerank" returns 503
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

Measured on 2026-11-26/27. The numbers only mean something together with this setup:

| | |
|---|---|
| Embedding | `nomic-embed-text` (Ollama), task prefixes on |
| Reranker | `BAAI/bge-reranker-v2-m3`, fp16 on CUDA, 50 candidates |
| Generator | `llama3.1:8b` (Q4_K_M) with an 8k context |
| Judge | `qwen2.5:14b` (Q4_K_M) with an 8k context: a different model family from the generator |
| Hardware | Intel Core i7-14700KF, 64 GB RAM, NVIDIA RTX 5070 12 GB, Windows 11 |
| Defaults | RRF k=60, 50 first-stage candidates, BM25 with stemming |

95% bootstrap intervals over queries; `*` = the paired 95% interval excludes 0. A delta
without a star is *not shown*, which is not the same as "equal".

### Retrieval: BEIR SciFact (300 human-labeled queries)

[`results/scifact-ladder/20261126-235554`](results/scifact-ladder/20261126-235554/results.md)

| variant | nDCG@10 | Recall@10 | MRR@10 | Δ nDCG@10 vs dense | p50 latency |
|---|---|---|---|---|---|
| dense (baseline) | 0.701 [0.659, 0.742] | 0.843 [0.802, 0.882] | 0.664 [0.617, 0.710] | n/a | 12.4 ms |
| bm25 | 0.685 [0.640, 0.729] | 0.815 [0.769, 0.858] | 0.649 [0.600, 0.695] | -0.016 [-0.048, +0.014] | 0.1 ms |
| hybrid | 0.732 [0.688, 0.772] | 0.857 [0.816, 0.895] | 0.700 [0.652, 0.745] | +0.031 [+0.008, +0.052] * | 12.3 ms |
| dense+rerank | 0.735 [0.692, 0.778] | 0.843 [0.799, 0.882] | 0.707 [0.659, 0.752] | +0.034 [+0.009, +0.059] * | 326.6 ms |
| hybrid+rerank | 0.746 [0.702, 0.786] | 0.858 [0.819, 0.895] | 0.716 [0.668, 0.760] | +0.045 [+0.014, +0.075] * | 328.0 ms |

Latency is retrieval only, with query embeddings precomputed (a cold query embedding
adds ~22 ms); reranking 50 abstracts is ~314 ms of the reranked rows.

Sanity anchor: BM25 lands at 0.685 against the BEIR paper's 0.665, inside the interval.

### Retrieval: BEIR FiQA (648 queries, second domain)

[`results/fiqa-ladder/20261127-094513`](results/fiqa-ladder/20261127-094513/results.md)

| variant | nDCG@10 | Recall@10 | MRR@10 | Δ nDCG@10 vs dense | p50 latency |
|---|---|---|---|---|---|
| dense (baseline) | 0.375 [0.347, 0.403] | 0.446 [0.415, 0.477] | 0.454 [0.421, 0.487] | n/a | 268.7 ms |
| bm25 | 0.251 [0.226, 0.276] | 0.316 [0.287, 0.346] | 0.309 [0.278, 0.340] | -0.124 [-0.146, -0.102] * | 0.5 ms |
| hybrid | 0.347 [0.320, 0.374] | 0.425 [0.394, 0.456] | 0.417 [0.385, 0.450] | -0.028 [-0.044, -0.012] * | 270.5 ms |
| hybrid+rerank | 0.427 [0.399, 0.454] | 0.495 [0.464, 0.525] | 0.514 [0.480, 0.547] | +0.051 [+0.036, +0.067] * | 527.6 ms |

Sanity anchor: BM25 0.251 against the paper's 0.236, inside the interval. Dense latency
here is embedded Qdrant's exact search over ~60k vectors (use the Qdrant server at
this size).

### What the two benchmarks say together

- **hybrid+rerank is significantly better than dense on both domains** (nDCG@10 +0.045
  SciFact, +0.051 FiQA), and of the variants run on both it is the only one that is
  (dense+rerank was run on SciFact only). It is the recommended configuration.
- **Fusion alone is domain-dependent.** On SciFact BM25 and dense are close and disagree
  usefully (dense wins 26 queries on paraphrase, BM25 wins 14 on rare identifiers such as
  `CCL19`, `MDA5`), so RRF helps (+0.031\*). On FiQA BM25 is much weaker and equal-weight
  RRF hurts (-0.028\*). The reranker repairs it (+0.079\* over hybrid on FiQA).
- **Reranking mostly moves ranking.** On SciFact dense+rerank vs dense: recall@10
  Δ = 0.000, MRR@10 +0.043\*. Where first-stage ranking is weaker it lifts recall@10
  too, by pulling relevant documents up from ranks 11-50 (FiQA hybrid+rerank vs hybrid
  +0.069\*). Its cost is ~314 ms per query on the GPU in fp16 (1,145 ms in fp32, same
  rankings).
- **Ablations changed nothing:** RRF k=10, 100 candidates and stemming off were each run
  on both datasets; none improved the recommended pipeline beyond the interval, so the
  defaults stayed. Details and decisions: [docs/RESULTS_LOG.md](docs/RESULTS_LOG.md).

### Follow-up questions (22 hand-written conversations)

[`results/k8s-followups/20261127-121754`](results/k8s-followups/20261127-121754/results.md).
Each follow-up is retrieved three ways: as typed, as rewritten by the system, and as a
hand-written stand-alone question (the ceiling for any rewriter).

| hybrid+rerank | Recall@10 | nDCG@10 | Hit@1 |
|---|---|---|---|
| follow-up as typed | 0.727 [0.568, 0.886] | 0.603 [0.445, 0.763] | 0.455 |
| rewritten | 0.886 [0.750, 1.000] | 0.786 [0.652, 0.910] | 0.682 |
| hand-written stand-alone | 0.932 [0.818, 1.000] | 0.857 [0.737, 0.956] | 0.773 |

- Rewriting lifts nDCG@10 by +0.183\* with hybrid+rerank and +0.328\* with dense alone;
  the remaining gap to the hand-written question (+0.071) is not shown at n=22.
- It costs one call to the generator model: p50 177 ms.
- 4 of 20 context-dependent follow-ups came back unresolved ("How many times does *it*
  retry?"); both self-contained follow-ups were correctly left unchanged.
- Prompt tuning was tried properly and rejected: variants tuned on a separate 26-conversation
  dev set resolved more follow-ups (0 unresolved on dev, 2 instead of 4 on test) but did not
  improve test retrieval (hybrid+rerank -0.015, not shown; dense -0.105\*), because they
  rephrase questions away from the documentation's wording. The original prompt stays.
  Details: docs/RESULTS_LOG.md.
- The conversations were written by Claude Opus 5.5 with evidence quotes verified verbatim
  by `scripts/build_followup_eval.py`; 22 is enough to show the effect, not to rank
  rewriters.

### Knowing when not to answer (60 unanswerable + 200 answerable questions)

[`results/k8s-abstention/20261127-165947`](results/k8s-abstention/20261127-165947/results.md).
A relevance gate skips the model when no retrieved passage scores above a threshold; the
threshold (0.347) was chosen on a dev half and is reported on the held-out half:

| held-out half | rate [95% CI] |
|---|---|
| answerable questions wrongly skipped | 1 of 100 [0%, 5%] |
| off-topic questions caught | 15 of 15 [80%, 100%] |
| near-miss questions caught (Helm, Argo CD, ... : not in the docs) | 14 of 15 [70%, 99%] |
| near-miss questions the model declines on its own, without the gate | 12 of 15 [55%, 93%] |

Without the gate the model answered two near-misses from its own knowledge with citations
to passages that do not support them; the gate catches both and answers in 0.8 s instead of
5-10. It is on in the app (`start.ps1`) and off for evaluations. Questions written by
Claude Opus 5.5; 30 held-out unanswerable questions is a small test.

### Answer quality (LLM-judged)

Judge: `qwen2.5:14b`. `+ enforce` drops sentences that fail citation verification.

Sample corpus (36 hand-written questions with reference answers, fictional corpus so the
model cannot answer from memory; small, so intervals are wide):
[`results/sample-ladder/20261127-112154`](results/sample-ladder/20261127-112154/results.md)

| variant | faithfulness | relevance | correctness | citation precision | abstained |
|---|---|---|---|---|---|
| dense | 0.871 [0.782, 0.950] | 0.597 [0.479, 0.701] | 0.597 [0.458, 0.736] | 0.678 [0.517, 0.828] | 0.139 |
| dense + enforce | 0.985 [0.955, 1.000] | 0.403 [0.271, 0.528] | 0.472 [0.333, 0.611] | 1.000 [1.000, 1.000] | 0.389 |
| hybrid+rerank | 0.912 [0.819, 0.986] | 0.736 [0.632, 0.826] | 0.806 [0.694, 0.903] | 0.733 [0.610, 0.852] | 0.028 |
| hybrid+rerank + enforce | 0.922 [0.828, 0.989] | 0.542 [0.417, 0.653] | 0.639 [0.500, 0.750] | 0.933 [0.833, 1.000] | 0.167 |

SciFact (50 sampled queries; claims, not questions, and no reference answers, so no
correctness): [`results/scifact-ladder/20261127-102839`](results/scifact-ladder/20261127-102839/results.md)

| variant | faithfulness | relevance | citation precision | abstained |
|---|---|---|---|---|
| dense | 0.858 [0.774, 0.927] | 0.555 [0.435, 0.670] | 0.782 [0.686, 0.875] | 0.280 |
| dense + enforce | 0.895 [0.833, 0.951] | 0.430 [0.320, 0.540] | 0.969 [0.906, 1.000] | 0.360 |
| hybrid+rerank | 0.884 [0.807, 0.948] | 0.545 [0.425, 0.660] | 0.790 [0.687, 0.884] | 0.300 |
| hybrid+rerank + enforce | 0.952 [0.898, 1.000] | 0.475 [0.360, 0.590] | 0.887 [0.790, 0.984] | 0.380 |

- **Better retrieval gives better answers** on question-style data: hybrid+rerank vs
  dense, correctness +0.208\*, relevance +0.139\*. On SciFact no answer metric separates
  the two (n=50).
- **Enforcement trades relevance for citation precision.** dense + enforce vs dense:
  citation precision +0.106\*, relevance -0.194\*, correctness -0.125\*, abstention
  +0.250\* (sample). Its faithfulness gain is not shown (paired Δ +0.031): the mean rises
  mostly because more answers abstain and drop out of the faithfulness average.
- **Judge audit, citation verifier: 26 of 30 verdicts agreed (87%, Wilson 95% CI 70% to
  95%).** Sampled at random from the SciFact run and checked against the cited text
  ([sheet](results/scifact-ladder/20261127-102839/judge_audit.md)). "supported" agreed
  22/23; "partial" only 4/7 (3 too strict), so part of enforcement's relevance cost is the
  judge discarding correct sentences.
- **Judge audit, correctness: 14 of 20 agreed (70%, Wilson 95% CI 48% to 85%)**
  ([sheet](results/sample-ladder/20261127-112154/correctness_audit.md)). "correct" and
  "incorrect" agreed 12/12; "partial" only 2/8, mostly correct answers marked down to 0.5.
  **Absolute correctness is under-estimated**; read it as a comparison between rows.
- Both audits were done by Claude Opus 5.5 (an AI model) reading the sources, not by a
  human. A human second pass on the same sheets is the next step.
- Judge noise: re-running the sample evaluation reproduced correctness, relevance and
  abstention exactly; faithfulness and re-verified citation precision moved by up to
  0.009 and 0.033 (temperature 0, but GPU batching differs between runs). No
  significance conclusion changed.

### Track B: Kubernetes documentation (synthetic, span-labeled questions)

Corpus: 403 pages of the Kubernetes docs (concepts, tasks, tutorials; CC BY 4.0) at
commit `61712dd`, ~1,340 words per page, rebuilt by `scripts/prepare_k8s.py`. Eval set:
200 questions generated by `qwen2.5:14b` from `structural:300` passages, paraphrased,
pooled to depth 5 ([`data/k8s_eval.jsonl`](data/k8s_eval.jsonl)). Generation yield 200 of
241 attempts (83%); rejected 27 for non-verbatim evidence, 6 too lexical, 6 skipped by
the model, 2 not self-contained; 95 extra gold spans from pooling; mean lexical overlap
0.40. **Human review: not yet done** (`rag evalset review data/k8s_eval.jsonl --n 50`);
the numbers below are on all 200 unreviewed items.

[`results/k8s-chunking/20261127-120336`](results/k8s-chunking/20261127-120336/results.md),
nDCG@10:

| chunker (chunks, avg words) | dense | bm25 | hybrid | dense+rerank | hybrid+rerank |
|---|---|---|---|---|---|
| fixed:200:0 (2,918, 186) | 0.592 | 0.582 | 0.646 | 0.772 | 0.802 |
| fixed:200:50 (3,691, 191) | 0.603 | 0.613 | 0.672 | 0.794 | 0.819 |
| sentence:200:1 (3,305, 178) | 0.603 | 0.609 | 0.677 | 0.816 | 0.832 |
| structural:300 (4,386, 124) | 0.717 | 0.635 | 0.740 | 0.857 | 0.866 |

- **The ranking of retrieval variants matches SciFact exactly** (hybrid+rerank >
  dense+rerank > hybrid > dense > bm25 for structural:300 and fixed:200:0), so the lift is
  not an artifact of synthetic labels. hybrid+rerank vs dense on the same chunker:
  +0.149\* (structural:300) to +0.210\* (fixed:200:0).
- **The chunking comparison does not survive a control.** structural:300 beats
  fixed:200:0 here (dense +0.125\*, hybrid+rerank +0.064\*), but on a control set of
  100 questions generated from fixed:200:0 passages
  ([`results/k8s-chunking-control/20261127-120600`](results/k8s-chunking-control/20261127-120600/results.md))
  the result reverses (hybrid+rerank -0.093\*). The chunker that supplied the passages
  wins. On the main set every chunker can reach the evidence (≥ 294 of 295 gold spans);
  on the control set structural:300 reaches 136 of 142, and restricted to the 95 queries
  it fully reaches, it still loses (-0.075\*). So this is question-to-chunk affinity,
  not split evidence. **Which chunker is best is not shown**
  by synthetic single-passage questions; it needs hand-written questions.
- These are re-measured after fixing a structural-chunker bug (shell `# comments` inside
  code fences were treated as headings: 18% of "headings", 118 of 403 pages). The fix
  moved every structural number by at most 0.006 and changed no conclusion.
- Overlap (fixed:200:50 vs fixed:200:0) shows no effect on the main set
  (dense +0.011) and hurts on the control set (dense -0.051\*).

## Documentation

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, interfaces, data flow, design decisions and their trade-offs, scaling path |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Exact metric definitions, relevance mapping, bootstrap method, judge metrics and their biases |
| [docs/EVAL_SET.md](docs/EVAL_SET.md) | Choosing a corpus, building and reviewing a labeled eval set |
| [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) | Step-by-step runbook for the ladder and the chunking sweep |
| [docs/RESULTS_LOG.md](docs/RESULTS_LOG.md) | Every experiment that was run: numbers, observations, and the decision each one drove |
| [docs/GATEWAY.md](docs/GATEWAY.md) | The LLM-access layer, gateway integration, failover semantics |
| [docs/API.md](docs/API.md) | HTTP API and CLI reference |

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
  generate/            prompts.py, generator.py, verify.py, rewrite.py (follow-ups)
  eval/                metrics.py, bootstrap.py, dataset.py, judges.py, harness.py,
                       report.py, beir.py, synth.py, review.py
  api/app.py           FastAPI application
  api/collections.py   uploads, background indexing, names and example questions
  api/static/          the web UI (one self-contained HTML page)
experiments/           experiment configs (YAML)
data/sample/           fictional sample corpus + hand-written eval set
scripts/               build_sample_eval.py, mock_openai_server.py, compare_rows.py (paired
                       bootstrap between any two rows), audit_sample.py (judge-audit sheets),
                       prepare_k8s.py (Kubernetes docs -> corpus), build_followup_eval.py +
                       eval_followups.py (follow-up rewriting experiment)
ollama/                Modelfiles: 8k-context generator and judge
results/               every measured run (committed)
tests/                 82 offline tests
docs/                  the documents listed above
```

## Verification status

What has been run, as of 2026-11-27, on the setup listed under [Results](#results):

| Area | Status |
|---|---|
| Unit and end-to-end tests (82) | Pass, offline backend, Python 3.11.9 on Windows 11 |
| Metrics vs `trec_eval` | nDCG and recall agree with `pytrec_eval` on randomized rankings (`tests/test_metrics.py`) |
| CLI: `demo`, `doctor`, `ingest`, `indexes`, `sync`, `query`, `eval`, `data beir`, `evalset build/stats` | Run end to end against real models |
| `start.ps1` (Qdrant + sync + serve) | **Run** on Windows; `start.sh` written but not run (no macOS/Linux machine) |
| Real embedding / chat models | **Run** via Ollama directly (`nomic-embed-text`, `llama3.1:8b`, `qwen2.5:14b`). `rag doctor` ok for embeddings and chat |
| Cross-encoder reranker | **Run** on CUDA (RTX 5070), fp16 and fp32; identical rankings on 300 SciFact queries |
| `rag data beir` | **Run.** The UKP host timed out; SciFact and FiQA came from the pinned Hugging Face copies (counts match the published test sets) |
| Retrieval evaluations | **Run:** SciFact, FiQA, Kubernetes (main + control); ablations on both BEIR sets; a rerun reproduced every SciFact per-query metric exactly |
| Answer evaluation and judge audit | **Run** on SciFact and the sample corpus; 50 verdicts audited by Claude Opus 5.5 (AI model), **not by a human** |
| Docker image and compose file | **Built and run**: `/health` and `/query` from the container, host Ollama via `host.docker.internal`, failover to the fallback observed |
| Qdrant server mode | **Run** (`qdrant/qdrant:v1.20.2`): identical results to embedded mode on SciFact |
| LLM Gateway as the primary endpoint | **Not run.** The gateway was not running; measurements went to Ollama directly (failover from a down primary was exercised) |
| OpenAI profile | **Not run** (no API key) |
| Abstention and relevance gate | **Run**: threshold chosen on a dev split, rates on a held-out split (60 unanswerable + 200 answerable questions) |
| Streaming (`/query/stream`) | **Run** in Chrome; equality with `/query` checked by a test |
| CI workflow (`.github/workflows/tests.yml`) | **Reproduced locally** in a clean venv without torch or `.env` (78 tests, demo); not yet run on GitHub (no remote) |
| Follow-up rewriting and browser-side history | **Run**: retrieval measured on 22 conversations; UI walkthrough in headless Chrome (ask, follow-up, reload, reopen with 0 model calls, delete, corpus switch) |
| Human review of the Kubernetes eval set | **Not done.** 0 of 200 items reviewed; Track B numbers are on unreviewed items |
| `rag evalset review` (interactive) | **Not run** |
| PDF loader | **Run** (test with a generated PDF; uploads accept PDFs) |
| Uploading documents from the UI | **Run**: upload, background indexing, rename, add files, delete (tests + Chrome) |
| Browsers | Chromium, Firefox and WebKit via Playwright; **not** tested on real Safari or phones |
| Accessibility | axe-core audit: 0 violations after fixes; keyboard-only walkthrough passes; **not tested with a screen reader** |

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
  judgments, and the audit found this judge over-uses "partial" (correctness agreement
  70%, verifier 87%). Read them as comparisons between rows, next to the audit, and audit
  a sample of `answers.jsonl` (`scripts/audit_sample.py`) before quoting them. The judge
  is not perfectly deterministic at temperature 0 (run-to-run drift up to 0.03).
- Synthetic single-passage questions cannot rank chunkers: the chunker whose passages
  generated the questions wins (measured, see Track B). Use hand-written questions or a
  control set for chunking decisions.
- Retrieval latency columns exclude the query embedding (computed before timing and
  reported separately), so rows are comparable within a run.
- Uploading has no authentication: anyone who can reach the server can add or delete
  uploaded collections. Fine on your own machine; put it behind auth before sharing it.
- Abstention is detected by the fixed "I don't know ..." sentence; a decline in other words
  counts as an answer (seen once in 15 near-miss questions).
- Follow-up rewriting leaves about 1 in 5 context-dependent follow-ups unresolved (4 of 20)
  and has only been measured for retrieval, on a small set; answer quality for follow-ups
  is not evaluated. History is stored in the browser's local storage, unencrypted, and is
  lost if site data is cleared.
- Equal-weight RRF lowers quality when one retriever is much weaker (FiQA). Weighted RRF
  is supported in `fusion.py` but was not evaluated.
- No authentication, rate limiting or request caching on the API. Those belong to the
  gateway in front of the models and to whatever fronts this service.
