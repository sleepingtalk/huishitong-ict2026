# 惠食通｜手機／同一個 Wi-Fi 測試版（綁定 0.0.0.0）
# 用法：powershell -ExecutionPolicy Bypass -File run-lan.ps1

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
Write-Host "MODEL    = $env:OLLAMA_MODEL"
Write-Host "VISION   = $env:OLLAMA_VISION_MODEL"
Write-Host ""

$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object {
        $_.IPAddress -notlike '127.*' -and
        $_.IPAddress -notlike '169.254.*' -and
        $_.IPAddress -notlike '172.1[7-9].*' -and
        $_.IPAddress -notlike '172.2*' -and
        $_.IPAddress -notlike '172.3[0-1].*'
    } |
    Select-Object -ExpandProperty IPAddress -Unique

Write-Host "電腦本機： http://127.0.0.1:8000"
Write-Host "我的券包： http://127.0.0.1:8000/coupons"
if ($ips) {
    Write-Host ""
    Write-Host "手機（同一個 Wi-Fi 或您手機的熱點）請開："
    foreach ($ip in $ips) {
        Write-Host ("  http://{0}:8000" -f $ip)
    }
    Write-Host ""
    Write-Host "不想打網址：電腦開 http://127.0.0.1:8000/qr ，用手機掃碼。"
}
Write-Host ""
Write-Host "第一次手機連不上，通常係 Windows 防火牆。以「管理員」身分開 PowerShell 執行一次："
Write-Host '  netsh advfirewall firewall add rule name="Huishitong 8000" dir=in action=allow protocol=TCP localport=8000'
Write-Host ""
Write-Host "注意：手機用 http://IP:8000 時，瀏覽器不會給定位（唔係 HTTPS）。"
Write-Host "要手機也用定位，請用 Cloudflare Tunnel（見 README 第 5 節）或部署到 Render。"
Write-Host ""

.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
