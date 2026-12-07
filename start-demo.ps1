# Local development demo. Do not expose this server to the public network.
param([switch]$Google, [switch]$SemanticScreening, [switch]$Ocr, [switch]$Groq, [switch]$Observability)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$modelDir = Join-Path $projectRoot '.tooling\multilingual-e5-small'
if ($SemanticScreening -and (-not (Test-Path -LiteralPath (Join-Path $modelDir 'model.onnx')) -or
    -not (Test-Path -LiteralPath (Join-Path $modelDir 'tokenizer.json')))) {
    throw 'The local embedding model is missing; see docs/local-semantic-experiment.md.'
}
$priorGroq = [Environment]::GetEnvironmentVariable('GROQ_API_KEY', 'Process')
$priorEnableGroq = [Environment]::GetEnvironmentVariable('TAWZEEF_ENABLE_GROQ', 'Process')
if ($Groq -and [string]::IsNullOrWhiteSpace($priorGroq)) {
    throw 'Set GROQ_API_KEY to a newly rotated key before using -Groq.'
}
$priorSemantic = [Environment]::GetEnvironmentVariable('TAWZEEF_ENABLE_SEMANTIC_SCREENING', 'Process')
$priorModel = [Environment]::GetEnvironmentVariable('TAWZEEF_EMBEDDING_MODEL_DIR', 'Process')
$priorOcr = [Environment]::GetEnvironmentVariable('TAWZEEF_ENABLE_OCR', 'Process')
$priorTessdata = [Environment]::GetEnvironmentVariable('TESSDATA_PREFIX', 'Process')
$priorOtel = [Environment]::GetEnvironmentVariable('TAWZEEF_OTEL_ENABLED', 'Process')
$localTessdata = Join-Path $projectRoot '.tooling\tessdata'
if ($Ocr -and -not $priorTessdata -and (Test-Path -LiteralPath (Join-Path $localTessdata 'eng.traineddata')) -and
    (Test-Path -LiteralPath (Join-Path $localTessdata 'ara.traineddata'))) { $env:TESSDATA_PREFIX = $localTessdata }
$env:TAWZEEF_ENABLE_OCR = if ($Ocr) { '1' } else { '0' }
$env:TAWZEEF_ENABLE_SEMANTIC_SCREENING = if ($SemanticScreening) { '1' } else { '0' }
if ($SemanticScreening) { $env:TAWZEEF_EMBEDDING_MODEL_DIR = $modelDir }
$env:TAWZEEF_DEMO = '1'
$env:TAWZEEF_ENABLE_GROQ = if ($Groq) { '1' } else { '0' }
$env:TAWZEEF_ENABLE_GOOGLE = if ($Google) { '1' } else { '0' }
$env:TAWZEEF_OTEL_ENABLED = if ($Observability) { '1' } else { '0' }
if ($Groq) {
    Write-Host 'Groq enabled for this local demo. Use a rotated key and synthetic data only.'
} else {
    Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
}
Push-Location (Join-Path $projectRoot 'backend')
try {
    Write-Host 'Starting TawzeefAI at http://127.0.0.1:8000; press Ctrl+C to stop.'
    if ($Google) { Write-Host 'Google delivery enabled for explicit HR actions on this Windows account.' }
    if ($SemanticScreening) { Write-Host 'Experimental local semantic screening enabled; HR review is required.' }
    if ($Ocr) { Write-Host 'Local OCR enabled for explicitly selected uploads; OCR text requires review.' }
    if ($Observability) { Write-Host 'OpenTelemetry enabled; telemetry is sent to the configured OTLP/HTTP collector.' }
    $runArgs = @('run', '--locked')
    if ($Google) { $runArgs += @('--extra', 'google') }
    if ($SemanticScreening) { $runArgs += @('--extra', 'semantic') }
    if ($Ocr) { $runArgs += @('--extra', 'ocr') }
    if ($Observability) { $runArgs += @('--extra', 'observability') }
    $runArgs += @('uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000')
    & uv @runArgs
    if ($LASTEXITCODE -ne 0) { throw 'The local server failed.' }
} finally {
    [Environment]::SetEnvironmentVariable('GROQ_API_KEY', $priorGroq, 'Process')
    [Environment]::SetEnvironmentVariable('TAWZEEF_ENABLE_GROQ', $priorEnableGroq, 'Process')
    [Environment]::SetEnvironmentVariable('TAWZEEF_ENABLE_SEMANTIC_SCREENING', $priorSemantic, 'Process')
    [Environment]::SetEnvironmentVariable('TAWZEEF_EMBEDDING_MODEL_DIR', $priorModel, 'Process')
    [Environment]::SetEnvironmentVariable('TAWZEEF_ENABLE_OCR', $priorOcr, 'Process')
    [Environment]::SetEnvironmentVariable('TESSDATA_PREFIX', $priorTessdata, 'Process')
    [Environment]::SetEnvironmentVariable('TAWZEEF_OTEL_ENABLED', $priorOtel, 'Process')
    Pop-Location
}
