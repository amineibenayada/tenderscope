# Benchmark initial du retrieval — 2 stratégies de chunking

> **Ce fichier est généré automatiquement** par `scripts/benchmark_chunking.py` à partir des
> collections réellement indexées. Aucun chiffre n'est saisi à la main (règle anti-vibe-check).

## Protocole

| Élément | Valeur |
|---|---|
| Stratégie A | Récursif structure-aware, **256 tokens / overlap 32** → collection `tenderscope_c256` |
| Stratégie B | Récursif structure-aware, **512 tokens / overlap 64** → collection `tenderscope_c512` |
| Corpus | Identique pour A et B (même fichier `data/raw/boamp/*.jsonl`) |
| Modèle | Identique (`EMBEDDING_MODEL_NAME`), distance Cosine, HNSW m=16 |
| Questions | 10 questions **reformulées à la main** dans le vocabulaire d'une PME (`data/benchmark/questions_s2.json`), vérité terrain = n° d'avis BOAMP |
| Métriques | Recall@5 et MRR@5 au niveau **avis distincts**, Hit@1, latence moyenne et p95 |

## Reproduire

```bash
python scripts/build_benchmark_draft.py          # tire 10 avis variés -> brouillon
# -> rédiger le champ "question" de chaque entrée (sans recopier l'objet)
make bench-collections                           # ou les 2 commandes ingest.py
python scripts/benchmark_chunking.py
```

## Résultats

*À générer : exécuter les commandes ci-dessus. Ce fichier sera remplacé par le tableau de résultats.*
