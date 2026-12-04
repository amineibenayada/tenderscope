# TenderScope

**Copilote RAG hybride de veille et d'analyse des marchés publics pour PME**
*Projet Fédérateur d'Ingénierie IA, Big Data & BI — M2 AI-BD_BI*

![Python](https://img.shields.io/badge/python-3.11+-blue) ![Qdrant](https://img.shields.io/badge/Qdrant-v1.9-red) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791) ![Licence données](https://img.shields.io/badge/données-Licence%20Ouverte%20BOAMP-green)

---

## 1. Vision produit

> *« Trouve-moi les marchés de maintenance informatique en Île-de-France dont la date limite est après le 15 janvier, et résume leurs critères d'attribution. »*

Chaque jour, le **BOAMP** publie plusieurs centaines d'avis de marchés publics (**1 733 448 annonces** dans le jeu de données ouvert au 04/12/2026, dont 1 178 535 avis de marché). Les PME ratent des opportunités parce que :
- **les mots-clés échouent** : « infogérance », « maintenance du parc » et « support des postes de travail » désignent le même besoin ;
- **la recherche sémantique seule échoue aussi** sur les identifiants exacts (codes CPV, n° d'avis, départements) ;
- **les données sont hétérogènes** (formulaires nationaux, MAPA, eForms européens) et contiennent des données personnelles.

**TenderScope** combine recherche **dense + lexicale (BM25)**, **reranking Cross-Encoder** et génération **sourcée en streaming**. Chaque information renvoie à l'avis officiel.

| Persona | Douleur | Valeur |
|---|---|---|
| Sarah, *bid manager* d'une PME numérique de 40 personnes | Lit les avis un par un, cherche à la main critères et dates limites | Réponse synthétique, filtrée et **citée**, avec Faithfulness ≥ 0,85 |

## 2. Architecture

```mermaid
flowchart LR
  subgraph Ingestion["Ingestion (S2) — asynchrone, incrémentale"]
    A[API BOAMP<br/>open data DILA] --> B[Parsing +<br/>normalisation + PII]
    B --> C[Chunking récursif<br/>table-aware]
    C --> D[Embeddings<br/>batch 64]
  end
  D --> Q[(Qdrant<br/>HNSW · Cosine)]
  B --> P[(PostgreSQL 16<br/>avis · ingestion_runs)]
  subgraph Serving["Serving (S3-S5)"]
    U[UI React<br/>+ Source Drawer] -->|question| API[FastAPI async<br/>Pydantic v2]
    API --> H[Dense + BM25<br/>fusion RRF Top-20]
    H --> R[Cross-Encoder<br/>Top-5]
    R --> L[LLM]
    L -->|SSE + citations| U
  end
  Q --> H
  P -.->|Text-to-SQL BI<br/>Could Have| API
  API -.-> T[Langfuse<br/>tracing]
```

| Couche | Technologie | Statut |
|---|---|---|
| Collecte | API BOAMP (Opendatasoft Explore v2.1), `requests`, retry | ✅ S2 |
| Ingestion | Python 3.11 asyncio, `AsyncQdrantClient`, batch 64 | ✅ S2 |
| Embeddings | `intfloat/multilingual-e5-small` (dev, 384 d) → `BAAI/bge-m3` (cible, 1024 d) | ✅ S2 |
| Vector DB | Qdrant v1.9, HNSW m=16 / ef=100, Cosine, index de payload | ✅ S2 |
| SQL | PostgreSQL 16 (asyncpg) : métadonnées + journal MLOps | ✅ S2 |
| Retrieval hybride | BM25 + RRF (k=60) + `BAAI/bge-reranker-base` | ⏳ S3 |
| Évaluation | Ragas (Faithfulness, Answer Relevance, Context Recall) | ⏳ S3 |
| API | FastAPI, Pydantic v2, SSE (`sse-starlette`) | ⏳ S4 |
| UI | Next.js 14, TailwindCSS, `@microsoft/fetch-event-source` | ⏳ S5 |
| Qualité | Pytest (27 tests), Ruff, mypy, GitHub Actions | 🔄 S6 |
| Déploiement | Docker multi-stage non-root, Compose prod, Kubernetes | ⏳ S7 |

## 3. Démarrage rapide

```bash
# 1. Configuration (le .env n'est JAMAIS commité)
cp .env.example .env

# 2. Infrastructure : Qdrant + PostgreSQL
docker compose up -d && docker compose ps
#    Dashboard Qdrant : http://localhost:6333/dashboard

# 3. Environnement Python 3.11+
python -m venv .venv && source .venv/bin/activate    # Windows : .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# 4. Données : volumétrie, puis collecte des 7 derniers jours
python scripts/fetch_boamp.py --stats
python scripts/fetch_boamp.py --reference    # corpus figé du benchmark

# 5. Ingestion asynchrone dans Qdrant (+ PostgreSQL)
python scripts/ingest.py

# 6. Recherche sémantique Top-5 avec filtre
python scripts/search_test.py --query "maintenance du parc informatique" --departement 75
```

Procédure complète pas à pas, Windows inclus : [`docs/GUIDE_DEMO.md`](docs/GUIDE_DEMO.md).

## 4. Structure du dépôt

```
tenderscope/
├── app/ingestion/          # Bibliothèque d'ingestion (réutilisée par l'API en S4)
│   ├── boamp.py            #   parsing des avis, extraction CPV, sections
│   ├── chunking.py         #   chunking récursif structure/table-aware
│   ├── normalize.py        #   normalisation texte (HTML, NBSP, NFC…)
│   ├── pii.py              #   masquage des données personnelles
│   ├── payload.py          #   en-tête contextuel + payload + UUID
│   ├── embeddings.py       #   bi-encoder sentence-transformers
│   ├── qdrant_store.py     #   collection HNSW, index payload, upsert résilient
│   └── postgres_store.py   #   avis + journal d'ingestion
├── scripts/
│   ├── fetch_boamp.py      # collecte open data
│   ├── ingest.py           # pipeline d'ingestion asynchrone
│   ├── search_test.py      # démo Top-k filtrée
│   ├── benchmark_chunking.py  # benchmark 256 vs 512 (Recall@5, MRR)
│   └── prepare_s3.py       # préparation reranker + Ragas
├── data/raw/sample/        # 200 avis nettoyés des PII (le brut est ignoré par Git)
├── data/benchmark/         # questions de benchmark (vérité terrain)
├── docs/S1/  docs/S2/      # cadrage, backlog, choix Vector DB, chunking, benchmark
├── docs/pitch/             # supports oraux des flash-audits
├── infra/postgres/init.sql # schéma relationnel
├── tests/                  # 27 tests unitaires (sans réseau, sans GPU)
├── docker-compose.yml  .env.example  Makefile  pyproject.toml
└── .github/workflows/ci.yml
```

## 5. Documentation projet

**Correspondance exigences → fichiers, séance par séance : [`LIVRABLES.md`](LIVRABLES.md).**


| Séance | Livrable | Fichier |
|---|---|---|
| S1 | Fiche de cadrage d'ingénierie | [`docs/S1/fiche_cadrage_projet.md`](docs/S1/fiche_cadrage_projet.md) |
| S1 | Backlog MoSCoW | [`docs/S1/matrice_moscow_backlog.md`](docs/S1/matrice_moscow_backlog.md) |
| S1 | Choix argumenté de la base vectorielle | [`docs/S1/choix_base_vectorielle.md`](docs/S1/choix_base_vectorielle.md) |
| S2 | Stratégie de chunking, payload, HNSW, mémoire | [`docs/S2/strategie_chunking.md`](docs/S2/strategie_chunking.md) |
| S2 | Benchmark 256 vs 512 tokens (Recall@5) | [`docs/S2/benchmark_chunking.md`](docs/S2/benchmark_chunking.md) |
| S1-S2 | Pitchs des flash-audits | [`docs/pitch/`](docs/pitch/) |

## 6. Matrice des responsabilités

Projet réalisé individuellement : les trois rôles sont assumés par la même personne.

| Rôle | Responsabilités | Titulaire |
|---|---|---|
| Lead Data / Retrieval | Collecte, chunking, embeddings, Qdrant, retrieval hybride, évaluation Ragas | KHEBITI Abdelatif |
| Lead Backend / MLOps | FastAPI, SSE, PostgreSQL, tracing Langfuse, tests, CI/CD | KHEBITI Abdelatif |
| Lead Frontend / Infra | UI React, Source Drawer, Docker, Kubernetes | KHEBITI Abdelatif |

## 7. Conventions

- **Branches** : `main` (protégée, CI verte) ← `develop` ← `feat/<sujet>`, `fix/<sujet>`.
- **Commits** : [Conventional Commits](https://www.conventionalcommits.org/fr/) (`feat(ingest): …`, `docs(s1): …`, `test(chunking): …`).
- **Secrets** : uniquement dans `.env` (ignoré). Gabarit commenté dans `.env.example`.
- **Anti-vibe-check** : toute amélioration est justifiée par un chiffre produit par un script (`reports/`, `docs/S2/benchmark_chunking.md`).

## 8. Source des données

Avis issus du **BOAMP** (Bulletin officiel des annonces des marchés publics), API Open Data de la **DILA**, réutilisés sous **Licence Ouverte (Etalab)**. Source : https://boamp-datadila.opendatasoft.com, date d'extraction indiquée dans les journaux de collecte. Les données personnelles de contact présentes dans les avis sont **masquées** avant toute indexation.
