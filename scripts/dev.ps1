# Starts the whole app on this computer: the backend on port 8000 and the web page on port 3000. Ctrl+C stops both.
#
#   powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 -Practice     scripted answers, needs no key
#   powershell -ExecutionPolicy Bypass -File scripts\dev.ps1               the real models, with the keys from .env
#
# It always uses the local SQLite file twiggy.db, also when .env has a Postgres address.
param([switch]$Practice)
$ErrorActionPreference = "Stop"

$root = Split-Path $PSScriptRoot
$frontend = Join-Path $root "frontend"
$python = Join-Path $root ".venv\Scripts\python.exe"

# ---------- Is everything there? ----------

if (-not (Test-Path $python)) {
    throw "No Python environment yet. In the project folder: python -m venv .venv, then .venv\Scripts\pip install -r requirements.txt"
}
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw "Node.js is missing: https://nodejs.org" }
foreach ($port in 8000, 3000) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port is in use. Stop the program that uses it, maybe an earlier run of this script, and try again."
    }
}
if (-not (Test-Path (Join-Path $frontend "node_modules"))) {
    Write-Host "First start: installing the packages of the web page. This takes a minute."
    & npm.cmd --prefix $frontend ci
    if ($LASTEXITCODE -ne 0) { throw "npm could not install the packages." }
}

# ---------- Settings: only for the two programs. The old values come back at the end. ----------

$settings = @{
    DATABASE_URL         = "sqlite:///./twiggy.db"
    GENIE_FAKE_MODEL     = $(if ($Practice) { "1" } else { "0" })
    SIMULATOR_SPEED      = "12"  # one minute of an order takes 5 seconds
    PORT                 = ""    # both programs get their port below
    NEXT_PUBLIC_API_URL  = "http://127.0.0.1:8000"
    NEXT_PUBLIC_MOCK     = "0"
}
$before = @{}
foreach ($name in $settings.Keys) {
    $before[$name] = [Environment]::GetEnvironmentVariable($name)
    [Environment]::SetEnvironmentVariable($name, $settings[$name])
}

# ---------- Start ----------

$backend = $null
try {
    Push-Location $root
    & $python -m app.seed
    Pop-Location
    if ($LASTEXITCODE -ne 0) { throw "The local database could not be prepared. The reason is above." }

    $arguments = "-m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log"
    $backend = Start-Process $python $arguments -WorkingDirectory $root -NoNewWindow -PassThru

    Write-Host "Starting the backend."
    $ready = $false
    foreach ($try in 1..120) {
        if ($backend.HasExited) { throw "The backend stopped. The reason is above." }
        try {
            Invoke-WebRequest "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 2 | Out-Null
            $ready = $true
            break
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ready) { throw "The backend did not answer within a minute." }

    Write-Host ""
    Write-Host "  Open http://localhost:3000 and press 'Try the demo'." -ForegroundColor Green
    if ($Practice) { Write-Host "  Practice mode: scripted answers, no language model." }
    else { Write-Host "  Real models: every message uses some of the free daily quota." }
    Write-Host "  Ctrl+C stops everything."
    Write-Host ""

    # Not "npm run dev": npm is a batch file, and Windows would ask "Terminate batch job (Y/N)?" after Ctrl+C.
    & node.exe (Join-Path $frontend "node_modules\next\dist\bin\next") dev $frontend --port 3000
} finally {
    # /T also stops the programs that it started itself.
    if ($backend -and -not $backend.HasExited) { & taskkill.exe /T /F /PID $backend.Id | Out-Null }
    foreach ($name in $before.Keys) { [Environment]::SetEnvironmentVariable($name, $before[$name]) }
}
