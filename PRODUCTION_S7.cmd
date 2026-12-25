@echo off
rem TenderScope - Seance 7 : pile de production dans Docker (interface, API, Qdrant, PostgreSQL)
cd /d "%~dp0"
if not exist .cache mkdir .cache
echo Arret des serveurs de developpement de ce projet (ports 3000 et 8000)...
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 3000,8000 -State Listen -ErrorAction SilentlyContinue | Select-Object -Expand OwningProcess -Unique | ForEach-Object { $p = Get-CimInstance Win32_Process -Filter \"ProcessId=$_\"; if ($p.CommandLine -match 'uvicorn app.api.main|tenderscope') { Stop-Process -Id $_ -Force } }"
docker info >nul 2>&1 || (echo Demarrez Docker Desktop, attendez Engine running, puis relancez. & pause & exit /b 1)
echo Construction et demarrage : 10 a 30 minutes la premiere fois, selon la connexion.
echo Journal : .cache\production.log
set BUILDKIT_PROGRESS=plain
docker compose -f docker-compose.prod.yml up --build -d > .cache\production.log 2>&1
echo code de sortie : %errorlevel% >> .cache\production.log
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml ps -a >> .cache\production.log 2>&1
docker image inspect tenderscope-backend:latest --format "taille image backend : {{.Size}}" >> .cache\production.log 2>&1
docker history tenderscope-backend:latest --format "{{.Size}} {{.CreatedBy}}" >> .cache\production.log 2>&1
echo FIN >> .cache\production.log
start chrome http://localhost:3000
echo Termine. Arret : docker compose -f docker-compose.prod.yml down
pause
