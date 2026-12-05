# Benchmark initial du retrieval — 2 stratégies de chunking

- **Date d'exécution :** 2026-12-05
- **Modèle d'embeddings :** `intfloat/multilingual-e5-small` | **Distance :** Cosine | **Index :** HNSW
- **Jeu de test :** 10 questions reformulées à la main, vérité terrain = n° d'avis BOAMP (`data/benchmark/questions_s2.json`)
- **Niveau d'évaluation :** avis distincts (dédoublonnage des chunks), top-5

| Collection | Chunks | Recall@5 | MRR@5 | Hit@1 | Latence moy. (ms) | Latence p95 (ms) |
|---|---|---|---|---|---|---|
| `tenderscope_c256` | 6815 | 70% | 0.520 | 40% | 6.2 | 10.9 |
| `tenderscope_c512` | 3941 | 60% | 0.500 | 40% | 12.2 | 25.6 |

## Détail par question (rang de l'avis attendu, — = absent du top-5)

| ID | Question | tenderscope_c256 | tenderscope_c512 |
|---|---|---|---|
| Q01 | Un département lorrain cherche un traiteur pour préparer et livrer des repas froids à ses collèges | 1 | 1 |
| Q02 | Badges de péage autoroutier pour les véhicules d'une collectivité de l'Ain | 1 | 1 |
| Q03 | Expertise géotechnique sur les éboulements rocheux et les talus instables en Ardèche | 2 | 2 |
| Q04 | Travaux de remise en état d'un pont à Saint-Just | 1 | 1 |
| Q05 | Garage pour entretenir les camions, tracteurs et engins de chantier d'une collectivité du Gard | 1 | 1 |
| Q06 | Mise en place d'un système de pilotage à distance des équipements techniques des bâtiments municipaux | 2 | 2 |
| Q07 | Achat de luminaires pour l'éclairage des rues en Haute-Savoie | — | — |
| Q08 | Cantine et repas pour les écoles d'une commune de Mayotte | — | — |
| Q09 | Ménage et entretien des bureaux et bâtiments publics dans les Landes | — | — |
| Q10 | Convoyage sécurisé d'argent liquide et de valeurs en Île-de-France | 5 | — |

## Conclusion et décision

**Décision S2 : chunks de 256 tokens (overlap 32)** pour la suite du projet. Sur ce jeu, 256 obtient un Recall@5 de 70 % et 512 de 60 % ; le MRR@5 est de 0,520 contre 0,500. La seule différence porte sur Q10 (rang 5 contre absent). La latence de recherche est aussi plus faible (6,2 ms en moyenne contre 12,2 ms), alors que la collection compte 1,7 fois plus de points.

**Interprétation.**
- Des chunks courts (132 tokens en moyenne) gardent un vecteur centré sur une seule idée : l'objet, un lot, un critère.
- Un chunk de 512 tokens mélange plusieurs rubriques (procédure, critères, lots), ce qui dilue le signal sémantique.
- Contrepartie : chaque avis produit 4,8 chunks au lieu de 2,8. L'index est donc plus gros et le contexte envoyé au LLM plus fragmenté. Le Top-k dédoublonné par avis (déjà en place) et le reranker de S3 compensent ce point.

**Analyse des 3 échecs communs (Q07, Q08, Q09) : ils ne viennent pas du chunking.**

| Question | Cause | Réponse prévue en S3 |
|---|---|---|
| Q07 « luminaires… éclairage des rues » | L'avis parle de « lanternes » et d'« éclairage public » : écart de vocabulaire | BM25 + fusion RRF, puis reranker Cross-Encoder |
| Q08 « cantine… écoles » | L'avis parle de « restauration scolaire » : synonymie métier | Reranker et enrichissement des requêtes |
| Q09 « …dans les Landes » | Le département est porté par le payload, pas par le vecteur. Avec le filtre `-d 40`, l'avis remonte aux rangs 2 à 5 (voir `docs/S2/preuves/demo_recherches.txt`) | Extraction automatique des filtres (département, catégorie) à partir de la question |

**Limites.**
- 10 questions forment un petit échantillon : un point de Recall vaut 10 %, et l'écart observé (1 question) n'est pas statistiquement significatif.
- Le Golden Dataset de S3, avec des triplets question / contexte / réponse, servira à confirmer ou réviser ce choix.
- Modèle de développement : e5-small (384 dimensions). Le modèle cible bge-m3 sera comparé sur le même protocole.

**Reproduire :**
```
python scripts/ingest.py --collection tenderscope_c256 --chunk-size 256 --chunk-overlap 32 --recreate --skip-postgres
python scripts/ingest.py --collection tenderscope_c512 --chunk-size 512 --chunk-overlap 64 --recreate --skip-postgres
python scripts/benchmark_chunking.py
```
Rapports bruts : `reports/benchmark_chunking.json` et `reports/ingestion_*.json`.
