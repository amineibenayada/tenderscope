# Fiche d'Évaluation MLOps & Benchmark RAG — Séance 3

## Mesure Quantitative de la Qualité du Retrieval & de la Génération

---

### 1. Fiche d'Identité de l'Évaluation

- **Nom du Projet :** TenderScope : copilote RAG hybride de veille des marchés publics (BOAMP) pour PME
- **Membres de l'Équipe :** KHEBITI Abdelatif (projet individuel)
- **Modèle d'Embeddings (Bi-Encoder) :** `intfloat/multilingual-e5-small` (384 dimensions, multilingue), avec Qdrant v1.9, HNSW (m = 16, ef_construct = 100) et distance Cosine
- **Modèle de Reranking (Cross-Encoder) :** `BAAI/bge-reranker-base`, appliqué aux 10 meilleurs candidats RRF, textes tronqués à 128 tokens (choix mesuré, voir `docs/S3/choix_reranker.md`)
- **LLM générateur :** `gemini-3.5-flash-lite` (API compatible OpenAI, streaming)
- **LLM Évaluateur (Judge) :** `gemini-3.1-flash-lite` (quota gratuit distinct de celui du générateur)
- **Corpus :** 1 432 avis BOAMP réels (27/11 → 03/12/2026), soit 6 815 chunks de 256 tokens
- **Golden Dataset :** 15 triplets (question, réponse de référence, avis attendu) : `data/benchmark_golden.json`

---

### 2. Tableau Comparatif : Impact du Reranker sur le Retrieval

**Question de Test (entité rare, référence interne) :** « À quoi correspond la référence 27SRP03 et quelle est sa date limite ? »

| Rang | Document / Chunk ID (Recherche Dense Seule) | Score Cosine | Document / Chunk ID (Après Hybride + Reranker Cross-Encoder) | Score Cross-Encoder |
|---|---|---|---|---|
| 1 | 26-116017 (assurance aéronefs, Météo-France) ❌ | 0,843 | **26-116311** (27SRP03, pont de Saint Just) ✅ (BM25 n° 2) | 0,130 |
| 2 | 26-114906 (eau de source, Alpes-Maritimes) ❌ | 0,840 | **26-116311** (autre chunk du même avis) ✅ (BM25 n° 3) | 0,076 |
| 3 | 26-115899 (Université de Lorraine) ❌ | 0,840 | **26-116311** (autre chunk) ✅ (dense n° 6, BM25 n° 1) | 0,053 |
| 4 | 26-116076 (maintenance ENSAIT) ❌ | 0,839 | 26-114906 ❌ | 0,000 |
| 5 | 26-115408 (enrobés, Indre) ❌ | 0,839 | 26-114715 ❌ | 0,000 |

**Analyse qualitative :**
- **Recherche dense seule.** « 27SRP03 » est un code sans sens sémantique : l'embedding ne sait pas le représenter. Les 5 résultats sont hors sujet, avec des scores cosinus presque identiques (0,839 à 0,843), donc le modèle « hésite » entre des avis sans rapport.
- **Voie BM25.** Elle retrouve le terme exact « 27srp03 » (tokenisation sans accents, codes conservés) et place l'avis 26-116311 en tête de sa liste.
- **Fusion RRF (k = 60).** Elle combine les rangs des deux voies sans biais d'échelle (cosinus borné contre score BM25 non borné).
- **Cross-Encoder.** Il lit la question et le passage ensemble, puis place en tête le chunk « Fiche synthèse », celui qui contient l'objet et la date limite, avec un score nettement séparé du bruit (0,130 contre 0,000).
- **Résultat.** Le LLM reçoit le bon contexte et répond : « Réhabilitation du pont de Saint Just, Département de l'Ardèche [Avis BOAMP 26-116311], date limite le 29 janvier 2027 à 12h00. »
- **Sur tout le Golden Dataset (15 questions).** Le Recall@5 passe de 80 % (dense) à 87 % (hybride), et le Hit@1 de 80 % à 87 % (`docs/S3/benchmark_retrieval_s3.md`).

---

### 3. Métriques d'Évaluation Ragas (Golden Dataset Benchmark)

Script : `python scripts/evaluate_ragas.py --limit 5`. Pipeline complet → réponse de `gemini-3.5-flash-lite` → notation par le juge `gemini-3.1-flash-lite`. Détail : `docs/S3/resultats_ragas.md` et `reports/ragas_s3.json`.

| ID Question | Question Posée | Faithfulness (Fidélité) ≥ 0.85 | Answer Relevance ≥ 0.80 | Context Recall ≥ 0.80 |
|---|---|---|---|---|
| Q1 (G01) | Repas froids des collèges de Meurthe-et-Moselle : acheteur et date limite ? | — (*) | — (*) | 1,00 ✅ |
| Q2 (G02) | Nombre maximum de badges télépéage par lot (Département de l'Ain) ? | 1,00 ✅ | 0,91 ✅ | 0,75 ⚠️ |
| Q3 (G03) | Études chutes de blocs : quel département, quelle exécution ? | 1,00 ✅ | 0,93 ✅ | 1,00 ✅ |
| Q4 (G04) | Référence 27SRP03 et date limite ? | 1,00 ✅ | 0,97 ✅ | 1,00 ✅ |
| Q5 (G05) | Garage pour les poids lourds du Gard ? | 1,00 ✅ | 0,96 ✅ | 1,00 ✅ |
| **MOYENNE** | **Score Global du Moteur** | **1,00 / 1.00** ✅ | **0,94 / 1.00** ✅ | **0,95 / 1.00** ✅ |

(*) Deux notes de G01 n'ont pas pu être calculées : coupures réseau pendant l'appel au juge, avec une erreur de connexion journalisée. La réponse de G01 a été vérifiée à la main : acheteur et date limite exacts, avec citation de l'avis 26-116304.

**Avant / après la décision MLOps de la section 5** (mêmes 5 questions, `reports/ragas_s3_v1_avant_correctif.json`) :

| Métrique | Version 1 | Version 2 (Fiche synthèse ajoutée + référence G02 corrigée) |
|---|---|---|
| Faithfulness | 0,70 ⚠️ | **1,00** ✅ |
| Answer Relevance | 0,74 ⚠️ | **0,94** ✅ |
| Context Recall | 0,70 ⚠️ | **0,95** ✅ |

---

### 4. Décomposition Budgétaire de la Latence

Mesures réelles sur le PC de développement (CPU 14 cœurs, **sans GPU**) : moyennes sur les 15 questions du Golden Dataset (`reports/benchmark_s3.json`) ; TTFT moyen sur 5 générations (`reports/ragas_s3.json`).

| Étape Technique du Pipeline RAG | Latence Mesurée (ms) | Seuil de Tolérance SLA (ms) | Statut |
|---|---|---|---|
| 1. Encodage de la requête (Bi-Encoder) | 17,0 | < 30 ms | [x] Validé [ ] Hors SLA |
| 2. Recherche Dense Qdrant (HNSW Top-20) | 6,2 | < 40 ms | [x] Validé [ ] Hors SLA |
| 3. Recherche Sparse BM25 (Top-20) | 1,2 | < 15 ms | [x] Validé [ ] Hors SLA |
| 4. Fusion par Rangs RRF | 0,1 | < 5 ms | [x] Validé [ ] Hors SLA |
| 5. Reranking Cross-Encoder (10 → Top-5) | 483,5 | < 150 ms | [ ] Validé [x] Hors SLA |
| 6. Time-to-First-Token (TTFT) LLM | 1 112 | < 600 ms | [ ] Validé [x] Hors SLA |
| **LATENCE TOTALE AVANT AFFICHAGE** | **≈ 1 619** (507 + 1 112) | **< 1000 ms** | [ ] CONFORME (hors SLA, cause : CPU et API gratuite) |

**Lecture :**
- Toute la partie « recherche » (encodage, dense, BM25, RRF) tient en **environ 25 ms**, très en dessous de son budget (90 ms).
- **Optimisations mesurées :**
  - reranker réglé sur 10 × 128 tokens au lieu de 20 × 256 : 2 062 → 523 ms ;
  - encodage gardé dans le thread principal : retrieval total 1 261 → 507 ms, car PyTorch lancé dans deux threads ralentissait le Cross-Encoder.
- **Dépassements restants :** le Cross-Encoder sur CPU (environ 48 ms par paire), et le TTFT de l'API Gemini gratuite (0,9 à 2 s selon la charge et le réseau).
- Sur GPU, un `bge-reranker-base` traite 10 paires en environ 20 ms. La conformité au SLA relève donc de l'infrastructure, prévue pour le déploiement.

**Budget de tokens (moyenne sur 5 questions) :** 1 297 tokens en entrée (prompt système + 5 chunks de 256 tokens maximum + Fiche synthèse de l'avis n° 1) et 129 tokens en sortie. Le contexte est borné par construction : au plus 6 chunks, soit environ 1 500 tokens.

---

### 5. Analyse des Échecs & Décisions MLOps

1. **Cas d'hallucination détecté (si Faithfulness < 0,85) :**
   Première évaluation : Faithfulness moyenne de 0,70. Deux cas ont été analysés en lisant les chunks récupérés.
   - **G02 (Faithfulness 0,00).** La réponse annonçait « un maximum de 13… », un texte tronqué.
     - L'avis a **deux lots** : 670 badges pour les véhicules légers et 130 pour les poids lourds. Le modèle citait le lot 2, mais sa sortie a été coupée : la limite de 400 tokens inclut les tokens de réflexion de Gemini.
     - De plus, la **réponse de référence était fausse** : elle ne citait que le lot 1. C'est la preuve de la nécessité d'une validation humaine du Golden Dataset.
     - Corrections : limite portée à 1 024 tokens, et référence G02 réécrite avec les deux lots.
   - **G01 (Answer Relevance 0,00).** Le modèle a répondu « Je ne trouve pas cette information dans les avis fournis. ».
     - Ce n'est pas une hallucination, mais l'application correcte de la règle anti-hallucination du prompt.
     - En revanche, les 5 chunks retenus venaient tous des « Détails de l'avis ». Aucun ne contenait la **Fiche synthèse** (acheteur, date limite).
   - **Après correction :** Faithfulness de 1,00 ; aucune affirmation non justifiée sur les 4 réponses notées.

2. **Décision d'architecture prise :**
   - **Hybride dense + BM25 + RRF adopté.** Il apporte +7 points de Recall@5 sur le Golden Dataset, en récupérant les entités rares (références internes, codes) que l'embedding ne sait pas représenter, pour un surcoût de 2 ms seulement.
   - **Reranker réglé sur 10 candidats × 128 tokens** au lieu de 20 × 256 : la latence est divisée par 4 (2 062 → 523 ms) sans perte de qualité (Recall@5 et Hit@1 identiques, 87 %). Le modèle multilingue `mmarco-mMiniLMv2` a été testé : il est un peu plus rapide (418 ms) mais moins précis (Hit@1 à 80 %), donc il n'est pas retenu.
   - **Fiche synthèse toujours ajoutée au contexte.** La Fiche synthèse (chunk 000 : objet, acheteur, département, date limite) de l'avis classé n° 1 est systématiquement ajoutée, pour environ 150 tokens de plus. Effet mesuré : Context Recall de 0,70 → 0,95 et Answer Relevance de 0,74 → 0,94.
   - **Prompt système anti-hallucination :** réponse uniquement depuis le contexte, source obligatoire [Avis …] après chaque fait, et phrase de refus imposée si l'information est absente.
   - **Limite identifiée.** Deux questions restent en échec dans toutes les configurations (G07 « luminaires » contre « lanternes », G08 « cantine » contre « restauration scolaire »). Ce sont des synonymies métier que ni le modèle d'embedding léger ni BM25 ne relient. Pistes pour la suite : modèle cible `bge-m3`, et enrichissement de la requête par le LLM (synonymes, codes CPV).
