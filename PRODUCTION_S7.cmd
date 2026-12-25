@echo off
rem TenderScope - Seance 7 : pile de production dans Docker (interface, API, Qdrant, PostgreSQL)
rem Fermez d'abord les fenetres de INTERFACE_S5 / API_S4 : elles occupent les ports 3000 et 8000.
cd /d "%~dp0"
if not exist .cache mkdir .cache
echo Construction et demarrage : 10 a 30 minutes la premiere fois, selon la connexion.
echo Journal : .cache\production.log
docker compose -f docker-compose.prod.yml up --build -d > .cache\production.log 2>&1
echo code de sortie : %errorlevel% >> .cache\production.log
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml ps >> .cache\production.log 2>&1
docker image inspect tenderscope-backend:latest --format "taille image backend : {{.Size}}" >> .cache\production.log 2>&1
start chrome http://localhost:3000
docker compose -f docker-compose.prod.yml run --rm --no-deps -v ./data:/app/data:ro backend python scripts/benchmark_onnx.py > .cache\benchmark_onnx.log 2>&1
echo Termine. Vous pouvez fermer cette fenetre.
pause
