@echo off
title HandWrite AI - Local Studio
cd /d "%~dp0"

echo ============================================
echo   HandWrite AI - Starting Local Studio
echo ============================================

if not exist "backend\.venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found. Running setup.bat...
    call setup.bat
    if errorlevel 1 exit /b 1
)

if not exist "frontend\dist\index.html" (
    echo [INFO] Building frontend production bundle...
    pushd frontend
    if not exist "node_modules" call npm install
    call npm run build
    popd
    if errorlevel 1 (
        echo [ERROR] Frontend build failed.
        pause
        exit /b 1
    )
)

echo [INFO] Starting HandWrite AI server on http://127.0.0.1:8000 ...
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"

cd /d "%~dp0backend"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
