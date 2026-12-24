# Inicia o servidor OrangeView no Windows (PowerShell)
# uso: .\scripts\start_windows.ps1 [-Demo]
param(
    [switch]$Demo
)
$serverDir = Join-Path $PSScriptRoot "..\server"
Set-Location $serverDir

if (-not (Test-Path ".venv")) {
    Write-Host "[orangeview] criando ambiente virtual..."
    python -m venv .venv
    & ".\.venv\Scripts\pip.exe" install -r requirements.txt
}

# hls.js (vendor do painel web) - baixa automaticamente se estiver ausente
$vendor = "web\js\vendor\hls.min.js"
if (-not (Test-Path $vendor) -or (Get-Item $vendor).Length -eq 0) {
    Write-Host "[orangeview] baixando hls.js para o painel web..."
    New-Item -ItemType Directory -Force -Path "web\js\vendor" | Out-Null
    try {
        Invoke-WebRequest -Uri "https://cdn.jsdelivr.net/npm/hls.js@1.5.20/dist/hls.min.js" `
            -OutFile $vendor -UseBasicParsing
    } catch {
        Write-Host "[orangeview] AVISO: não foi possível baixar o hls.js (o painel precisa dele)."
    }
}

$args = @()
if ($Demo) { $args += "--demo" }
& ".\.venv\Scripts\python.exe" run.py @args
