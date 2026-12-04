# Backlog Technique MoSCoW — TenderScope
## Découpage Agile des User Stories & Critères d'Acceptation

> Légende statut : ✅ Fait · 🔄 En cours · ⏳ À faire. Chaque critère est **mesurable** et vérifiable dans le dépôt (script, test ou rapport).

---

## 1. MUST HAVE (Indispensables pour la Livraison Finale S7)
*Fonctionnalités non négociables qui conditionnent la validation du projet.*

| ID | User Story Technique | Critères d'Acceptation (DoD) | Séance Cible | Statut |
|---|---|---|---|---|
| **US-01** | **Collecte, Ingestion & Chunking Structuré**<br>En tant que Data Engineer, je veux collecter les avis BOAMP et les découper en chunks avec métadonnées pour permettre un indexage précis et filtrable. | - Collecte via l'API officielle, jour par jour, retry sur 429/5xx (`scripts/fetch_boamp.py`).<br>- Script Python **asynchrone** avec gestion des erreurs (lignes corrompues comptées, aucun crash).<br>- Métadonnées stockées : `doc_id`, `page`/`page_number`, `chunk_id`, `source`, `source_url`, `category`, `section`, `departement`, `cpv`, `date_limite`.<br>- **Pas de perte d'information sur les tableaux** : jamais coupés au milieu d'une ligne, en-tête répété (test unitaire).<br>- Ingestion **incrémentale** : un avis inchangé n'est pas ré-encodé. | S2 | ✅ |
| **US-02** | **Indexation Vectorielle HNSW**<br>En tant que système RAG, je veux insérer les vecteurs denses dans Qdrant pour accélérer la recherche sémantique. | - Qdrant démarré via Docker Compose (volume persistant, healthcheck).<br>- Index **HNSW** (m=16, ef_construct=100) avec distance **Cosine** ; index de payload sur les champs filtrables.<br>- Temps d'insertion **< 50 ms par batch de 64 chunks** (p50 mesuré dans `reports/ingestion_*.json`).<br>- Identifiants **UUID** déterministes (ré-ingestion idempotente). | S2 | ✅ |
| **US-03** | **Retrieval Hybride & Reranking**<br>En tant que moteur de recherche, je veux fusionner les scores denses et BM25 puis reranker pour maximiser la pertinence. | - Top-20 initial généré en recherche hybride (Qdrant + BM25, fusion **RRF k=60**).<br>- Cross-Encoder réduisant la liste au **Top-5** en **< 150 ms**.<br>- **Recall@5 ≥ 80 %** mesuré sur le Golden Dataset (15 triplets minimum).<br>- Démonstration d'un faux positif dense corrigé par le reranker. | S3 | ⏳ |
| **US-04** | **API REST FastAPI & Schémas Pydantic v2**<br>En tant qu'application cliente, je veux interroger l'API via des endpoints typés et validés. | - Schémas `QueryRequest` / `QueryResponse` Pydantic v2 stricts (filtres département, catégorie, date limite typés).<br>- Rejet immédiat en **HTTP 422** si chaîne vide, trop longue ou filtre invalide.<br>- Documentation OpenAPI / Swagger interactive générée. | S4 | ⏳ |
| **US-05** | **Génération de Réponse en Streaming SSE**<br>En tant qu'utilisatrice, je veux recevoir la réponse mot par mot avec les citations des avis pour réduire la latence perçue. | - Endpoint `/api/v1/chat/stream` émettant des Server-Sent Events.<br>- Payload SSE transmettant les chunks sources (n° d'avis, lien BOAMP) et les scores.<br>- **Time-to-First-Token < 800 ms**. | S4 / S5 | ⏳ |
| **US-06** | **Interface Web Réactive (React / Next.js)**<br>En tant qu'utilisatrice finale, je veux saisir ma question, filtrer et visualiser la réponse en streaming avec les avis cités. | - Composant chat avec gestion des états (idle, loading, streaming, error).<br>- **Source Drawer** affichant le texte exact du chunk, le score et le lien vers l'avis officiel.<br>- Filtres département / catégorie / date limite. Zéro rechargement de page. | S5 | ⏳ |
| **US-07** | **Assurance Qualité & CI/CD Automatisée**<br>En tant que Lead Developer, je veux que chaque commit déclenche des tests avec mocks et le linter Ruff. | - Au moins **4 tests Pytest** obligatoires (mock LLM et VectorDB, sans coût) : **27 tests unitaires déjà en place** dès S2.<br>- Workflow GitHub Actions **vert** bloquant tout merge non conforme (`.github/workflows/ci.yml` amorcé).<br>- Couverture **≥ 80 %**. | S6 | 🔄 |
| **US-08** | **Conteneurisation de Production Multi-Stage**<br>En tant qu'ingénieur DevOps, je veux déployer le système complet via un Docker Compose de production sécurisé. | - Dockerfile multi-stage avec utilisateur **non-root**.<br>- Secrets injectés uniquement par variables d'environnement.<br>- Healthchecks sur tous les services. | S7 | ⏳ |
| **US-15** | **Masquage des Données Personnelles (PII)**<br>En tant que responsable conformité, je veux qu'aucune donnée personnelle de contact ne soit indexée ni restituée. | - Clés de contact supprimées, e-mails et téléphones masqués **avant vectorisation**.<br>- Seul l'échantillon nettoyé est versionné dans Git.<br>- Tests unitaires de non-régression PII. | S2 | ✅ |

---

## 2. SHOULD HAVE (Forte Valeur Ajoutée Industrielle)
*Fonctionnalités renforçant la robustesse et la maturité MLOps de la solution.*

| ID | User Story Technique | Critères d'Acceptation | Séance Cible | Statut |
|---|---|---|---|---|
| **US-09** | **Tracing MLOps Distribué (Langfuse / OpenTelemetry)**<br>En tant que responsable IA, je veux tracer chaque étape de la chaîne RAG pour identifier les goulets d'étranglement. | - Latence découpée par étape (Embedding, Vector Search, BM25, RRF, Rerank, LLM).<br>- Nombre de tokens consommés et coût estimé enregistrés par requête.<br>- Journal d'ingestion déjà historisé dans PostgreSQL (`ingestion_runs`). | S3 / S4 | 🔄 |
| **US-10** | **Cache Sémantique Redis**<br>En tant qu'architecte système, je veux cacher les requêtes similaires pour économiser les appels LLM. | - Seuil de similarité cosinus **> 0,95** pour servir le cache en **< 50 ms**.<br>- Invalidation configurable et **automatique à chaque ingestion quotidienne** (les avis changent). | S4 | ⏳ |
| **US-11** | **Évaluation Continue Ragas**<br>En tant que Data Scientist, je veux évaluer automatiquement les réponses sur un benchmark de référence. | - Pipeline périodique calculant Faithfulness, Answer Relevance et Context Recall sur `data/benchmark_golden.json`.<br>- Suite de non-régression : échec si Faithfulness < 0,85. | S3 | ⏳ |
| **US-16** | **Filtre « avis encore ouverts » par défaut**<br>En tant qu'utilisatrice, je ne veux voir que les marchés auxquels je peux encore répondre. | - Filtre payload `date_limite_ts ≥ maintenant` appliqué par défaut, désactivable.<br>- Avertissement d'affichage : « vérifiez la date limite sur l'avis officiel ». | S4 | ⏳ |

---

## 3. COULD HAVE (Différenciateurs M2 Optionnels)
*Fonctionnalités avancées pour viser l'excellence d'ingénierie.*

| ID | User Story Technique | Critères d'Acceptation |
|---|---|---|
| **US-12** | **Manifestes Kubernetes de Déploiement** | Déploiement K8s complet (Deployments, Services, ConfigMaps, Ingress et HPA sur l'API). |
| **US-13** | **Routage Agentique RAG / Copilote BI Text-to-SQL** | Dispatch automatique : question documentaire (« résume les critères de l'avis X ») → RAG ; question analytique (« combien de marchés IT par région ce trimestre ? ») → **requête SQL** générée sur la table `avis` de PostgreSQL (déjà alimentée en S2), en lecture seule. |
| **US-14** | **Support Multimodal des DCE (PDF + tableaux)** | Ingestion des PDF de dossiers de consultation (CCTP, bordereaux de prix) avec `page` réelle et vectorisation des tableaux de prix. |
| **US-17** | **Alertes de veille personnalisées** | Profil PME (métier, départements) → résumé quotidien des nouveaux avis pertinents (score ≥ seuil). |

---

## 4. WON'T HAVE (Exclus du Périmètre Projet)
*Éléments explicitement exclus pour éviter la dispersion :*

- Entraînement complet *from scratch* ou pré-entraînement de modèles de fondation LLM 70B.
- Facturation SaaS complète avec paiement Stripe et gestion d'abonnements complexes.
- Interface mobile native iOS / Android (l'interface web responsive suffit amplement).
- **Rédaction automatique des réponses aux appels d'offres** (mémoire technique) : responsabilité juridique de l'entreprise, hors périmètre RAG.
- **Collecte sur les plateformes privées des acheteurs** (profils acheteurs nécessitant un compte) : seules les sources open data officielles sont utilisées.
