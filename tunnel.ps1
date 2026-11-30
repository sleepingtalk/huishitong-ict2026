# 惠食通｜手機外部測試（Cloudflare 快速通道，HTTPS）
# 前提：另一個視窗已跑 run.ps1 或 run-lan.ps1（本機 8000 有服務）
# 用法：powershell -ExecutionPolicy Bypass -File tunnel.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    chcp 65001 > $null
} catch { }

$exe = Join-Path $PSScriptRoot "tools\cloudflared.exe"
if (-not (Test-Path $exe)) {
    New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot "tools") | Out-Null
    Write-Host "第一次使用，正在下載 cloudflared（約 53MB，不需要管理員權限）⋯⋯"
    Invoke-WebRequest -UseBasicParsing -TimeoutSec 600 `
        -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" `
        -OutFile $exe
}

Write-Host ""
Write-Host "正在開啟對外通道。下面的 https://xxxx.trycloudflare.com 就是手機用的網址。"
Write-Host "手機開這個網址，定位功能才可用（因為係真正的 HTTPS）。"
Write-Host "通道每次重開都會換網址；按 Ctrl+C 即可關閉。"
Write-Host ""

& $exe tunnel --url http://127.0.0.1:8000 --no-autoupdate
