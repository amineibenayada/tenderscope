# Benchmark du retrieval S3 : dense contre hybride contre hybride + reranker

- **Date :** 2026-12-12 | **Golden Dataset :** 15 questions (`data/benchmark_golden.json`)
- **Candidats :** 20 par voie | **RRF :** k = 60 | **Reranker :** `BAAI/bge-reranker-base` sur les 10 premiers (128 tokens)
- **Niveau :** avis distincts (chunks dédoublonnés), Top-5

| Configuration | Recall@5 | MRR@5 | Hit@1 | Latence retrieval moy. (ms) | p95 (ms) |
|---|---|---|---|---|---|
| Dense seul (S2) | 80% | 0.800 | 80% | 21.8 | 29.5 |
| Hybride dense + BM25 (RRF) | 87% | 0.867 | 87% | 22.9 | 26.2 |
| Hybride + reranker (S3) | 87% | 0.867 | 87% | 506.9 | 531.9 |

## Latence par étape (configuration S3)

| Étape | Moyenne (ms) | p95 (ms) | Seuil SLA (ms) | Statut |
|---|---|---|---|---|
| 1. Encodage requête (E5) | 17.0 | 18.5 | < 30 | Validé |
| 2. Recherche dense Qdrant (Top-20) | 6.2 | 7.3 | < 40 | Validé |
| 3. Recherche BM25 (Top-20) | 1.2 | 1.3 | < 15 | Validé |
| 4. Fusion RRF | 0.1 | 0.1 | < 5 | Validé |
| 5. Reranking Cross-Encoder (10 → 5) | 483.5 | 499.7 | < 150 | Hors SLA |

## Rang de l'avis attendu par question (— = absent du Top-5)

| ID | Type | Question | Dense | Hybride | Hybride + reranker |
|---|---|---|---|---|---|
| G01 | synonymie + géographie | Quel acheteur public cherche un prestataire pour préparer et livrer des repas froids aux collèges de Meurthe-et-Moselle, et jusqu'à quand peut-on répondre ? | 1 | 1 | 1 |
| G02 | chiffre précis | Combien de badges télépéage le Département de l'Ain peut-il commander au maximum par période ? | 1 | 1 | 1 |
| G03 | vocabulaire métier | Quel département lance des études sur les chutes de blocs et les talus instables, et comment l'accord-cadre est-il exécuté ? | 1 | 1 | 1 |
| G04 | entité rare (référence interne) | À quoi correspond la référence 27SRP03 et quelle est sa date limite ? | — | 1 | 1 |
| G05 | reformulation | Le Conseil départemental du Gard cherche-t-il un garage pour entretenir ses poids lourds et ses engins de travaux publics ? | 1 | 1 | 1 |
| G06 | sigle technique | Quelle ville veut faire passer la gestion technique centralisée de ses bâtiments communaux sur IP ? | 1 | 1 | 1 |
| G07 | synonymie (échec S2) | Je vends des luminaires pour l'éclairage des rues : y a-t-il un marché en Haute-Savoie ? | — | — | — |
| G08 | synonymie (échec S2) | Une commune de Mayotte cherche-t-elle un prestataire de cantine pour ses écoles ? | — | — | — |
| G09 | détail des lots (échec S2) | Combien de lots compte le marché de nettoyage de locaux de la Communauté d'agglomération du Grand Dax ? | 1 | 1 | 1 |
| G10 | acheteur + géographie | Qui recherche un service de transport et de stockage de fonds et de valeurs en Île-de-France ? | 1 | 1 | 1 |
| G11 | chiffre précis | Quelle surface de bureaux la CCI des Landes fait-elle nettoyer à Mont-de-Marsan et à Dax ? | 1 | 1 | 1 |
| G12 | entité rare (nom propre) | Où se trouve le pont Bailey à réparer et qui est l'acheteur ? | 1 | 1 | 1 |
| G13 | entité rare (nom propre) | Quel ouvrage Eau17 veut-il réhabiliter à Pons ? | 1 | 1 | 1 |
| G14 | acheteur précis | Quel type de prestation Les Eaux de Mayotte recherchent-elles pour leur siège ? | 1 | 1 | 1 |
| G15 | géographie implicite | Quelle ville du Pays basque commande des repas en liaison froide pour ses restaurants scolaires et ses accueils de loisirs ? | 1 | 1 | 1 |
