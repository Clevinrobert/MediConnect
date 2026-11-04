<#
.SYNOPSIS
    Starts the MediConnect Django Web Application development server.
#>

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$VenvPython = Join-Path $ProjectRoot "venv\Scripts\python.exe"
$ManagePy = Join-Path $ProjectRoot "backend\django_app\manage.py"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Virtual environment not detected. Please run .\scripts\setup.ps1 first."
    exit 1
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Starting MediConnect Django Web Application             " -ForegroundColor Cyan
Write-Host "  Portal URL:       http://127.0.0.1:8080/                " -ForegroundColor Green
Write-Host "  Django Admin:     http://127.0.0.1:8080/django-admin/   " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan

Set-Location (Join-Path $ProjectRoot "backend\django_app")
& $VenvPython "$ManagePy" runserver 127.0.0.1:8080

