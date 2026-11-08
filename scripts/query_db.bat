@echo off
set SCRIPT_DIR=%~dp0
set PYTHON_EXE=%SCRIPT_DIR%..\venv\Scripts\python.exe
set QUERY_PY=%SCRIPT_DIR%query_db.py

if not exist "%PYTHON_EXE%" (
    echo [ERROR] Virtual environment not found at %PYTHON_EXE%
    pause
    exit /b 1
)

"%PYTHON_EXE%" "%QUERY_PY%" %*

