# Livrables par séance — TenderScope

> Chaque séance est notée séparément (flash-audit /20, 5 % chacun). Ce tableau relie chaque
> exigence de l'enseignant au fichier qui y répond, **dans l'ordre des séances**.
> ✅ livré · 🖥️ à produire en local (nécessite Docker et les modèles) · ⏳ séance future

---

## Séance 1 — Cadrage & architecture (« sprint zéro »)

### Audit H3 (pitch 4 min, /20)
| Critère (barème) | Où le montrer | Statut |
|---|---|---|
| Pertinence du problème métier (/5) | `docs/S1/fiche_cadrage_projet.md` §2 · slides 2-3 | ✅ |
| Justification de l'architecture RAG (/5) | `README.md` §2 · fiche §4 · slides 4-7 | ✅ |
| Précision des métriques (/4) | fiche §5 · slide 13 | ✅ |
| Rigueur du backlog MoSCoW (/4) | `docs/S1/matrice_moscow_backlog.md` · slide 15 | ✅ |
| Clarté du pitch & dépôt GitHub initialisé (/2) | `docs/pitch/pitch_S1.md` · dépôt, CI verte | ✅ |

### Livrables asynchrones (à rendre avant S2)
| Livrable demandé | Fichier | Statut |
|---|---|---|
| 1. Jeu de données d'ingestion dans `data/raw/` | `data/raw/sample/boamp_sample.jsonl` (200 avis réels, PII masquées) | 🖥️ `python scripts/fetch_boamp.py --reference` puis commit |
| 2. README : vision, schéma d'architecture, responsabilités | `README.md` | ✅ |
| 3. Choix argumenté de la base vectorielle (filtrage, latence, simplicité) | `docs/S1/choix_base_vectorielle.md` | ✅ |
| 4. Premier `docker-compose.yml` | `docker-compose.yml` + `.env.example` + `infra/postgres/init.sql` | ✅ |

---

## Séance 2 — Ingestion, chunking & base vectorielle

### Sprint H2
| Objectif | Fichier | Statut |
|---|---|---|
| Démarrer la base vectorielle (`docker compose up -d`) | `docker-compose.yml` | ✅ |
| Script d'ingestion : parsing, chunking, métadonnées | `scripts/ingest.py`, `app/ingestion/` | ✅ |
| Créer la collection et insérer par lots de 64 | `app/ingestion/qdrant_store.py` | ✅ |
| Recherche Top-k filtrée | `scripts/search_test.py` | ✅ |

### Audit H3 (démo live 4 min, /20)
| Critère (barème) | Où le montrer | Statut |
|---|---|---|
| Qualité du script de chunking (/5) | `app/ingestion/chunking.py` · `docs/S2/strategie_chunking.md` · tests | ✅ |
| Socle Docker Compose fonctionnel (/5) | `docker compose ps` + dashboard `:6333/dashboard` | 🖥️ démo |
| Démo live de recherche Top-k (/6) | `python scripts/search_test.py -q "…" -d 75` | 🖥️ démo |
| Richesse des métadonnées (/2) | 30 champs de payload (`docs/S2/strategie_chunking.md` §3) | ✅ |
| Maîtrise technique & Q&A (/2) | `docs/pitch/pitch_S2.md` (HNSW, distance, mémoire) | ✅ |

### Livrables asynchrones (à rendre avant S3)
| Livrable demandé | Fichier | Statut |
|---|---|---|
| 1. Script d'ingestion reproductible chargeant 100 % du corpus | `scripts/ingest.py` + `reports/ingestion_*.json` | ✅ script · 🖥️ exécution |
| 2. Benchmark 256 vs 512 tokens sur 10 questions | `data/benchmark/questions_s2.json` (10 questions prêtes) → `docs/S2/benchmark_chunking.md` | ✅ questions · 🖥️ `make bench-collections && make bench` |
| 3. Préparation du reranker (Cross-Encoder, Ragas) | `requirements-s3.txt` + `scripts/prepare_s3.py` | ✅ script · 🖥️ exécution |
| 4. Dépôt GitHub synchronisé (Compose + documentation) | branche `main`, CI verte | ✅ |

---

## Séances suivantes
| Séance | Thème | Statut |
|---|---|---|
| S3 | Retrieval hybride (BM25 + RRF), reranker, Ragas, Golden Dataset 15 triplets | ⏳ |
| S4 | FastAPI async, Pydantic v2, streaming SSE | ⏳ |
| S5 | Interface Next.js, Source Drawer | ⏳ |
| S6 | Tests Pytest mockés, CI/CD, couverture ≥ 80 % | ⏳ (27 tests déjà en place) |
| S7 | Docker multi-stage, Kubernetes, soutenance | ⏳ |
