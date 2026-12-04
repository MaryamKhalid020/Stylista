$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

function Step($msg) { Write-Host "`n=== $msg ===" -ForegroundColor Cyan }
function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" } }

try {
    Step "1/5 Python 3.12 virtual environment"
    Set-Location "$root\backend"
    if (-not (Test-Path ".venv312\Scripts\python.exe")) { py -3.12 -m venv .venv312; Check "Creating venv" }
    $py = "$root\backend\.venv312\Scripts\python.exe"

    Step "2/5 Backend packages (torch etc. - this can take 10-20 minutes)"
    & $py -m pip install --upgrade pip; Check "pip upgrade"
    & $py -m pip install -r requirements.txt; Check "pip install"

    Step "3/5 Database (SQL Server Express)"
    & $py init_db.py; Check "Database setup"

    Step "4/5 App packages (npm install)"
    Set-Location "$root\frontend"
    npm install; Check "npm install"

    Step "5/5 Windows Firewall (so your phone can reach this PC)"
    $rule = Get-NetFirewallRule -DisplayName "Stylista Dev" -ErrorAction SilentlyContinue
    if (-not $rule) {
        Write-Host "A Windows admin prompt will pop up - click Yes."
        Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-Command',`
            'New-NetFirewallRule -DisplayName "Stylista Dev" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8000,8081 -Profile Any'
    } else { Write-Host "Firewall rule already there." }

    Write-Host "`nSETUP DONE. Now double-click START.bat" -ForegroundColor Green
}
catch {
    Write-Host "`nSETUP STOPPED: $_" -ForegroundColor Red
}
