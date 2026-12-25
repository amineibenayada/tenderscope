# Séance 6 : stratégie de test et intégration continue

## Résultats

| Mesure | Valeur | Cible |
|---|---|---|
| Tests | 106, tous réussis | 100 % |
| Durée de la suite | 1 à 3 s | < 3 s |
| Couverture de `app/` | 90 % | ≥ 80 % |
| Appels réseau, appels LLM payants | 0 | 0 |

## Pyramide

| Niveau | Fichiers | Ce qui est vérifié |
|---|---|---|
| Unitaire | `test_chunking.py`, `test_normalize_pii.py`, `test_rag_pipeline.py`… | Découpage, masquage des données personnelles, bornes Pydantic, formule RRF calculée à la main |
| Intégration | `test_storage.py`, `test_llm_client.py`, `test_models.py` | Qdrant et PostgreSQL (`AsyncMock`), flux LLM et réessai sur 429, inférence ONNX sur de vrais mini-modèles |
| E2E | `test_api_endpoints.py` | API complète et **vrai moteur hybride**, par `httpx.AsyncClient` et `ASGITransport` |
| Sémantique (hors CI) | `scripts/evaluate_ragas.py`, `scripts/benchmark_s3.py` | Fidélité, pertinence, Recall@5 sur le Golden Dataset |

## Déterministe ou sémantique

Un LLM ne donne pas deux fois la même phrase : tester le texte exact d'une réponse produirait des échecs aléatoires. La CI ne teste donc que ce qui est déterministe : l'ordre des événements SSE, le contexte transmis au LLM, la présence des garde-fous dans le prompt, l'existence de chaque avis cité. La qualité des réponses se mesure à part, sur le Golden Dataset, avec un LLM juge et des seuils.

## Doublures

Seules les frontières du système sont simulées : client Qdrant, poids des modèles, API du LLM. BM25, la fusion RRF, le reclassement et l'API sont ceux de production. La fixture `no_network` fait échouer tout test qui tenterait une connexion sortante.

## Cas de panne couverts

| Panne | Comportement attendu |
|---|---|
| Qdrant arrêté | Repli sur BM25 (en mémoire), l'interface l'annonce |
| Refus injustifié du LLM (passage pertinent trouvé) | Question reposée une fois, une seule ; un second refus est conservé |
| LLM en erreur ou quota atteint | Événement `error` lisible (SSE) ou 503 (JSON) |
| Exception imprévue | Message générique : aucun détail technique envoyé au client |
| Dépendance absente | `/health/ready` renvoie 503, `/health/live` reste à 200 |

## Pipeline

`.github/workflows/ci.yml`, à chaque push et pull request : **backend** (Ruff, format, mypy, Pytest avec couverture), **frontend** (TypeScript, ESLint, build), puis **images** (construction, taille du backend, exécution sans root, manifests Kubernetes).
