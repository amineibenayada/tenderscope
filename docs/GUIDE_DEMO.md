# Guide pas à pas — préparer la démo S1 + S2

> Prévoir **~1 h 30 la veille** (téléchargements Docker, PyTorch et modèle compris).
> Les commandes Windows (PowerShell) sont indiquées quand elles diffèrent.

## Étape 0 — Prérequis (5 min)
```bash
python --version          # 3.11 ou plus
docker --version          # Docker Desktop démarré
docker compose version
git --version
```

## Étape 1 — Dépôt GitHub (10 min)
1. Sur GitHub : **New repository** → `tenderscope` → **Private** → ne rien cocher (pas de README).
2. *Settings → Collaborators* : ajouter l'enseignant.
3. Dans le dossier du projet :
```bash
git init -b main
git add .
git status                 # VÉRIFIER : aucun fichier .env, aucun data/raw/boamp/
git commit -m "chore: initialisation du dépôt TenderScope"
git remote add origin https://github.com/amineibenayada/tenderscope.git
git push -u origin main
git checkout -b develop && git push -u origin develop
```
4. *Settings → Branches → Add rule* sur `main` : « Require a pull request » + « Require status checks » (CI).

## Étape 2 — Infrastructure (5 min)
```bash
cp .env.example .env                 # Windows : copy .env.example .env
# éditer .env : remplacer change_me_local_dev (POSTGRES_PASSWORD et DATABASE_URL)
docker compose up -d
docker compose ps                    # les 2 services doivent être "healthy"
```
Ouvrir **http://localhost:6333/dashboard**.

> Si PostgreSQL avait déjà un volume d'un ancien essai avec un autre mot de passe :
> `docker compose down -v` puis `docker compose up -d` (⚠️ efface les données locales).

## Étape 3 — Environnement Python (15-20 min, téléchargement de PyTorch)
```bash
python -m venv .venv
source .venv/bin/activate            # Windows : .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q                            # 23 tests doivent passer
ruff check .                         # "All checks passed!"
```

## Étape 4 — Données réelles (5-10 min)
```bash
python scripts/fetch_boamp.py --stats                 # volumétrie réelle à citer à l'oral
python scripts/fetch_boamp.py --days 7 --max 3000     # collecte
```
Résultat : `data/raw/boamp/…jsonl` (ignoré par Git) + `data/raw/sample/boamp_sample.jsonl` (200 avis nettoyés, à commiter).

## Étape 5 — Ingestion (durée variable selon le CPU)
```bash
# Test rapide d'abord (premier lancement = téléchargement du modèle, ~0,5 Go)
python scripts/ingest.py --limit 200 --recreate
# Puis le corpus complet (incrémental : les 200 déjà faits sont ignorés)
python scripts/ingest.py
```
- **Noter le résumé affiché** (avis, chunks, latence p50/p95, débit) : ce sont les chiffres de la minute 1 du pitch S2.
- Vérifier dans le dashboard : collection `tenderscope_avis`, nombre de points.
- Vérifier PostgreSQL :
```bash
docker exec -it tenderscope_db psql -U appuser -d tenderscope -c "SELECT count(*) FROM avis;" -c "SELECT run_at, chunks, duration_s FROM ingestion_runs;"
```

## Étape 6 — Répéter la démo (20 min)
```bash
python scripts/search_test.py --query "entretien et dépannage des ordinateurs des agents"
python scripts/search_test.py --query "entretien et dépannage des ordinateurs des agents" --departement 75
python scripts/search_test.py --query "rénovation énergétique d'un bâtiment scolaire" --category TRAVAUX --deadline-after 2026-12-15
```
- **Adapter les requêtes** à ce qui a été collecté. Garder les 3 qui donnent les meilleurs résultats.
- Si un filtre renvoie 0 résultat, changer de département (13, 69, 33, 59…).
- **Plan B** : faire des captures d'écran des résultats et du dashboard dans `docs/S2/captures/`, en cas de panne le jour J.
- Chronométrer le pitch : `docs/pitch/pitch_S1.md` puis `docs/pitch/pitch_S2.md` (4 min chacun).

## Étape 7 — Benchmark de chunking (livrable avant S3, ~30 min)
```bash
python scripts/build_benchmark_draft.py          # brouillon de 10 questions
# Ouvrir data/benchmark/questions_s2.json et RÉDIGER chaque "question"
# avec vos mots (lire "a_reformuler_depuis_objet", ne pas recopier).
python scripts/ingest.py --collection tenderscope_c256 --chunk-size 256 --chunk-overlap 32 --recreate --skip-postgres
python scripts/ingest.py --collection tenderscope_c512 --chunk-size 512 --chunk-overlap 64 --recreate --skip-postgres
python scripts/benchmark_chunking.py
```
→ `docs/S2/benchmark_chunking.md` est régénéré avec les vrais chiffres. Compléter la conclusion.

## Étape 8 — Commits finaux (Conventional Commits)
```bash
git checkout develop
git add data/raw/sample docs data/benchmark
git commit -m "feat(data): échantillon BOAMP nettoyé des PII (200 avis)"
git commit -am "docs(s2): résultats du benchmark de chunking 256 vs 512"
git push
# Puis Pull Request develop -> main sur GitHub (CI verte) et merge.
```

## Dépannage
| Symptôme | Solution |
|---|---|
| `POSTGRES_PASSWORD` manquant au `docker compose up` | Le fichier `.env` n'existe pas : `cp .env.example .env` |
| `Connection refused` sur le port 6333 | `docker compose ps` ; attendre l'état *healthy* |
| Avertissement « PostgreSQL indisponible » pendant l'ingestion | Non bloquant (l'index Qdrant est créé). Vérifier `DATABASE_URL` dans `.env` |
| `dimension … mais le modèle produit …` | Le modèle a changé : relancer avec `--recreate` |
| HTTP 429 de l'API BOAMP | Quota anonyme partagé : le script réessaie seul ; sinon réduire `--days` |
| Ingestion lente | Normal sur CPU : réduire avec `--max 1500` à la collecte |
| Windows : `Activate.ps1` bloqué | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
