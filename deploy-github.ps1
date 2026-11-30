# 惠食通｜把程式推上 GitHub（部署第一步）
# 用法：
#   powershell -ExecutionPolicy Bypass -File deploy-github.ps1 -User 你的GitHub帳號
#   可選：-Repo 自訂repo名（預設 huishitong）、-DryRun 只看會做甚麼

param(
    [Parameter(Mandatory = $true)][string]$User,
    [string]$Repo = "huishitong",
    [switch]$DryRun
)

# git 會把提示寫到 stderr，不能當成致命錯誤
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    chcp 65001 > $null
} catch { }

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "找不到 git，請先安裝：winget install --id Git.Git -e"
    exit 1
}

$url = "https://github.com/$User/$Repo.git"
Write-Host "目標：$url"
Write-Host ""

if (-not $DryRun) {
    Write-Host "如果 repo 還未建立：先開 https://github.com/new（名稱 $Repo，不要勾 README）。"
    Read-Host "建好後按 Enter 繼續" | Out-Null
}

if ($DryRun) {
    Write-Host "[DryRun] 會執行："
    Write-Host "  git remote remove origin（如有）"
    Write-Host "  git remote add origin $url"
    Write-Host "  git push -u origin master"
    Write-Host "  git push origin v2"
    exit 0
}

# 先移除同名 remote（不存在也不會中斷）
$remotes = @(git remote 2>$null)
if ($remotes -contains "origin") {
    git remote remove origin 2>&1 | Out-Null
}
git remote add origin $url 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "設定 remote 失敗，請把上面的訊息貼給我。"
    exit 1
}
Write-Host "remote 已設定：origin -> $url"
Write-Host ""

Write-Host "推送 master（正式分支）⋯⋯"
git push -u origin master
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "推送失敗。最常見原因：未登入 GitHub。"
    Write-Host "方法一：安裝 Git Credential Manager（通常隨 Git 一起裝），重新執行會彈出瀏覽器授權。"
    Write-Host "方法二：用 Personal Access Token："
    Write-Host "  https://github.com/settings/tokens → Generate new token (classic) → 勾 repo"
    Write-Host "  然後執行："
    Write-Host "  git remote set-url origin https://${User}:<token>@github.com/$User/$Repo.git"
    Write-Host "  git push -u origin master"
    exit 1
}

Write-Host ""
Write-Host "推送 v2（開發分支，可選）⋯⋯"
git push origin v2

Write-Host ""
Write-Host "完成。下一步："
Write-Host "1. https://neon.tech 建 PostgreSQL，複製連線字串"
Write-Host "2. https://dashboard.render.com → New → Blueprint → 揀 $Repo"
Write-Host "3. 在 Render 填 DATABASE_URL 與 SECRET_KEY，按 Deploy"
Write-Host ""
Write-Host "詳細步驟：docs\部署_Render_Neon.md"
