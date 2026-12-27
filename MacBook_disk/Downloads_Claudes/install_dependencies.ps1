#Requires -Version 5.1
<#
.SYNOPSIS
  Install Python, Node, and Playwright dependencies for Claudes projects.

.EXAMPLE
  .\install_dependencies.ps1

.EXAMPLE
  .\install_dependencies.ps1 -Root "/Users/sandeepjain/Downloads/Claudes" -SkipNode
#>
[CmdletBinding()]
param(
    [string] $Root = "/Users/sandeepjain/Downloads/Claudes",
    [switch] $SkipNode,
    [switch] $SkipPlaywrightBrowsers,
    [switch] $IncludeInternshipRunner
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-Step {
    param([string] $Message)
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Write-Ok {
    param([string] $Message)
    Write-Host "OK  $Message" -ForegroundColor Green
}

function Write-Warn {
    param([string] $Message)
    Write-Host "WARN $Message" -ForegroundColor Yellow
}

function Write-Err {
    param([string] $Message)
    Write-Host "ERR $Message" -ForegroundColor Red
}

function Test-CommandExists {
    param([string] $Name)
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Invoke-PythonProjectInstall {
    param(
        [string] $Label,
        [string] $ProjectDir,
        [string] $RequirementsFile = "requirements.txt"
    )

    $reqPath = Join-Path $ProjectDir $RequirementsFile
    if (-not (Test-Path $reqPath)) {
        Write-Warn "Skipping $Label -- not found: $reqPath"
        return
    }

    Write-Step "pip install: $Label"
    Push-Location $ProjectDir
    try {
        & $python -m pip install -r $RequirementsFile
        if ($LASTEXITCODE -ne 0) { throw "pip failed for $Label (exit $LASTEXITCODE)" }
        Write-Ok $Label
    }
    finally {
        Pop-Location
    }
}

function Invoke-NodeProjectInstall {
    param(
        [string] $Label,
        [string] $ProjectDir
    )

    $pkgPath = Join-Path $ProjectDir "package.json"
    if (-not (Test-Path $pkgPath)) {
        Write-Warn "Skipping $Label -- no package.json"
        return
    }

    Write-Step "npm install: $Label"
    Push-Location $ProjectDir
    try {
        & npm install
        if ($LASTEXITCODE -ne 0) { throw "npm failed for $Label (exit $LASTEXITCODE)" }
        Write-Ok $Label
    }
    finally {
        Pop-Location
    }
}

Write-Host "Claudes dependency installer" -ForegroundColor White
Write-Host "Root: $Root"

if (-not (Test-Path $Root)) {
    throw "Root folder not found: $Root"
}

# --- Prerequisites ---
Write-Step "Checking prerequisites"

if (-not (Test-CommandExists "python")) {
    throw "Python not found on PATH. Install Python 3 and re-open the terminal."
}

$python = (Get-Command python).Source
$pyVersion = & python --version 2>&1
Write-Ok "Python: $pyVersion ($python)"

& python -m pip --version | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "pip is not available. Run: python -m ensurepip --upgrade"
}
Write-Ok "pip is available"

if (-not $SkipNode) {
    if (-not (Test-CommandExists "node")) {
        throw "Node.js not found on PATH. Install Node.js or pass -SkipNode."
    }
    if (-not (Test-CommandExists "npm")) {
        throw "npm not found on PATH. Install Node.js or pass -SkipNode."
    }
    Write-Ok "Node: $(node --version)"
    Write-Ok "npm:  $(npm --version)"
}

Write-Step "Upgrading pip"
& python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed (exit $LASTEXITCODE)" }

# --- Python projects ---
$pythonProjects = @(
    @{ Label = "StaffingUSA";                  Path = Join-Path $Root "Jobs/StaffingUSA" },
    @{ Label = "IASGovt";                      Path = Join-Path $Root "IASGovt" },
    @{ Label = "investment";                   Path = Join-Path $Root "investment" },
    @{ Label = "Scrape_aishe";                 Path = Join-Path $Root "SmallNotFrequent\Scrape_aishe" },
    @{ Label = "CVL-ScraperLinkedIn_SendMails";Path = Join-Path $Root "Jobs/CVL-ScraperLinkedIn_SendMails" },
    @{ Label = "zeroclone";                    Path = Join-Path $Root "zeroclone" }
)

foreach ($project in $pythonProjects) {
    if (-not (Test-Path $project.Path)) {
        Write-Warn "Skipping $($project.Label) -- folder not found: $($project.Path)"
        continue
    }
    Invoke-PythonProjectInstall -Label $project.Label -ProjectDir $project.Path
}

if ($IncludeInternshipRunner) {
    $internPath = Join-Path $Root "investment\internship_runner"
    if (Test-Path $internPath) {
        Invoke-PythonProjectInstall -Label "investment\internship_runner" -ProjectDir $internPath
    }
    else {
        Write-Warn "Skipping internship_runner -- folder not found"
    }
}

# --- Node project ---
if (-not $SkipNode) {
    $aishePath = Join-Path $Root "SmallNotFrequent\Scrape_aishe"
    if (Test-Path $aishePath) {
        Invoke-NodeProjectInstall -Label "Scrape_aishe" -ProjectDir $aishePath
    }
    else {
        Write-Warn "Skipping Scrape_aishe npm -- folder not found"
    }
}

# --- Playwright browsers (one global install) ---
if (-not $SkipPlaywrightBrowsers) {
    Write-Step "Installing Playwright browsers"
    & python -m playwright install chromium firefox
    if ($LASTEXITCODE -ne 0) { throw "playwright install failed (exit $LASTEXITCODE)" }
    Write-Ok "Playwright browsers installed"
}

Write-Host ""
Write-Host "All dependency installs finished." -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor White
Write-Host "  1. Update hardcoded paths if needed"
Write-Host "  2. Set env vars if needed:"
Write-Host "       `$env:NVIDIA_KEYS_DIR = `"$Root\nvidia_keys`""
Write-Host "       `$env:EMAIL_CONFIG_FILE = `"$Root\EmailJson\email_config.json`""
Write-Host "  3. Smoke test:"
Write-Host "       cd `"$Root\IASGovt`""
Write-Host "       python scrape_india_govt_contacts.py --help"
