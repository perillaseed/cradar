# ============================================================
#  CRadar one-click deploy  (Windows PowerShell, ASCII-only)
#
#  TOKEN IS NEVER HARD-CODED. It is read in this order:
#    1) environment variable  $env:GH_TOKEN
#    2) a local git-ignored file  .gh_token  (one line, the token)
#    3) interactive prompt (hidden input)
#
#  Usage:
#    powershell -ExecutionPolicy Bypass -File deploy.ps1
# ============================================================

$ErrorActionPreference = "Continue"
$Root = $PSScriptRoot
Set-Location $Root

$REPO_USER = "perillaseed"
$REPO_NAME = "cradar"
$BRANCH    = "main"

function Line { Write-Host ("-" * 56) -ForegroundColor DarkGray }

Write-Host ""
Write-Host "  CRadar -> GitHub deploy" -ForegroundColor Cyan
Line

# ---------- resolve token WITHOUT committing it ----------
$GH_TOKEN = $env:GH_TOKEN
if ([string]::IsNullOrWhiteSpace($GH_TOKEN)) {
  $tokFile = Join-Path $Root ".gh_token"
  if (Test-Path $tokFile) {
    $GH_TOKEN = (Get-Content $tokFile -Raw).Trim()
  }
}
if ([string]::IsNullOrWhiteSpace($GH_TOKEN)) {
  Write-Host "Enter your GitHub token (input hidden, not saved to any tracked file):" -ForegroundColor Yellow
  $sec = Read-Host -AsSecureString
  $BSTR = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
  $GH_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringAuto($BSTR)
}
if ([string]::IsNullOrWhiteSpace($GH_TOKEN)) {
  Write-Host "[X] no token provided, abort." -ForegroundColor Red
  Read-Host "press Enter to exit"
  exit 1
}
# make sure the local token file is ignored so it can never be committed
Add-Content -Path (Join-Path $Root ".gitignore") -Value "`n.gh_token" -ErrorAction SilentlyContinue
git check-ignore .gh_token > $null 2>&1

$RemoteUrl = "https://${REPO_USER}:${GH_TOKEN}@github.com/${REPO_USER}/${REPO_NAME}.git"

# ---------- safety: refuse if a token is hard-coded in tracked files ----------
$hit = git grep -n "github_pat_\|ghp_" -- . ':(exclude)deploy.ps1' ':(exclude)deploy.sh' 2>$null
if ($hit) {
  Write-Host "[X] ABORT: a real token looks hard-coded in tracked files:" -ForegroundColor Red
  Write-Host $hit
  Write-Host "    Remove it from those files and commit the cleaned version first." -ForegroundColor Yellow
  Read-Host "press Enter to exit"
  exit 1
}

# ---------- git housekeeping ----------
git config --global --add safe.directory $Root 2>$null
if (-not (Test-Path (Join-Path $Root ".git"))) {
  Write-Host "[i] .git not found, initializing..." -ForegroundColor Yellow
  git init
}
git add -A 2>$null
# never stage a local token file even if present
git reset -q .gh_token 2>$null

$st = (git status --porcelain 2>$null | Out-String)
if ($st.Trim()) {
  git commit -m "CRadar deploy snapshot" 2>&1 | Out-Null
  Write-Host "[+] local commit created" -ForegroundColor Green
}

git remote remove origin 2>$null
git remote add origin $RemoteUrl
Write-Host "[+] remote set to github.com/${REPO_USER}/${REPO_NAME}" -ForegroundColor Green

Write-Host "[i] fetching remote (if any)..." -ForegroundColor Cyan
git fetch origin $BRANCH 2>&1 | Out-Null
# merge unrelated histories (the auto-generated README commit) if present
if (git rev-parse --verify "origin/$BRANCH" 2>$null) {
  git merge "origin/$BRANCH" --allow-unrelated-histories -m "merge: unrelated histories" 2>&1 | Out-Null
}

Write-Host "[i] pushing code to $BRANCH ..." -ForegroundColor Cyan
$pushOut = git push -u origin $BRANCH --force 2>&1 | Out-String
Write-Host $pushOut

if ($LASTEXITCODE -eq 0) {
  Write-Host "[OK] code pushed successfully" -ForegroundColor Green
} else {
  Write-Host "[X] code push failed. See output above." -ForegroundColor Red
  if ($pushOut -match "secret|token|credential|rule violation") {
    Write-Host "    -> looks like a SECRET was detected. Rotate the token and ensure" -ForegroundColor Yellow
    Write-Host "       no token is hard-coded in any committed file, then re-commit." -ForegroundColor Yellow
  }
}

# ---------- try to push CI workflow (needs 'workflows' permission) ----------
Write-Host "[i] trying to push CI workflow..." -ForegroundColor Cyan
git push origin "${BRANCH}:refs/heads/$BRANCH" --force 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
  Write-Host "[OK] CI workflow pushed." -ForegroundColor Green
} else {
  Write-Host "[!] workflow not pushed (token likely lacks 'workflows' permission)." -ForegroundColor Yellow
  Write-Host "    Code is still deployed. To add CI later: token -> repo permissions -> Workflows = read/write." -ForegroundColor Yellow
}

# ---------- scrub token out of local remote config ----------
git remote set-url origin "https://github.com/${REPO_USER}/${REPO_NAME}.git" 2>$null
Write-Host "[+] token removed from local remote config" -ForegroundColor Green

Line
Write-Host "  NEXT: enable GitHub Pages" -ForegroundColor Cyan
Write-Host "   repo -> Settings -> Pages -> Source = 'GitHub Actions' (NOT Jekyll)"
Write-Host "   wait 1-2 min, then open:"
Write-Host "     https://${REPO_USER}.github.io/${REPO_NAME}/index.html"
Write-Host "     https://${REPO_USER}.github.io/${REPO_NAME}/corridor.html"
Line
Write-Host "  TIP: rotate/delete this token on GitHub after use." -ForegroundColor DarkGray
Line
Read-Host "press Enter to exit"
