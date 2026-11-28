@echo off
title HandWrite AI - Setup Dependencies
cd /d "%~dp0"

echo ============================================
echo   HandWrite AI - Installing Dependencies
echo ============================================

if not exist "backend\.venv\Scripts\python.exe" (
    echo [1/3] Creating Python virtual environment...
    if exist "backend\.python312\cpython-3.12.16-windows-x86_64-none\python.exe" (
        backend\.python312\cpython-3.12.16-windows-x86_64-none\python.exe -m venv backend\.venv
    ) else if exist "D:\Python312\python.exe" (
        D:\Python312\python.exe -m venv backend\.venv
    ) else (
        python -m venv backend\.venv
    )
)

echo [2/3] Installing Python backend packages...
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install Python requirements.
    pause
    exit /b 1
)

echo [3/3] Installing and building React frontend...
pushd frontend
call npm install
call npm run build
popd

echo.
echo Setup complete! Double-click start.bat to launch HandWrite AI.
pause
