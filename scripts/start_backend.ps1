<#
.SYNOPSIS
    Starts the MediConnect FastAPI REST API service using Uvicorn.
#>

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$VenvUvicorn = Join-Path $ProjectRoot "venv\Scripts\uvicorn.exe"

if (-not (Test-Path $VenvUvicorn)) {
    Write-Error "Virtual environment not detected. Please run .\scripts\setup.ps1 first."
    exit 1
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Starting MediConnect FastAPI REST API                   " -ForegroundColor Cyan
Write-Host "  Interactive Swagger Docs: http://127.0.0.1:8000/docs    " -ForegroundColor Green
Write-Host "  Health Status:            http://127.0.0.1:8000/api/v1/health " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan

Set-Location (Join-Path $ProjectRoot "backend\fastapi_app")
& $VenvUvicorn main:app --host 127.0.0.1 --port 8000 --reload

