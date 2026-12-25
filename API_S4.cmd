@echo off
rem TenderScope - Seance 4 : lance l'API FastAPI puis ouvre Swagger (http://localhost:8000/docs)
cd /d "%~dp0"
rem La version Docker occupe les memes ports : on l'arrete d'abord.
docker compose -f docker-compose.prod.yml stop backend frontend >nul 2>&1
start "" cmd /c "timeout /t 25 >nul & start chrome http://localhost:8000/docs"
powershell -NoExit -ExecutionPolicy Bypass -Command "cd '%~dp0'; $env:PYTHONUTF8='1'; $env:HF_HOME='%~dp0.cache\huggingface'; $env:HF_HUB_OFFLINE='1'; . .\.venv\Scripts\Activate.ps1; docker compose up -d; python -m uvicorn app.api.main:app --port 8000"
