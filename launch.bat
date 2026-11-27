@echo off
cd /d "%~dp0"

echo Starting CS2 Replay Tool...

REM -- Backend (uvicorn) in its own window
start "CS2 Backend" cmd /k ".venv\Scripts\activate.bat && uvicorn backend.main:app --host 127.0.0.1 --port 8000"

REM -- Frontend (Vite + Electron) in its own window
start "CS2 Frontend" cmd /k "cd frontend && npm run electron:dev"

echo Both processes started. Close their windows to stop them.
