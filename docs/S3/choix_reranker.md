# Choix du reranker par la mesure — Séance 3

Mêmes 20 candidats hybrides (dense + BM25 + RRF) pour chaque configuration ; Golden Dataset de 15 questions ; CPU (aucun GPU) ; seuil SLA du reranking : < 150 ms.

| Configuration | Recall@5 | MRR@5 | Hit@1 | Latence moy. (ms) | p95 (ms) | SLA < 150 ms |
|---|---|---|---|---|---|---|
| Hybride sans reranker (RRF seul) | 87% | 0.867 | 87% | 0.0 | 0.0 | — |
| bge-reranker-base · 256 tokens · Top-20 | 87% | 0.867 | 87% | 2062.3 | 2211.1 | Hors SLA |
| bge-reranker-base · 128 tokens · Top-10 | 87% | 0.867 | 87% | 522.8 | 556.6 | Hors SLA |
| mmarco-mMiniLMv2-L12-H384-v1 · 256 tokens · Top-20 | 87% | 0.867 | 87% | 1562.2 | 1625.5 | Hors SLA |
| mmarco-mMiniLMv2-L12-H384-v1 · 128 tokens · Top-20 | 87% | 0.833 | 80% | 732.1 | 767.9 | Hors SLA |
| mmarco-mMiniLMv2-L12-H384-v1 · 128 tokens · Top-10 | 87% | 0.833 | 80% | 418.3 | 476.5 | Hors SLA |

**Décision :** `bge-reranker-base` sur les **10 premiers candidats RRF, textes tronqués à 128 tokens**.
- La latence est divisée par 4 (2 062 → 523 ms) sans perte de qualité : Recall@5, MRR et Hit@1 restent identiques à la configuration 20 × 256.
- Le modèle multilingue `mmarco-mMiniLMv2` est un peu plus rapide (418 ms), mais moins précis (Hit@1 de 80 % contre 87 %) : il n'est pas retenu.
- **Aucune configuration ne tient 150 ms sur CPU** : environ 50 ms par paire question/passage. Sur GPU, 10 paires prennent environ 20 ms. Ce point est prévu pour le déploiement.
