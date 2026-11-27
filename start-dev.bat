@echo off
title HandWrite AI - Dev Mode
cd /d "%~dp0"

echo Starting FastAPI backend on http://127.0.0.1:8000 ...
start "HandWrite AI Backend" cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"

echo Starting Vite frontend on http://localhost:5173 ...
start "HandWrite AI Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"

timeout /t 3 /nobreak >nul
start http://localhost:5173
