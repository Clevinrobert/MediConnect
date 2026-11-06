@echo off
set SCRIPT_DIR=%~dp0
set PYTHON_EXE=%SCRIPT_DIR%..\venv\Scripts\python.exe
set MANAGE_PY=%SCRIPT_DIR%..\backend\django_app\manage.py

echo ==========================================================
echo   Starting MediConnect Django Web Portal
echo   Portal URL:       http://127.0.0.1:8080/
echo   Django Admin:     http://127.0.0.1:8080/django-admin/
echo ==========================================================

"%PYTHON_EXE%" "%MANAGE_PY%" runserver 127.0.0.1:8080
pause

