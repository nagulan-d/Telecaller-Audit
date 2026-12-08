# Start the Integrated Telecaller Audit System (FastAPI Backend + React Dashboard)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$ApiUrl = "http://127.0.0.1:8000"

$Python = "$Root\.venv\Scripts\python.exe"
$VenvExecutable = Get-Content "$Root\.venv\pyvenv.cfg" |
    Where-Object { $_ -match '^executable\s*=' } |
    Select-Object -First 1
if ($VenvExecutable -match '^executable\s*=\s*(.+)$' -and -not (Test-Path $Matches[1].Trim())) {
    $Python = (Get-Command python -ErrorAction Stop).Source
    $SitePackages = "$Root\.venv\Lib\site-packages"
    if (Test-Path $SitePackages) {
        if ($env:PYTHONPATH) {
            $env:PYTHONPATH = "$SitePackages$([IO.Path]::PathSeparator)$env:PYTHONPATH"
        } else {
            $env:PYTHONPATH = $SitePackages
        }
    }
    Write-Host "Virtual environment base Python is missing; using $Python with the existing project packages." -ForegroundColor Yellow
}

$BackendReady = $false
try {
    $Health = Invoke-RestMethod -Uri "$ApiUrl/api/health" -TimeoutSec 2
    $BackendReady = $Health.status -eq "ok"
} catch {
    $BackendReady = $false
}

if (-not $BackendReady) {
    $Listener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    if ($Listener) {
        throw "Port 8000 is occupied, but the Telecaller Audit API is not healthy. Stop the conflicting process and retry."
    }

    $LogDirectory = Join-Path $Root "data\logs"
    New-Item -ItemType Directory -Path $LogDirectory -Force | Out-Null
    $StdoutLog = Join-Path $LogDirectory "backend.stdout.log"
    $StderrLog = Join-Path $LogDirectory "backend.stderr.log"
    Write-Host "Starting Unified FastAPI Backend on $ApiUrl ..." -ForegroundColor Cyan
    $BackendProcess = Start-Process -FilePath $Python `
        -ArgumentList "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000" `
        -WorkingDirectory $Root `
        -RedirectStandardOutput $StdoutLog `
        -RedirectStandardError $StderrLog `
        -PassThru

    for ($Attempt = 0; $Attempt -lt 60; $Attempt++) {
        if ($BackendProcess.HasExited) {
            break
        }
        try {
            $Health = Invoke-RestMethod -Uri "$ApiUrl/api/health" -TimeoutSec 2
            if ($Health.status -eq "ok") {
                $BackendReady = $true
                break
            }
            Start-Sleep -Seconds 1
        } catch {
            Start-Sleep -Seconds 1
        }
    }

    if (-not $BackendReady) {
        $Details = ""
        if (Test-Path $StderrLog) {
            $Details = (Get-Content $StderrLog -Tail 30 | Out-String).Trim()
        }
        throw "Backend process $($BackendProcess.Id) did not become healthy. See $StderrLog. $Details"
    }
}

Write-Host "Backend API is healthy at $ApiUrl." -ForegroundColor Green

$DashboardUrl = "http://127.0.0.1:5173"
$DashboardReady = $false
try {
    $DashboardResponse = Invoke-WebRequest -UseBasicParsing -Uri $DashboardUrl -TimeoutSec 2
    $DashboardReady = $DashboardResponse.StatusCode -eq 200
} catch {
    $DashboardReady = $false
}

if ($DashboardReady) {
    Write-Host "Dashboard is already available at $DashboardUrl." -ForegroundColor Green
} else {
    Write-Host "Starting CallAudit AI Dashboard on http://localhost:5173 ..." -ForegroundColor Cyan
    Set-Location "$Root\dashboard"
    npm run dev
}
