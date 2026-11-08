<#
.SYNOPSIS
    MediConnect - Foundation Infrastructure Setup Script
.DESCRIPTION
    Automates local environment provisioning, virtual environment creation,
    dependency installation, environment validation, database migration, and role seeding.
#>

[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  MediConnect: Local Development Infrastructure Setup    " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Resolve project directories
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
Set-Location $ProjectRoot
Write-Host "[+] Project Root: $ProjectRoot" -ForegroundColor Gray

# 2. Check Python availability
Write-Host "`n[1/6] Verifying Python runtime..." -ForegroundColor Yellow
$PythonCmd = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    $PythonCmd = "py"
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $PythonCmd = "python"
} else {
    Write-Error "Python is not installed or not in PATH. Please install Python 3.10+ from python.org."
}

$PyVer = & $PythonCmd --version 2>&1
Write-Host "    Found Python: $PyVer (Command: $PythonCmd)" -ForegroundColor Green

# 3. Provision Virtual Environment
Write-Host "`n[2/6] Configuring virtual environment (venv)..." -ForegroundColor Yellow
$VenvDir = Join-Path $ProjectRoot "venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "    Creating virtual environment at $VenvDir..." -ForegroundColor Gray
    & $PythonCmd -m venv "$VenvDir"
    if (-not (Test-Path $VenvPython)) {
        Write-Error "Failed to initialize virtual environment."
    }
    Write-Host "    Virtual environment created successfully." -ForegroundColor Green
} else {
    Write-Host "    Virtual environment already exists." -ForegroundColor Green
}

# 4. Install Dependencies
Write-Host "`n[3/6] Installing dependencies from backend\requirements.txt..." -ForegroundColor Yellow
$ReqFile = Join-Path $ProjectRoot "backend\requirements.txt"
& $VenvPython -m pip install --upgrade pip --quiet
& $VenvPython -m pip install -r "$ReqFile"
Write-Host "    Dependencies installed successfully." -ForegroundColor Green

# 5. Environment Configuration File (.env)
Write-Host "`n[4/6] Verifying environment configuration..." -ForegroundColor Yellow
$EnvFile = Join-Path $ProjectRoot ".env"
$EnvExample = Join-Path $ProjectRoot ".env.example"

if (-not (Test-Path $EnvFile)) {
    Write-Host "    .env not found. Generating from .env.example..." -ForegroundColor Gray
    Copy-Item $EnvExample $EnvFile
    Write-Host "    Created .env. Please update with your local MySQL credentials if needed." -ForegroundColor Green
} else {
    Write-Host "    .env file exists." -ForegroundColor Green
}

# 6. Database Connectivity Check
Write-Host "`n[5/6] Checking database connectivity..." -ForegroundColor Yellow
$DbCheckScript = @"
import os, sys
sys.path.insert(0, r'$ProjectRoot\backend')
from shared.database.connection import check_db_connection
is_ok, msg, meta = check_db_connection()
print(f'STATUS:{is_ok}|ENGINE:{meta.get(\"engine\")}|MSG:{msg}')
"@

$DbResult = & $VenvPython -c $DbCheckScript 2>&1
Write-Host "    Database Check: $DbResult" -ForegroundColor Gray

# 7. Apply Django Migrations & Seed Roles
Write-Host "`n[6/6] Synchronizing database schema and seeding roles..." -ForegroundColor Yellow
$ManagePy = Join-Path $ProjectRoot "backend\django_app\manage.py"
& $VenvPython "$ManagePy" migrate
& $VenvPython "$ManagePy" seed_roles

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host "  MediConnect Setup Complete! Next Steps:                " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "1. Start Django Web Portal (Terminal 1):" -ForegroundColor Cyan
Write-Host "   .\scripts\start_django.ps1" -ForegroundColor White
Write-Host "   Access portal at: http://127.0.0.1:8080/`n" -ForegroundColor Gray

Write-Host "2. Start FastAPI REST Service (Terminal 2):" -ForegroundColor Cyan
Write-Host "   .\scripts\start_backend.ps1" -ForegroundColor White
Write-Host "   Access Swagger UI at: http://127.0.0.1:8000/docs`n" -ForegroundColor Gray

Write-Host "3. Run Automated Tests:" -ForegroundColor Cyan
Write-Host "   .\venv\Scripts\pytest -v" -ForegroundColor White

