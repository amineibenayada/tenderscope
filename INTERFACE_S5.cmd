@echo off
rem TenderScope - Seance 5 : demarre le backend FastAPI (port 8000) puis l'interface web (port 3000)
cd /d "%~dp0"
rem La version Docker occupe les memes ports : on l'arrete d'abord.
docker compose -f docker-compose.prod.yml stop backend frontend >nul 2>&1
if not exist .cache mkdir .cache
start "TenderScope API" powershell -NoExit -ExecutionPolicy Bypass -Command "cd '%~dp0'; $env:PYTHONUTF8='1'; $env:HF_HOME='%~dp0.cache\huggingface'; $env:HF_HUB_OFFLINE='1'; . .\.venv\Scripts\Activate.ps1; docker compose up -d qdrant db; python -m uvicorn app.api.main:app --port 8000"
cd frontend
if not exist node_modules\next (
  echo Installation des dependances de l'interface, une seule fois...
  call npm install --no-audit --no-fund > ..\.cache\npm_install.log 2>&1
)
start "" cmd /c "timeout /t 30 >nul & start chrome http://localhost:3000"
call npm run dev
pause
