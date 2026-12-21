@echo off
setlocal
set "ROOT_DIR=%~dp0"
if exist "%ROOT_DIR%start_kumari.bat" (
    call "%ROOT_DIR%start_kumari.bat" %*
    exit /b %ERRORLEVEL%
)
if exist "%ROOT_DIR%companion\.venv\Scripts\pythonw.exe" (
    start "" "%ROOT_DIR%companion\.venv\Scripts\pythonw.exe" "%ROOT_DIR%companion\app.py" %*
) else (
    echo [ERROR] Kumari virtual environment not found. Run install.ps1 first.
    exit /b 1
)
