# 惠食通｜華為雲 MaaS 模式（核心理解交給華為雲）
# 用法：powershell -ExecutionPolicy Bypass -File run-maas.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    chcp 65001 > $null
} catch { }

if (-not (Test-Path ".venv")) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -q -r requirements.txt

if (-not (Test-Path ".env")) {
    Write-Host "找不到 .env。請先建立，內容如下（三行，不要加引號）："
    Write-Host ""
    Write-Host "  MAAS_BASE_URL=https://你的端點/v1"
    Write-Host "  MAAS_API_KEY=你的金鑰"
    Write-Host "  MAAS_MODEL=模型名稱"
    Write-Host ""
    Write-Host "端點與模型名稱在華為雲 MaaS 主控台「在線推理 → API 呼叫」可以抄到。"
    exit 1
}

$env:PROVIDER = "maas"
if (-not $env:OLLAMA_VISION_MODEL) { $env:OLLAMA_VISION_MODEL = "qwen2.5vl:3b" }

Write-Host "PROVIDER = maas（華為雲模型負責聽懂條件，其餘由本機程式計算）"
Write-Host "首頁     http://127.0.0.1:8000"
Write-Host "我的券包 http://127.0.0.1:8000/coupons"
Write-Host ""

.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
