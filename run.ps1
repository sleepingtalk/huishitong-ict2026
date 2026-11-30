# 惠食通｜本機啟動（Windows PowerShell）
# 用法：powershell -ExecutionPolicy Bypass -File run.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    chcp 65001 > $null
} catch { }

if (-not (Test-Path ".venv")) {
    python -m venv .venv
}

.\.venv\Scripts\python.exe -m pip install -q -r requirements.txt

if (-not $env:PROVIDER) { $env:PROVIDER = "ollama" }
if (-not $env:OLLAMA_MODEL) { $env:OLLAMA_MODEL = "qwen2.5:1.5b" }
if (-not $env:OLLAMA_VISION_MODEL) { $env:OLLAMA_VISION_MODEL = "qwen2.5vl:3b" }

Write-Host "PROVIDER = $env:PROVIDER"
if ($env:PROVIDER -eq "ollama") {
    Write-Host "MODEL    = $env:OLLAMA_MODEL"
    Write-Host "VISION   = $env:OLLAMA_VISION_MODEL"
}
Write-Host "首頁     http://127.0.0.1:8000"
Write-Host "我的券包 http://127.0.0.1:8000/coupons"
Write-Host ""

.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
