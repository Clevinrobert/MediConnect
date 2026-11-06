@echo off
set SCRIPT_DIR=%~dp0
set UVICORN_EXE=%SCRIPT_DIR%..\venv\Scripts\uvicorn.exe
set APP_DIR=%SCRIPT_DIR%..\backend\fastapi_app

echo ==========================================================
echo   Starting MediConnect FastAPI REST API
echo   Swagger UI Docs:  http://127.0.0.1:8000/docs
echo   Health Check:     http://127.0.0.1:8000/api/v1/health
echo ==========================================================

cd /d "%APP_DIR%"
"%UVICORN_EXE%" main:app --host 127.0.0.1 --port 8000 --reload
pause

