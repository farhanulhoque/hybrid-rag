#!/usr/bin/env bash
# Start hybridrag: Qdrant server + the API and web UI at http://127.0.0.1:8100/
#   ./start.sh                     # default corpus: Kubernetes docs
#   INDEX=sample__structural-150 PORT=8200 ./start.sh
set -euo pipefail
cd "$(dirname "$0")"
INDEX="${INDEX:-k8s__structural-300}"
PORT="${PORT:-8100}"
RAG=.venv/bin/rag
[ -x "$RAG" ] || { echo "No virtualenv at .venv: python -m venv .venv && .venv/bin/pip install -e '.[dev,rerank,beir]'" >&2; exit 1; }

curl -sf -m 2 http://127.0.0.1:11434/api/version >/dev/null || echo "warning: Ollama is not answering on 127.0.0.1:11434" >&2
echo "Starting Qdrant..."
docker compose up -d qdrant >/dev/null
for _ in $(seq 1 120); do curl -sf -m 2 http://127.0.0.1:6333/ >/dev/null && break; sleep 0.5; done
curl -sf -m 2 http://127.0.0.1:6333/ >/dev/null || { echo "Qdrant did not start on :6333" >&2; exit 1; }

export QDRANT_URL=http://127.0.0.1:6333
export DEFAULT_INDEX="${DEFAULT_INDEX:-$INDEX}"
export ABSTAIN_BELOW="${ABSTAIN_BELOW:-0.347}"   # relevance gate, see docs/RESULTS_LOG.md
[ "${SKIP_SYNC:-0}" = 1 ] || { echo "Loading indexes into Qdrant..."; "$RAG" sync; }
echo "hybridrag on http://127.0.0.1:${PORT}/  (Ctrl+C to stop)"
exec "$RAG" serve --port "$PORT"
