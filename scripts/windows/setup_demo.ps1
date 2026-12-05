# ==============================================================================
# TenderScope - Installation et démo S2 en une commande (Windows / PowerShell)
#   powershell -NoExit -ExecutionPolicy Bypass -File scripts\windows\setup_demo.ps1
# Étapes : Python -> Docker -> Qdrant + PostgreSQL -> dépendances -> données BOAMP
#          -> ingestion -> recherches de démo -> benchmark -> préparation S3
# Journal complet : setup_log.txt (à la racine du projet)
# ==============================================================================
$ErrorActionPreference = "Continue"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root
$Log = Join-Path $Root "setup_log.txt"
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
# Caches dans le dossier du projet
$Cache = Join-Path $Root ".cache"
New-Item -ItemType Directory -Force -Path (Join-Path $Cache "tmp") | Out-Null
$env:PIP_CACHE_DIR = Join-Path $Cache "pip"
$env:HF_HOME = Join-Path $Cache "huggingface"
$env:TEMP = Join-Path $Cache "tmp"
$env:TMP = $env:TEMP
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Step($msg) {
    $line = "`n===== [$(Get-Date -Format 'HH:mm:ss')] $msg ====="
    Write-Host $line -ForegroundColor Cyan
    Add-Content -Path $Log -Value $line -Encoding UTF8
}
function Note($msg) {
    Write-Host $msg
    Add-Content -Path $Log -Value $msg -Encoding UTF8
}
function Run($exe, [string[]]$argList) {
    Note ("> " + $exe + " " + ($argList -join " "))
    & $exe @argList 2>&1 | ForEach-Object { $s = "$_"; Write-Host $s; Add-Content -Path $Log -Value $s -Encoding UTF8 }
    $code = $LASTEXITCODE
    Note "(code de sortie : $code)"
    return $code
}

"TenderScope - journal d'installation du $(Get-Date)" | Set-Content -Path $Log -Encoding UTF8

# ---------- 1. Python 3.11 / 3.12 ----------
Step "1/9 Recherche de Python 3.11 ou 3.12"
$Py = $null
foreach ($v in @("3.11", "3.12")) {
    try { $out = & py "-$v" --version 2>&1; if ($LASTEXITCODE -eq 0) { $Py = @("py", "-$v"); Note "Trouvé : $out"; break } } catch {}
}
if (-not $Py) {
    Note "Python 3.11/3.12 introuvable : installation de Python 3.11 via winget (source officielle)."
    Run "winget" @("install", "-e", "--id", "Python.Python.3.11", "--silent", "--accept-package-agreements", "--accept-source-agreements") | Out-Null
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    try { $out = & py -3.11 --version 2>&1; if ($LASTEXITCODE -eq 0) { $Py = @("py", "-3.11"); Note "Installé : $out" } } catch {}
}
if (-not $Py) { Note "ECHEC : Python 3.11 indisponible. Arrêt."; exit 1 }

# ---------- 2. Docker Desktop ----------
Step "2/9 Démarrage de Docker Desktop"
foreach ($bin in @("$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin", "C:\Program Files\Docker\Docker\resources\bin")) {
    if ((Test-Path $bin) -and -not (Get-Command docker -ErrorAction SilentlyContinue)) { $env:Path = "$bin;$env:Path" }
}
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    foreach ($dd in @("$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe", "C:\Program Files\Docker\Docker\Docker Desktop.exe")) {
        if (Test-Path $dd) { Start-Process $dd; Note "Docker Desktop lancé ($dd), attente du moteur..."; break }
    }
    $ok = $false
    for ($i = 0; $i -lt 60; $i++) { Start-Sleep -Seconds 5; docker info *> $null; if ($LASTEXITCODE -eq 0) { $ok = $true; break } }
    if (-not $ok) { Note "ECHEC : le moteur Docker ne répond pas après 5 minutes. Ouvrez Docker Desktop puis relancez."; exit 1 }
}
Note "Docker est prêt."

# ---------- 3. Qdrant + PostgreSQL ----------
Step "3/9 Démarrage de Qdrant et PostgreSQL (docker compose)"
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Note ".env créé à partir de .env.example" }
Run "docker" @("compose", "up", "-d") | Out-Null
for ($i = 0; $i -lt 24; $i++) {
    Start-Sleep -Seconds 5
    $ps = docker compose ps --format "{{.Name}} {{.Health}}" 2>$null
    if (($ps -match "tenderscope_qdrant healthy") -and ($ps -match "tenderscope_db healthy")) { break }
}
Run "docker" @("compose", "ps") | Out-Null

# ---------- 4. Environnement Python ----------
Step "4/9 Environnement virtuel et dépendances (quelques minutes : PyTorch)"
if (-not (Test-Path ".venv\Scripts\python.exe")) { Run $Py[0] @($Py[1], "-m", "venv", ".venv") | Out-Null }
$VPy = Join-Path $Root ".venv\Scripts\python.exe"
Run $VPy @("-m", "pip", "install", "--upgrade", "pip", "-q") | Out-Null
Run $VPy @("-m", "pip", "install", "torch", "--index-url", "https://download.pytorch.org/whl/cpu", "-q") | Out-Null
$c = Run $VPy @("-m", "pip", "install", "-r", "requirements-dev.txt", "-q")
if ($c -ne 0) { Note "ECHEC installation des dépendances."; exit 1 }
Run $VPy @("-m", "pytest", "-q") | Out-Null

# ---------- 5. Données BOAMP réelles ----------
Step "5/9 Collecte du corpus de référence BOAMP (27/11 -> 03/12/2026)"
Run $VPy @("scripts/fetch_boamp.py", "--stats") | Out-Null
$c = Run $VPy @("scripts/fetch_boamp.py", "--reference", "--max", "5000")
if ($c -ne 0) { Note "ECHEC collecte BOAMP."; exit 1 }

# ---------- 6. Ingestion ----------
Step "6/9 Ingestion dans Qdrant (1er lancement : téléchargement du modèle)"
$c = Run $VPy @("scripts/ingest.py", "--recreate")
if ($c -ne 0) { Note "ECHEC ingestion."; exit 1 }

# ---------- 7. Recherches de démonstration ----------
Step "7/9 Recherches de démonstration"
$Demo = Join-Path $Root "demo_resultats.txt"
"Résultats de démonstration - $(Get-Date)" | Set-Content -Path $Demo -Encoding UTF8
foreach ($a in @(
        @("-q", "ménage et entretien des bureaux"),
        @("-q", "ménage et entretien des bureaux", "-d", "40"),
        @("-q", "travaux de rénovation d'un pont", "-c", "TRAVAUX"),
        @("-q", "maintenance du parc informatique et assistance aux utilisateurs"))) {
    & $VPy "scripts/search_test.py" @a 2>&1 | ForEach-Object { $s = "$_"; Write-Host $s; Add-Content -Path $Demo -Value $s -Encoding UTF8 }
}
Note "Résultats enregistrés dans demo_resultats.txt"

# ---------- 8. Benchmark 256 vs 512 ----------
Step "8/9 Benchmark de chunking 256 vs 512 tokens"
Run $VPy @("scripts/ingest.py", "--collection", "tenderscope_c256", "--chunk-size", "256", "--chunk-overlap", "32", "--recreate", "--skip-postgres") | Out-Null
Run $VPy @("scripts/ingest.py", "--collection", "tenderscope_c512", "--chunk-size", "512", "--chunk-overlap", "64", "--recreate", "--skip-postgres") | Out-Null
Run $VPy @("scripts/benchmark_chunking.py") | Out-Null

# ---------- 9. Préparation S3 ----------
Step "9/9 Préparation de la Séance 3 (reranker + Ragas)"
Run $VPy @("-m", "pip", "install", "-r", "requirements-s3.txt", "-q") | Out-Null
Run $VPy @("scripts/prepare_s3.py") | Out-Null

Step "TERMINÉ"
Note "Dashboard Qdrant : http://localhost:6333/dashboard"
Start-Process "http://localhost:6333/dashboard"
