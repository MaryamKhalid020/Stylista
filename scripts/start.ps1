$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

$cfg = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | Select-Object -First 1
$ip = @($cfg.IPv4Address.IPAddress)[0]
if (-not $ip) { $ip = Read-Host "Could not detect your Wi-Fi IP. Type it (run ipconfig to see it)" }
Write-Host "This PC's Wi-Fi IP: $ip" -ForegroundColor Cyan

$envLine = "EXPO_PUBLIC_API_URL=http://${ip}:8000"
$envFile = "$root\frontend\.env.local"
$ipChanged = -not (Test-Path $envFile) -or ((Get-Content $envFile -Raw).Trim() -ne $envLine)
Set-Content -Path $envFile -Value $envLine -Encoding ascii

# Keep bcrypt compatible with passlib (newer bcrypt breaks sign-up)
& "$root\backend\.venv312\Scripts\python.exe" -m pip install -q "bcrypt==4.0.1" torchvision scipy faster-whisper

# Make sure new database tables exist (safe to run every time)
Push-Location "$root\backend"; & "$root\backend\.venv312\Scripts\python.exe" init_db.py | Out-Null; Pop-Location

# Backend in its own window (skip if already running)
if (-not (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)) {
Start-Process powershell -ArgumentList '-NoExit','-Command',`
    "Set-Location '$root\backend'; `$host.UI.RawUI.WindowTitle='Stylista BACKEND - keep open'; .\.venv312\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000 --loop asyncio:SelectorEventLoop --timeout-keep-alive 30"
} else { Write-Host "Backend already running." }

Write-Host "Backend starting at http://${ip}:8000  (check http://localhost:8000/health in a browser)"
Write-Host "Starting the app... scan the QR code with Expo Go (Android) or the Camera app (iPhone).`n" -ForegroundColor Green

Set-Location "$root\frontend"
# New app packages (e.g. expo-audio for voice input) are installed once
if (-not (Test-Path "node_modules\expo-audio")) { Write-Host "Installing new app packages..."; npm install --no-audit --no-fund }
$env:REACT_NATIVE_PACKAGER_HOSTNAME = $ip
# Expo sign-in via access token (the browser/Google login is broken on Windows)
$tokFile = "$root\frontend\.expo-token"
if (-not (Test-Path $tokFile)) {
    Write-Host "`nOne-time step for iPhone: make an Expo access token." -ForegroundColor Yellow
    Write-Host "1) Open https://expo.dev/settings/access-tokens (signed in as your account)"
    Write-Host "2) Click Create token, name it Stylista, copy it"
    $t = Read-Host "3) Right-click here to paste the token, then press Enter"
    Set-Content -Path $tokFile -Value $t.Trim() -Encoding ascii
}
$env:EXPO_TOKEN = (Get-Content $tokFile -Raw).Trim()
npx expo whoami
if ($ipChanged) { npx expo start --clear --go } else { npx expo start --go }
