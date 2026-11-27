# Start hybridrag: Qdrant server + the API and web UI at http://127.0.0.1:8100/
#
#   .\start.ps1                       # default corpus: Kubernetes docs
#   .\start.ps1 -Index sample__structural-150 -Port 8200 -NoBrowser
#
# Needs: Docker Desktop running, Ollama running with the models from the README, and the
# virtualenv (.venv) with `pip install -e ".[dev,rerank,beir]"`.
param(
    [string]$Index = "k8s__structural-300",
    [int]$Port = 8100,
    [switch]$NoBrowser,
    [switch]$SkipSync
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$rag = Join-Path $PSScriptRoot ".venv\Scripts\rag.exe"
if (-not (Test-Path $rag)) {
    throw "No virtualenv at .venv. Run: python -m venv .venv; .venv\Scripts\pip install -e '.[dev,rerank,beir]'"
}

function Test-Url([string]$url) {
    try { Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2 | Out-Null; return $true } catch { return $false }
}

if (-not (Test-Url "http://127.0.0.1:11434/api/version")) {
    Write-Warning "Ollama is not answering on 127.0.0.1:11434. Start Ollama, or answers will fail."
}

Write-Host "Starting Qdrant..."
docker compose up -d qdrant | Out-Null
$deadline = (Get-Date).AddSeconds(60)
while (-not (Test-Url "http://127.0.0.1:6333/")) {
    if ((Get-Date) -gt $deadline) { throw "Qdrant did not start on :6333 within 60 s (is Docker Desktop running?)" }
    Start-Sleep -Milliseconds 500
}

$env:QDRANT_URL = "http://127.0.0.1:6333"
if (-not $env:DEFAULT_INDEX) { $env:DEFAULT_INDEX = $Index }
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
# Relevance gate: skip the model when no passage is relevant. 0.347 was chosen on a dev split
# and measured on a held-out split (docs/RESULTS_LOG.md, "abstention").
if (-not $env:ABSTAIN_BELOW) { $env:ABSTAIN_BELOW = "0.347" }

if (-not $SkipSync) {
    Write-Host "Loading indexes into Qdrant (embeddings come from the local cache)..."
    & $rag sync
}

$url = "http://127.0.0.1:$Port/"
if (-not $NoBrowser) {
    Start-Job -ScriptBlock { param($u) Start-Sleep -Seconds 5; Start-Process $u } -ArgumentList $url | Out-Null
}
Write-Host "hybridrag on $url  (Ctrl+C to stop)"
& $rag serve --port $Port
