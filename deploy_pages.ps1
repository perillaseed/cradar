# deploy_pages.ps1 - Publish the web/ folder to the gh-pages branch (GitHub Pages)
# This does NOT need the 'workflows' token permission. It only needs Contents RW.
# Why: the site entry (index.html) lives in web/, not in repo root. GitHub Pages
#      serves the repo root by default, so root has no index.html -> it shows
#      README.md and corridor.html 404s. Publishing web/ as the gh-pages branch
#      root fixes both.
#
# Usage (token via env var, recommended):
#   $env:GH_TOKEN = "your_token"
#   powershell -ExecutionPolicy Bypass -File deploy_pages.ps1
#
# Or put the token in a local .gh_token file (already gitignored) and run.

$ErrorActionPreference = "Stop"

# ---- 1. resolve token (never hardcode) ----
$token = $env:GH_TOKEN
if (-not $token) {
  $tf = Join-Path $PSScriptRoot ".gh_token"
  if (Test-Path $tf) { $token = (Get-Content $tf -Raw).Trim() }
}
if (-not $token) {
  $sec = Read-Host "Paste a token with Contents RW (github_pat_...) " -AsSecureString
  $token = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
    [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
}
if (-not $token) { Write-Host "[X] no token" -ForegroundColor Red; exit 1 }

$REPO = "perillaseed/cradar"
$BRANCH = "gh-pages"
$Prefix = "web"

Set-Location $PSScriptRoot
git config --global --add safe.directory "$PSScriptRoot" 2>$null

# ---- 2. safety scan: refuse if a real token leaked into tracked files ----
$hit = git grep -nE "github_pat_[A-Za-z0-9_]{20,}|ghp_[A-Za-z0-9]{36}" HEAD 2>$null
if ($hit) {
  Write-Host "[X] a token looks committed in history. Rotate it and clean history first." -ForegroundColor Red
  Write-Host $hit
  exit 1
}

# ---- 3. make sure web/ has index.html ----
if (-not (Test-Path (Join-Path $Prefix "index.html"))) {
  Write-Host "[X] $Prefix/index.html not found" -ForegroundColor Red; exit 1
}

# ---- 4. split web/ into a detached branch, then force push to gh-pages ----
Write-Host "[i] building $BRANCH from '$Prefix/' ..." -ForegroundColor Cyan
git fetch origin 2>$null | Out-Null

# clean any prior temp split branch
git branch -D pages-split 2>$null | Out-Null

# subtree split: rewrite web/ as branch root
git subtree split --prefix=$Prefix -b pages-split
if ($LASTEXITCODE -ne 0) {
  Write-Host "[X] subtree split failed" -ForegroundColor Red; exit 1
}

$remote = "https://$token@github.com/$REPO.git"
git remote rm pages-remote 2>$null | Out-Null
git remote add pages-remote $remote

Write-Host "[i] pushing pages-split -> origin/$BRANCH ..." -ForegroundColor Cyan
$out = git push pages-remote "pages-split:refs/heads/$BRANCH" --force 2>&1 | Out-String
Write-Host $out

# ---- 5. cleanup: drop token from remote, drop temp branch ----
git remote rm pages-remote 2>$null | Out-Null
git branch -D pages-split 2>$null | Out-Null

if ($out -match "gh-pages|->|new branch|updated") {
  Write-Host "[OK] gh-pages branch published." -ForegroundColor Green
  Write-Host ""
  Write-Host "  NEXT (one time): repo -> Settings -> Pages -> Build and deployment" -ForegroundColor Yellow
  Write-Host "    Source = 'Deploy from a branch'" -ForegroundColor Yellow
  Write-Host "    Branch = gh-pages   Folder = / (root)   -> Save" -ForegroundColor Yellow
  Write-Host "  wait 1-2 min, then open:" -ForegroundColor Yellow
  Write-Host "    https://perillaseed.github.io/cradar/index.html" -ForegroundColor Green
  Write-Host "    https://perillaseed.github.io/cradar/corridor.html" -ForegroundColor Green
} else {
  Write-Host "[!] push may have failed (network?). Retry, or set a proxy:" -ForegroundColor Yellow
  Write-Host '    git config --global http.proxy http://127.0.0.1:7897'
  Write-Host '    then re-run this script.'
}

Write-Host ""
Write-Host "  TIP: rotate the token after use if it was ever pasted in chat." -ForegroundColor DarkGray
Read-Host "Press Enter to exit"
