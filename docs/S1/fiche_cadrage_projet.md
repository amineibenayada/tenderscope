# Fiche de Cadrage d'Ingénierie — Projet Fédérateur AI-BD_BI
## Spécification du Moteur RAG / Data Intelligent

---

## 1. Fiche d'Identité du Projet

| Élément | Valeur |
|---|---|
| **Nom du Projet** | **TenderScope** — Copilote RAG de veille et d'analyse des marchés publics pour PME |
| **Membres de l'Équipe** | **KHEBITI Abdelatif** — projet individuel : Lead Data / Retrieval, Lead Backend / MLOps et Lead Frontend / Infra |
| **Lien du Dépôt GitHub** | https://github.com/amineibenayada/tenderscope (dépôt privé partagé avec l'enseignant) |
| **Branche de travail principale** | `main` (protégée : merge par Pull Request uniquement, CI verte obligatoire) — développement sur `develop` et branches `feat/*`, Conventional Commits |

---

## 2. Cadrage du Problème Métier ("Problem-First")

### 2.1 Persona Cible & Contexte Opérationnel

**Utilisateur visé :** Sarah, responsable commerciale (*bid manager*) d'une PME de services numériques d'environ 40 salariés, qui doit trouver de nouveaux clients publics (collectivités, hôpitaux, universités, ministères).

**Point de douleur majeur (Pain point) :**
- le BOAMP publie **chaque jour plusieurs centaines d'avis de marchés publics** ; le jeu de données ouvert en compte **1 733 448 annonces**, dont **1 178 535 avis de marché** (mesuré via l'API le 04/12/2026, reproductible avec `python scripts/fetch_boamp.py --stats`). Sur nos jours de référence, entre 55 et 283 avis de marché sont publiés par jour ;
- Sarah lit les avis un par un pour savoir s'ils correspondent à son métier, à sa zone géographique et à ses délais. Pour chaque avis retenu, elle cherche à la main les **critères d'attribution**, la **date limite**, la **procédure** et les **justificatifs exigés** ;
- conséquence : des **opportunités manquées** (avis trouvés trop tard ou jamais) et du **temps commercial perdu** sur des marchés qui ne correspondent pas.

**Limite des approches classiques (Pourquoi l'IA générative ?) :**
- **La recherche par mots-clés (Ctrl+F, alertes BOAMP, Elasticsearch seul) échoue sur les synonymes métier :** « infogérance », « maintenance du parc informatique », « support des postes de travail » et « assistance aux utilisateurs » décrivent le même besoin avec des mots différents. Il faut une recherche **sémantique**.
- **La recherche sémantique seule échoue sur les identifiants exacts :** codes CPV (`72253000`), numéros d'avis (`26-100546`), noms d'acheteurs, départements. Il faut aussi une recherche **lexicale BM25**, donc une architecture **hybride**.
- **Les données sont hétérogènes :** formulaires nationaux, MAPA et eForms européens (depuis le 31/01/2024) ont des schémas JSON différents, des champs tantôt texte tantôt liste, du HTML échappé et des contacts nominatifs. Il faut un vrai pipeline de Data Engineering.
- **Synthèse et citation :** Sarah ne veut pas 20 liens mais une réponse courte et **sourcée** : « 3 marchés correspondent ; voici pour chacun la date limite et les critères, avec le lien vers l'avis officiel ».

### 2.2 Proposition de Valeur

Fournir une interface de recherche augmentée en **streaming** qui, à partir d'une question en langage naturel (« *marchés de maintenance informatique en Île-de-France, date limite après le 15 janvier* »), **trouve, filtre, synthétise et cite** les avis BOAMP pertinents. Chaque information (date limite, critères, montant) renvoie à l'avis officiel. Objectif : **score de fidélité (Faithfulness) ≥ 0,85** et **zéro date limite inventée**.

*Hypothèse de valeur à valider en S3 avec le Golden Dataset : réduire le temps de qualification d'un avis de plusieurs minutes de lecture à moins d'une minute.*

---

## 3. Données & Volumétrie

**Format des données sources :**
- [ ] PDF multi-colonnes *(dossiers de consultation DCE : Could Have, US-14)*
- [x] **JSON/CSV** — API Open Data officielle du BOAMP (DILA / Opendatasoft Explore v2.1), JSON imbriqué dans le champ `donnees`
- [x] **Tables relationnelles SQL** — métadonnées structurées des avis stockées dans PostgreSQL (socle du copilote BI)
- [ ] Markdown
- [ ] Images/Scans

**Source et licence :** BOAMP (Bulletin officiel des annonces des marchés publics), API `boamp-datadila.opendatasoft.com`, **Licence Ouverte (Etalab)** : réutilisation libre avec mention de la source et de la date d'extraction.

| Volumétrie | Valeur |
|---|---|
| **Initiale (PoC S1-S3)** | ~3 000 à 5 000 avis de marché (7 à 14 jours de publication) → **~10 000 à 20 000 chunks** (estimation ≈ 3 chunks/avis ; valeur réelle dans `reports/ingestion_*.json`) |
| **Cible en production** | Historique complet : **1,18 M d'avis de marché** (1,73 M d'annonces) → ordre de grandeur **5 M de chunks** |
| **Échantillon versionné (Git)** | 200 avis, **nettoyés des données personnelles**, dans `data/raw/sample/` |

**Fréquence de mise à jour des données :**
- [x] **Batch quotidien** — nouveaux avis publiés chaque jour ; ingestion **incrémentale** (un avis inchangé n'est pas ré-encodé grâce à son empreinte SHA-256)
- [ ] Temps réel / Streaming
- [ ] Statique

---

## 4. Architecture Technique & Composants RAG

```mermaid
flowchart LR
  A[API BOAMP<br/>Open Data DILA] -->|fetch_boamp.py<br/>jour par jour| B[data/raw JSONL]
  B --> C[Parsing + Normalisation<br/>+ Masquage PII]
  C --> D[Chunking récursif<br/>table-aware 512/64]
  D --> E[Embeddings<br/>e5-small / bge-m3]
  E -->|batch 64 async| F[(Qdrant<br/>HNSW Cosine)]
  C --> G[(PostgreSQL 16<br/>avis + journal)]
  H[Question PME] --> I[FastAPI async]
  I --> J[Dense Qdrant + BM25<br/>fusion RRF Top-20]
  J --> K[Cross-Encoder<br/>Top-5]
  K --> L[LLM]
  L -->|SSE + citations| M[UI React<br/>Source Drawer]
  I -.-> N[Langfuse tracing]
```

| Composant | Choix | Justification |
|---|---|---|
| **Stratégie de Chunking** | [x] Recursive Character **structure-aware et table-aware** · [ ] Semantic · [ ] Parent-Document | Un avis est déjà structuré (synthèse + rubriques). Le découpage suit les rubriques (`### `), puis paragraphes, lignes et phrases. Un tableau de lots n'est jamais coupé au milieu d'une ligne et son en-tête est répété. Chaque chunk reçoit un **en-tête contextuel** (n° d'avis, objet, acheteur, département). Le Parent-Document sera évalué en S3 si le benchmark montre une perte de contexte. |
| **Taille de chunk visée** | **512 tokens** \| **Overlap : 64 tokens** (comparé à 256/32 dans le benchmark S2) | Mesurée avec le **vrai tokenizer** du modèle, en-tête inclus, pour ne jamais dépasser la fenêtre de 512 tokens de l'encodeur |
| **Modèle d'Embeddings** | **Dev : `intfloat/multilingual-e5-small`** (dimension **384**) · **Cible : `BAAI/bge-m3`** (dimension **1024**) | Corpus **100 % francophone** : un modèle anglais comme `all-MiniLM-L6-v2` (gabarit) serait inadapté. e5-small tourne vite sur CPU portable ; bge-m3 offre une meilleure qualité multilingue sur GPU. La dimension est lue automatiquement depuis le modèle. |
| **Base Vectorielle retenue** | [x] **Qdrant** (v1.9) · [ ] Milvus · [ ] pgvector | Voir `docs/S1/choix_base_vectorielle.md` |
| **Justification du choix** | **Filtrage de payload à chaud** dans le graphe HNSW : la requête « département 75 + date limite > X + catégorie SERVICES » renvoie exactement *k* résultats valides sans perte de recall. Index de payload (keyword/float), conteneur unique léger, API REST/gRPC, dashboard web pour l'audit. |
| **Reranker (Cross-Encoder)** | **`BAAI/bge-reranker-base`** (imposé) comparé en S3 à **`BAAI/bge-reranker-v2-m3`** (multilingue) | Choix tranché par mesure sur le Golden Dataset (Recall@5, latence < 150 ms), pas au ressenti |
| **LLM de Génération** | **Gemini via API** (offre gratuite Google AI Studio, sans carte bancaire), utilisé à partir de la S3 · **Ollama** en local en option | Sélection par variable `LLM_PROVIDER`. Tous les tests utilisent un **mock** (zéro coût). |
| **Stockage relationnel** | **PostgreSQL 16** (asyncpg) | Table `avis` (métadonnées structurées → futur Text-to-SQL BI) + table `ingestion_runs` (journal d'audit MLOps) |

---

## 5. Métriques Quantitatives & SLAs

| Métrique | Définition / Outil | Objectif Cible (KPI) |
|---|---|---|
| **Recall@5 (Retrieval)** | L'avis attendu figure parmi les 5 premiers avis distincts (benchmark S2, Golden Dataset S3) | **≥ 80 %** |
| **Recall@10 (Retrieval)** | Présence de l'avis de vérité dans le top-10 | **≥ 85 %** |
| **MRR@5 / NDCG@5** | Qualité du classement (rang du premier avis pertinent) | MRR **≥ 0,70** |
| **Faithfulness (Ragas)** | Absence d'hallucinations non sourcées | **≥ 0,85 / 1,00** |
| **Answer Relevance (Ragas)** | Adéquation directe à la question posée | **≥ 0,80 / 1,00** |
| **Context Recall (Ragas)** | Le contexte récupéré contient l'information de la vérité terrain | **≥ 0,80 / 1,00** |
| **Exactitude des dates limites** | Dates citées identiques à l'avis officiel (contrôle automatique sur le Golden Dataset) | **100 %** |
| **Latence First-Token (TTFT)** | Temps d'affichage du premier token en streaming | **< 800 ms** |
| **Latence retrieval complet** | Encodage + dense + BM25 + RRF + rerank | **< 200 ms** |
| **Latence E2E P95** | Temps total de complétion de la requête | **< 3,5 s** |
| **Insertion vectorielle** | Latence d'upsert par lot de 64 chunks (rapport d'ingestion) | **< 50 ms (p50)** |

---

## 6. Gestion des Risques & Garde-fous

| Risque | Garde-fou mis en place |
|---|---|
| **Hallucination** (date limite ou montant inventé → la PME rate le marché) | Injection systématique de la directive : *« Si l'information n'est pas présente dans les extraits ci-dessus, répondez explicitement que le corpus ne permet pas de conclure. »* Citation obligatoire `[Avis n°…]` avec lien BOAMP, contrôle Faithfulness ≥ 0,85 en CI à partir de S6. |
| **Données personnelles (PII)** : le champ `donnees` contient des noms, e-mails et téléphones de contacts | **Masquage avant vectorisation** (`app/ingestion/pii.py`) : les clés de contact sont supprimées et les e-mails et téléphones résiduels remplacés par `[EMAIL]`/`[TEL]`. Seuls les noms d'**organisations** sont conservés. Le brut n'est jamais versionné, seul l'échantillon nettoyé l'est. Tests unitaires dédiés. |
| **Protection des Secrets** | Variables d'environnement exclusivement (`.env` ignoré par Git, `.env.example` documenté), `POSTGRES_PASSWORD` obligatoire (`:?` dans Compose) |
| **Isolation Réseau** | Qdrant et PostgreSQL sur un réseau Docker privé `backend-net`, ports publiés sur **127.0.0.1** uniquement |
| **Gestion des accès aux documents** | Corpus 100 % public (open data). Le filtrage par payload prépare l'isolation multi-tenant (un espace par PME cliente) si des documents privés (DCE annotés) sont ajoutés. |
| **Qualité des données source** | Rectificatifs européens publiés comme de nouveaux avis, dates limites parfois en heure locale suffixée `+00:00`, départements sans zéro (`7`) : normalisation et tests dédiés, avertissement dans l'UI (« vérifiez la date sur l'avis officiel »). |
| **Dérive / obsolescence** | Ingestion quotidienne incrémentale. Filtre par défaut sur les avis encore ouverts (date limite ≥ aujourd'hui). |
| **Limites de l'API publique** | Pagination jour par jour (plafond de 10 000 de l'API), retry exponentiel sur HTTP 429/5xx, politesse 0,5 s entre pages |
