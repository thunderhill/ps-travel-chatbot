@echo off
cd /d "%~dp0"
docker compose up -d
echo waiting for neo4j...
timeout /t 15 /nobreak >nul
".venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --port 8000 --reload
