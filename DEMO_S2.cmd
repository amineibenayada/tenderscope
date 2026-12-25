@echo off
cd /d "%~dp0"
start "" chrome "http://localhost:6333/dashboard"
powershell -NoExit -ExecutionPolicy Bypass -Command "cd '%~dp0'; $env:PYTHONUTF8='1'; $env:HF_HOME='%~dp0.cache\huggingface'; . .\.venv\Scripts\Activate.ps1; docker compose up -d; docker compose ps"
