@echo off
rem Verifie la pile de production : sondes, streaming, utilisateur non root, qualite et latence du moteur ONNX.
cd /d "%~dp0"
set "LOG=.cache\verif_production.log"
set "C=docker compose -f docker-compose.prod.yml"
echo Verification en cours, 1 a 4 minutes...
call :main > "%LOG%" 2>&1
type "%LOG%"
pause
exit /b

:main
echo === conteneurs
%C% ps
echo === sondes
curl.exe -s -w " [%%{http_code}]" http://127.0.0.1:8000/health/live
echo.
curl.exe -s -w " [%%{http_code}]" http://127.0.0.1:8000/health/ready
echo.
echo === utilisateur, attendu 10001
%C% exec -T backend id -u
%C% exec -T frontend id -u
echo === streaming SSE
curl.exe -s -N -X POST http://127.0.0.1:8000/api/v1/chat/stream -H "Content-Type: application/json" -d "@docs/S4/requete.json"
echo === question vide, attendu 422
curl.exe -s -o NUL -w "%%{http_code}" -X POST http://127.0.0.1:8000/api/v1/chat/stream -H "Content-Type: application/json" -d "{}"
echo.
echo === moteur ONNX sur le Golden Dataset
%C% run --rm --no-deps -v ./data:/app/data:ro backend python scripts/benchmark_onnx.py
echo === memoire
docker stats --no-stream --format "{{.Name}} {{.MemUsage}} {{.CPUPerc}}"
echo === metriques
curl.exe -s http://127.0.0.1:8000/api/v1/metrics
echo.
echo FIN
exit /b 0
