# Local PostgreSQL experiment. Use a disposable database and unique schema.
param(
    [switch]$Groq,
    [switch]$Hybrid,
    [switch]$NoDemo,
    [switch]$Observability,
    [ValidateRange(1024, 65535)][int]$Port = 18080
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $env:TAWZEEF_POSTGRES_DSN) { throw 'Set TAWZEEF_POSTGRES_DSN privately for a disposable PostgreSQL database.' }
if (-not $env:TAWZEEF_POSTGRES_SCHEMA) { throw 'Set TAWZEEF_POSTGRES_SCHEMA to a new experimental schema name.' }
$modelDir = Join-Path $projectRoot '.tooling\multilingual-e5-small'
if ($Hybrid -and (-not (Test-Path -LiteralPath (Join-Path $modelDir 'model.onnx')) -or
    -not (Test-Path -LiteralPath (Join-Path $modelDir 'tokenizer.json')))) {
    throw 'The local embedding model is missing; see docs/local-semantic-experiment.md.'
}
$names = @('TAWZEEF_DATABASE_ENGINE', 'TAWZEEF_DEMO', 'TAWZEEF_DEMO_GATEWAY_IP',
    'TAWZEEF_POSTGRES_ENABLE_GROQ', 'GROQ_API_KEY', 'TAWZEEF_POSTGRES_KNOWLEDGE_HYBRID',
    'TAWZEEF_EMBEDDING_MODEL_DIR', 'TAWZEEF_OTEL_ENABLED')
$prior = @{}
foreach ($name in $names) { $prior[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
try {
    if ($Groq -and [string]::IsNullOrWhiteSpace($env:GROQ_API_KEY)) {
        $secureGroqKey = Read-Host 'Enter a newly rotated Groq key (input is hidden)' -AsSecureString
        if ($secureGroqKey.Length -eq 0) { throw 'A Groq key is required when -Groq is enabled.' }
        $keyPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureGroqKey)
        try {
            $env:GROQ_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($keyPointer)
        } finally {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($keyPointer)
            $secureGroqKey.Dispose()
        }
    }
    $env:TAWZEEF_DATABASE_ENGINE = 'postgres-experimental'
    $env:TAWZEEF_DEMO = if ($NoDemo) { '0' } else { '1' }
    Remove-Item Env:TAWZEEF_DEMO_GATEWAY_IP -ErrorAction SilentlyContinue
    $env:TAWZEEF_POSTGRES_ENABLE_GROQ = '0'
    $env:TAWZEEF_POSTGRES_KNOWLEDGE_HYBRID = '0'
    $env:TAWZEEF_OTEL_ENABLED = if ($Observability) { '1' } else { '0' }
    if ($Groq) {
        $env:TAWZEEF_POSTGRES_ENABLE_GROQ = '1'
    } else {
        Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
    }
    if ($Hybrid) {
        $env:TAWZEEF_POSTGRES_KNOWLEDGE_HYBRID = '1'
        $env:TAWZEEF_EMBEDDING_MODEL_DIR = $modelDir
    }
    $arguments = @('run', '--locked', '--extra', 'postgres')
    if ($Hybrid) { $arguments += @('--extra', 'semantic') }
    if ($Observability) {
        $arguments += @('--extra', 'observability')
        Write-Host 'OpenTelemetry enabled; telemetry is sent to the configured OTLP/HTTP collector.'
    }
    $arguments += @('uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$Port", '--no-proxy-headers')
    Push-Location (Join-Path $projectRoot 'backend')
    try {
        if ($NoDemo) {
            Write-Host "PostgreSQL local app without demo data: http://127.0.0.1:$Port/; bootstrap the first administrator in another terminal."
        } else {
            Write-Host "Synthetic PostgreSQL demo: http://127.0.0.1:$Port/; press Ctrl+C to stop."
        }
        & uv @arguments
        if ($LASTEXITCODE -ne 0) { throw 'The local PostgreSQL demo failed.' }
    } finally { Pop-Location }
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $prior[$name], 'Process') }
}
