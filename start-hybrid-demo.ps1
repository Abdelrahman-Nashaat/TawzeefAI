# Opt-in, local-only experiment. Start the PostgreSQL Docker service first.
param([switch]$Groq, [switch]$Reranker)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
if ($Groq -and [string]::IsNullOrWhiteSpace($env:GROQ_API_KEY)) {
    throw 'Set GROQ_API_KEY to a newly rotated key before using -Groq.'
}
$modelDir = Join-Path $projectRoot '.tooling\multilingual-e5-small'
$rerankerModelDir = Join-Path $projectRoot '.tooling\multilingual-reranker'
$databaseEnv = Join-Path $projectRoot '.tooling\docker-postgres.env'
if (-not (Test-Path -LiteralPath (Join-Path $modelDir 'model.onnx')) -or
    -not (Test-Path -LiteralPath (Join-Path $modelDir 'tokenizer.json'))) {
    throw 'The local embedding model is missing; see docs/local-semantic-experiment.md.'
}
if (-not (Test-Path -LiteralPath $databaseEnv)) {
    throw 'PostgreSQL credentials are missing; run start-docker-demo.ps1 first.'
}
if ($Reranker -and (-not (Test-Path -LiteralPath (Join-Path $rerankerModelDir 'model.onnx')) -or
    -not (Test-Path -LiteralPath (Join-Path $rerankerModelDir 'tokenizer.json')))) {
    throw 'The pinned local reranker files are missing; see docs/local-semantic-experiment.md.'
}
$entry = (Get-Content -Raw -LiteralPath $databaseEnv).Trim()
if ($entry -notmatch '^TAWZEEF_POSTGRES_PASSWORD=([A-Za-z0-9]+)$') { throw 'Invalid local PostgreSQL environment file.' }
$secret = $Matches[1]
$names = @('PGHOST', 'PGHOSTADDR', 'PGPORT', 'PGDATABASE', 'PGUSER', 'PGPASSWORD', 'PGOPTIONS', 'PGSERVICE', 'PGSERVICEFILE',
           'TAWZEEF_ENABLE_HYBRID', 'TAWZEEF_EMBEDDING_MODEL_DIR', 'TAWZEEF_DEMO',
           'TAWZEEF_ENABLE_HYBRID_RERANKER', 'TAWZEEF_RERANKER_MODEL_DIR',
           'TAWZEEF_ENABLE_GROQ', 'GROQ_API_KEY')
$prior = @{}
foreach ($name in $names) { $prior[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
try {
    $env:PGHOST = '127.0.0.1'
    $env:PGPORT = '15432'
    $env:PGDATABASE = 'tawzeefai'
    $env:PGUSER = 'tawzeefai'
    $env:PGPASSWORD = $secret
    Remove-Item Env:PGHOSTADDR, Env:PGOPTIONS, Env:PGSERVICE, Env:PGSERVICEFILE -ErrorAction SilentlyContinue
    $env:TAWZEEF_ENABLE_HYBRID = '1'
    $env:TAWZEEF_EMBEDDING_MODEL_DIR = $modelDir
    $env:TAWZEEF_ENABLE_HYBRID_RERANKER = if ($Reranker) { '1' } else { '0' }
    if ($Reranker) { $env:TAWZEEF_RERANKER_MODEL_DIR = $rerankerModelDir }
    else { Remove-Item Env:TAWZEEF_RERANKER_MODEL_DIR -ErrorAction SilentlyContinue }
    $env:TAWZEEF_DEMO = '1'
    $env:TAWZEEF_ENABLE_GROQ = if ($Groq) { '1' } else { '0' }
    if (-not $Groq) {
        Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
    }
    Push-Location (Join-Path $projectRoot 'backend')
    try {
        Write-Host 'Experimental local demo: http://127.0.0.1:8000/; press Ctrl+C to stop.'
        uv run --locked --extra postgres --extra semantic uvicorn app.main:app --host 127.0.0.1 --port 8000
        if ($LASTEXITCODE -ne 0) { throw 'The local server failed.' }
    } finally { Pop-Location }
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $prior[$name], 'Process') }
}
