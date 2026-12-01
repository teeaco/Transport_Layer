param([switch]$HostOllama, [switch]$Gpu, [switch]$NoBuild)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath '.env')) { throw 'Copy .env.example to .env and set the same INTERNAL_API_KEY on all three nodes.' }
    if ((Get-Content -LiteralPath '.env' -Raw) -match 'replace-with-a-long-random-key') { throw 'Set INTERNAL_API_KEY in .env before starting.' }
    $moduleName = 'transport'
    if ($HostOllama -and $moduleName -ne 'agent') { throw '-HostOllama is only valid for the agent module.' }
    if ($Gpu -and ($moduleName -ne 'agent' -or $HostOllama)) { throw '-Gpu is only valid for the container Ollama in the agent module.' }
    docker info --format '{{.ServerVersion}}'
    if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop with Linux containers.' }
    if ($NoBuild) {
        docker image inspect "abzac-${moduleName}:1.0.0" --format '{{.Id}}'
        if ($LASTEXITCODE -ne 0) { throw "No saved image for $moduleName. Run without -NoBuild first." }
    } else {
        docker build -t "abzac-${moduleName}:1.0.0" .
        if ($LASTEXITCODE -ne 0) { throw "Build failed: $moduleName" }
    }
    $file = if ($HostOllama) { 'compose.host-ollama.yaml' } else { 'compose.yaml' }
    $arguments = @('compose','--env-file','.env','-f',$file)
    if ($Gpu) { $arguments += @('-f','compose.gpu.yaml') }
    $arguments += @('up','-d','--no-build')
    & docker @arguments
    if ($LASTEXITCODE -ne 0) { throw "Start failed: $moduleName" }
    Write-Host "Started $moduleName. Check /health and the README."
} finally { Pop-Location }
