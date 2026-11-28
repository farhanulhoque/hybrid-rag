# Start hybridrag: Qdrant server + the API and web UI at http://127.0.0.1:8100/
#
#   .\start.ps1                       # default corpus: Kubernetes docs
#   .\start.ps1 -Index sample__structural-150 -Port 8200 -NoBrowser
#
# Starts Ollama and Docker Desktop first if they are not running. Needs the Ollama models
# from the README and the virtualenv (.venv) with `pip install -e ".[dev,rerank,beir]"`.
# The desktop shortcut (scripts\make_shortcut.ps1) runs this script.
param(
    [string]$Index = "k8s__structural-300",
    [int]$Port = 8100,
    [switch]$NoBrowser,
    [switch]$SkipSync
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Host.UI.RawUI.WindowTitle = "hybridrag"
$url = "http://127.0.0.1:$Port/"

function Test-Url([string]$u) {
    try { Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 2 | Out-Null; return $true } catch { return $false }
}
function Wait-For([string]$what, [scriptblock]$ready, [int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while (-not (& $ready)) {
        if ((Get-Date) -gt $deadline) { throw "$what did not start within $seconds s." }
        Start-Sleep -Milliseconds 700
    }
}

# Already running (e.g. the shortcut was double-clicked twice): just show it.
if (Test-Url "${url}health") {
    Write-Host "hybridrag is already running on $url"
    if (-not $NoBrowser) { Start-Process $url }
    exit 0
}

$rag = Join-Path $PSScriptRoot ".venv\Scripts\rag.exe"
if (-not (Test-Path $rag)) {
    throw "No virtualenv at .venv. Run: python -m venv .venv; .venv\Scripts\pip install -e '.[dev,rerank,beir]'"
}

if (-not (Test-Url "http://127.0.0.1:11434/api/version")) {
    $ollama = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama app.exe"
    if (Test-Path $ollama) {
        Write-Host "Starting Ollama..."
        Start-Process $ollama
        Wait-For "Ollama" { Test-Url "http://127.0.0.1:11434/api/version" } 60
    } else {
        Write-Warning "Ollama is not running and was not found at $ollama. Answers will fail until it runs."
    }
}

function Test-Docker { docker info *> $null; return $LASTEXITCODE -eq 0 }
if (-not (Test-Docker)) {
    $dockerApp = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path $dockerApp)) { throw "Docker Desktop is not running and was not found at $dockerApp." }
    Write-Host "Starting Docker Desktop (this can take a minute after a reboot)..."
    Start-Process $dockerApp
    Wait-For "Docker Desktop" { Test-Docker } 180
}

Write-Host "Starting Qdrant..."
docker compose up -d qdrant | Out-Null
Wait-For "Qdrant (port 6333)" { Test-Url "http://127.0.0.1:6333/" } 60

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

if (-not $NoBrowser) {
    # Open the browser as soon as the server answers.
    Start-Job -ScriptBlock {
        param($u)
        for ($i = 0; $i -lt 120; $i++) {
            try { Invoke-WebRequest -Uri "${u}health" -UseBasicParsing -TimeoutSec 2 | Out-Null; Start-Process $u; return } catch { Start-Sleep -Milliseconds 500 }
        }
    } -ArgumentList $url | Out-Null
}
Write-Host "hybridrag on $url  (close this window or press Ctrl+C to stop)"
& $rag serve --port $Port
