# Guide pas à pas — tout livrer dans l'ordre (S1 → S2 → préparation S3)

> Prévoir **~2 h** la veille (téléchargements Docker, PyTorch et modèles compris).
> Les commandes Windows (PowerShell) sont indiquées quand elles diffèrent.
> Le tableau de correspondance exigences → fichiers est dans [`LIVRABLES.md`](../LIVRABLES.md).

## Étape 0 — Récupérer le dépôt et vérifier les prérequis (10 min)
```bash
git clone https://github.com/amineibenayada/tenderscope.git
cd tenderscope
python --version          # 3.11 ou plus
docker --version          # Docker Desktop démarré
docker compose version
```

## Étape 1 — Infrastructure (5 min) · livrable S1 n°4
```bash
cp .env.example .env                 # Windows : copy .env.example .env
# éditer .env : remplacer change_me_local_dev (POSTGRES_PASSWORD et DATABASE_URL)
docker compose up -d
docker compose ps                    # les 2 services doivent être "healthy"
```
Ouvrir **http://localhost:6333/dashboard**.

## Étape 2 — Environnement Python (15-20 min)
```bash
python -m venv .venv
source .venv/bin/activate            # Windows : .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q                            # 27 tests doivent passer
```

## Étape 3 — Données réelles (5 min) · livrable S1 n°1
```bash
python scripts/fetch_boamp.py --stats        # volumétrie réelle à citer à l'oral
python scripts/fetch_boamp.py --reference    # corpus figé : avis du 27/11 au 03/12/2026
```
Résultat : `data/raw/boamp/…jsonl` (brut, ignoré par Git) et **`data/raw/sample/boamp_sample.jsonl`** (200 avis nettoyés des PII, **à commiter**).

## Étape 4 — Ingestion (durée variable selon le CPU) · sprint S2
```bash
python scripts/ingest.py --limit 200 --recreate   # test rapide (1er lancement : téléchargement du modèle)
python scripts/ingest.py                          # corpus complet (incrémental)
```
- **Noter le résumé affiché** (avis, chunks, latence p50/p95, débit) : ce sont les chiffres de la démo S2.
- Vérifier le dashboard (collection `tenderscope_avis`) et PostgreSQL :
```bash
docker exec -it tenderscope_db psql -U appuser -d tenderscope -c "SELECT count(*) FROM avis;"
```

## Étape 5 — Répéter la démo S2 (20 min)
```bash
python scripts/search_test.py -q "ménage et entretien des bureaux"
python scripts/search_test.py -q "ménage et entretien des bureaux" -d 40
python scripts/search_test.py -q "travaux sur un pont" -c TRAVAUX --deadline-after 2026-12-15
```
- Garder les 3 requêtes qui donnent les meilleurs résultats. **Faire des captures d'écran** (plan B).
- Chronométrer `docs/pitch/pitch_S1.md` puis `docs/pitch/pitch_S2.md` (4 min chacun).

## Étape 6 — Benchmark de chunking (30-45 min) · livrable S2 n°2
Les 10 questions sont déjà prêtes dans `data/benchmark/questions_s2.json` (corpus de référence de l'étape 3).
```bash
python scripts/ingest.py --collection tenderscope_c256 --chunk-size 256 --chunk-overlap 32 --recreate --skip-postgres
python scripts/ingest.py --collection tenderscope_c512 --chunk-size 512 --chunk-overlap 64 --recreate --skip-postgres
python scripts/benchmark_chunking.py
```
→ `docs/S2/benchmark_chunking.md` est régénéré avec les vrais chiffres. Compléter la conclusion en 3 lignes.

## Étape 7 — Préparation du reranker (10 min) · livrable S2 n°3
```bash
pip install -r requirements-s3.txt
python scripts/prepare_s3.py        # télécharge bge-reranker-base, teste une paire, mesure la latence
```

## Étape 8 — Commits dans l'ordre des séances · livrable S2 n°4
```bash
git add data/raw/sample/boamp_sample.jsonl
git commit -m "feat(data): corpus de référence BOAMP, échantillon nettoyé des PII (livrable S1)"
git add docs/S2/benchmark_chunking.md
git commit -m "docs(s2): résultats du benchmark de chunking 256 vs 512 (livrable S2)"
git push
```
Vérifier sur GitHub que la CI est verte (onglet *Actions*).

## Dépannage
| Symptôme | Solution |
|---|---|
| `POSTGRES_PASSWORD` manquant au `docker compose up` | Le fichier `.env` n'existe pas : `cp .env.example .env` |
| `Connection refused` sur le port 6333 | `docker compose ps` ; attendre l'état *healthy* |
| Avertissement « PostgreSQL indisponible » pendant l'ingestion | Non bloquant (l'index Qdrant est créé). Vérifier `DATABASE_URL` dans `.env` |
| `dimension … mais le modèle produit …` | Le modèle a changé : relancer avec `--recreate` |
| HTTP 429 de l'API BOAMP | Quota anonyme partagé : le script réessaie seul |
| Benchmark : « Questions non rédigées » | Le fichier de questions a été écrasé : `git checkout data/benchmark/questions_s2.json` |
| Ingestion lente | Normal sur CPU ; e5-small est le modèle le plus léger multilingue |
| Windows : `Activate.ps1` bloqué | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
