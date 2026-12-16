# Démarrage Windows : powershell -ExecutionPolicy Bypass -File scripts\start.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

function Check($step) { if ($LASTEXITCODE -ne 0) { throw "Échec : $step" } }

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -3.12 -m venv .venv
    Check "création du venv (Python 3.12 requis)"
}

$requirementsHash = (Get-FileHash "backend\requirements.txt" -Algorithm SHA256).Hash
$requirementsStamp = ".venv\.requirements.sha256"
$needsInstall = $true
if (Test-Path $requirementsStamp) {
    $installedHash = (Get-Content $requirementsStamp -Raw).Trim()
    $needsInstall = $installedHash -ne $requirementsHash
} else {
    & .\.venv\Scripts\python.exe -c "import fastapi, uvicorn, sqlalchemy, alembic, pydantic, dotenv, reportlab, pytest, httpx" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $needsInstall = $false
        [System.IO.File]::WriteAllText((Join-Path (Get-Location) $requirementsStamp), $requirementsHash)
    }
}

if ($needsInstall) {
    Write-Host "Installation des dépendances Python..."
    & .\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r backend\requirements.txt
    Check "installation des dépendances"
    [System.IO.File]::WriteAllText((Join-Path (Get-Location) $requirementsStamp), $requirementsHash)
}

if (-not (Test-Path ".env")) {
    $bytes = New-Object byte[] 24
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $token = -join ($bytes | ForEach-Object { $_.ToString("x2") })
    $content = (Get-Content ".env.example" -Encoding UTF8) -replace "^PT_BRIDGE_TOKEN=$", "PT_BRIDGE_TOKEN=$token"
    [System.IO.File]::WriteAllLines((Join-Path (Get-Location) ".env"), $content)
    Write-Host ".env créé avec un jeton de pont aléatoire."
}

Write-Host "SmartHotel 360 : http://127.0.0.1:8000  (Swagger : /docs)"
Write-Host "1re connexion : admin, mot de passe dans data\admin_initial_password.txt"
.\.venv\Scripts\python.exe run.py
