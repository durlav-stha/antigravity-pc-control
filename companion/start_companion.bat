@echo off
setlocal
set "COMP_DIR=%~dp0"
if exist "%COMP_DIR%.venv\Scripts\pythonw.exe" (
    start "" "%COMP_DIR%.venv\Scripts\pythonw.exe" "%COMP_DIR%app.py" %*
) else (
    echo [ERROR] Companion .venv not found at "%COMP_DIR%.venv".
    exit /b 1
)
