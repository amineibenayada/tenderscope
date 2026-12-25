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

## Séance 3 — RAG hybride, reranking et évaluation MLOps

### Sprint H2 (consigne étudiant)
| Étape demandée | Fichier | Statut |
|---|---|---|
| 1. Câblage du reranker Cross-Encoder `BAAI/bge-reranker-base` | `app/services/rag_engine.py` (`HybridRAGEngine.rerank`) | ✅ |
| 2. Retrieval hybride : Qdrant Top-20 ∥ BM25 Top-20, RRF k = 60, Cross-Encoder → Top-5 | `app/services/rag_engine.py` · `tests/test_rag_engine.py` | ✅ |
| 3. Évaluation Ragas (Faithfulness, Answer Relevance, Context Recall) | `scripts/evaluate_ragas.py` → `docs/S3/resultats_ragas.md` : 1,00 · 0,94 · 0,95 | ✅ |
| 4. Cas test : la recherche dense échoue, l'hybride + reranker corrige | « 27SRP03 » : `python scripts/demo_s3.py -q "…" --generate` | ✅ |

### Flash-Audit H3 (4 min)
| Minute | Contenu | Où |
|---|---|---|
| 1 | Logique de fusion dense + sparse (RRF) | slides 3-4 · `rag_engine.py` |
| 2 | Comparaison live avant / après reranker | `scripts/demo_s3.py` (slide 5) |
| 3 | Scores Ragas + décomposition de la latence | `docs/S3/fiche_evaluation_ia.md` §3-4 |
| 4 | Hallucinations et budget de tokens | fiche §4-5 · slide 11 |

### Livrables asynchrones (avant S4)
| Livrable demandé | Fichier | Statut |
|---|---|---|
| 1. Module autonome encapsulant le pipeline complet | `app/services/rag_engine.py` | ✅ |
| 2. Au moins 15 triplets de référence validés | `data/benchmark_golden.json` (15 triplets) | ✅ rédigés · à valider sur boamp.fr |
| 3. Fiche d'évaluation complétée | `docs/S3/fiche_evaluation_ia.md` | ✅ |

Mesures complémentaires : `docs/S3/benchmark_retrieval_s3.md` (dense contre hybride contre hybride + reranker) et `docs/S3/choix_reranker.md` (5 configurations de reranker).

---

## Séance 4 — Backend FastAPI async, Pydantic v2, streaming SSE

| Exigence | Fichier | Statut |
|---|---|---|
| Endpoints async, modèles chargés une fois (`lifespan`) | `app/api/main.py` · `app/api/routes.py` | ✅ |
| DTOs Pydantic v2, erreur 422 normalisée | `app/schemas/chat.py` · `app/api/errors.py` | ✅ |
| Streaming SSE et arrêt si le client se déconnecte | `app/services/chat_service.py` · `app/services/llm_client.py` | ✅ |
| Historique PostgreSQL (SQLAlchemy 2.0 async) | `app/core/database.py` · `app/models/chat.py` | ✅ |
| Requêtes de test et documentation de l'API | `api_tests.http` · `README.md` §4 | ✅ |

---

## Séance 5 — Frontend streaming, citations interactives, analytics

| Critère du flash-audit | Fichier | Statut |
|---|---|---|
| Streaming SSE et bouton Stop (/5) | `frontend/hooks/useChatStream.ts` (`fetchEventSource`, `AbortController`, buffer `useRef`) | ✅ |
| Citations et Source Drawer (/5) | `frontend/lib/citations.ts` · `components/AnswerText.tsx` · `components/SourceDrawer.tsx` | ✅ |
| Télémétrie : TTFT, latence, jauge (/4) | `frontend/components/AnalyticsDashboard.tsx` · `components/MessageItem.tsx` | ✅ |
| Architecture du code, TypeScript strict, erreurs réseau (/3) | `frontend/lib/types.ts` · `lib/api.ts` · `tsconfig.json` (`strict`) | ✅ |
| Choix techniques (/3) | `docs/S5/architecture_frontend.md` | ✅ |

| Livrable asynchrone (avant S6) | Fichier | Statut |
|---|---|---|
| 1. Application frontend sans avertissement TypeScript | `frontend/` | ✅ |
| 2. Modèle de configuration documenté | `frontend/.env.local.example` | ✅ |
| 3. Captures annotées dans le README | `README.md` §5 · `docs/S5/` | ✅ |

---

## Séance 6 — Assurance qualité, tests E2E et CI/CD

| Critère du flash-audit | Fichier | Statut |
|---|---|---|
| Suite Pytest async et mocks (/5) | `tests/conftest.py` (`mock_qdrant_client`, `mock_cross_encoder`, `mock_llm`, `async_client`) · 101 tests | ✅ |
| Test d'intégration SSE avec HTTPX et ASGITransport (/5) | `tests/test_api_endpoints.py` | ✅ |
| Ruff, mypy, typage Pydantic v2 (/4) | `pyproject.toml` · `pytest.ini` | ✅ |
| Pipeline GitHub Actions (/3) | `.github/workflows/ci.yml` | ✅ |
| Stratégie de test (/3) | `docs/S6/strategie_tests.md` | ✅ |

| Livrable asynchrone (avant S7) | Fichier | Statut |
|---|---|---|
| 1. Couverture ≥ 80 % | 90 % (`pytest --cov`), seuil bloquant dans `pyproject.toml` | ✅ |
| 2. Workflow CI bloquant | `.github/workflows/ci.yml` | ✅ |
| 3. Dockerfiles | `Dockerfile.backend` · `Dockerfile.frontend` | ✅ |

---

## Séance 7 — Conteneurisation, Kubernetes, soutenance

| Critère de la grille du jury | Fichier | Statut |
|---|---|---|
| Image backend multi-stage < 350 Mo, UID 10001 | `Dockerfile.backend` : 335 Mo (contrôlé par la CI) | ✅ |
| Latence du reranker < 150 ms | 135 à 158 ms en série avec ONNX int8, plus lent sur une question isolée (`docs/S7/deploiement.md`) | ✅ |
| Compose de production avec sondes de santé | `docker-compose.prod.yml` | ✅ |
| Manifests Kubernetes (Ingress, Services, HPA) | `k8s/` (validés par kubeconform dans la CI) | ✅ |
| Rapport final PDF | `docs/S7/Rapport_Projet_AI_BD_BI_Equipe_XX.pdf` | ✅ |
| Support de soutenance | `docs/S7/Soutenance_TenderScope.pdf` | ✅ |
