@echo off
rem Publie l'etat actuel du projet sur GitHub (branche main).
rem Usage : double-clic. Message de commit : .cache\message.txt (facultatif).
cd /d "%~dp0"
set "SRC=%cd%"
set "LOG=%SRC%\.cache\github.log"
set "WORK=%SRC%\.cache\depot_%RANDOM%"
echo Publication en cours... Journal : .cache\github.log
call :main > "%LOG%" 2>&1
echo FIN>> "%LOG%"
type "%LOG%" | findstr /C:"RESULTAT"
timeout /t 8 >nul
exit /b

:main
git clone --depth 20 https://amineibenayada@github.com/amineibenayada/tenderscope.git "%WORK%" || (echo RESULTAT clone impossible & exit /b 1)
cd /d "%WORK%"
git config user.name >nul || git config user.name "KHEBITI Abdelatif"
git config user.email >nul || git config user.email "amineibenayada@users.noreply.github.com"
git config core.autocrlf true
git config core.safecrlf false
set "RC=/njh /njs /ndl /nfl /np"
robocopy "%SRC%\app" app *.py /e /xd __pycache__ %RC%
robocopy "%SRC%\tests" tests /e /xd __pycache__ %RC%
robocopy "%SRC%\scripts" scripts *.py %RC%
robocopy "%SRC%\k8s" k8s /e %RC%
robocopy "%SRC%\infra" infra /e %RC%
robocopy "%SRC%\frontend" frontend /e /xd node_modules .next /xf next-env.d.ts *.tsbuildinfo .env.local %RC%
for %%d in (S4 S5 S6 S7) do robocopy "%SRC%\docs\%%d" docs\%%d /e %RC%
robocopy "%SRC%" . *.md *.cmd *.toml *.ini *.http requirements*.txt Dockerfile.* docker-compose*.yml .gitignore .dockerignore /xf TACHE.cmd QUOTA.cmd OLLAMA_SETUP.cmd %RC%
if exist app\api\models.py if exist app\models del app\api\models.py app\api\schemas.py app\api\database.py 2>nul
git add -A
echo --- controle : aucun fichier .env ni cle
git ls-files | findstr /R /C:"^\.env$" /C:"\.env\.local$" && (echo RESULTAT secret detecte, envoi annule & exit /b 1)
git grep --cached -I -l -E "AIza[0-9A-Za-z_-]{30}|AQ\.[0-9A-Za-z_-]{30}" && (echo RESULTAT cle detectee, envoi annule & exit /b 1)
git diff --cached --stat
git diff --cached --quiet && (echo RESULTAT rien de nouveau a publier & exit /b 0)
if exist "%SRC%\.cache\message.txt" (git commit -q -F "%SRC%\.cache\message.txt") else (git commit -q -m "chore: mise a jour du projet")
git push origin HEAD:main && (echo RESULTAT envoi reussi) || (echo RESULTAT envoi refuse)
exit /b 0
