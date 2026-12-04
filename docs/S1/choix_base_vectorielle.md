# Fiche de choix argumentée — Base vectorielle

**Décision : Qdrant v1.9 (conteneur Docker), distance Cosine, index HNSW m=16 / ef_construct=100.**

## 1. Besoins propres à TenderScope

| Besoin | Pourquoi c'est critique pour nos avis de marchés |
|---|---|
| **B1. Filtrage par métadonnées pendant la recherche** | Une PME ne cherche jamais « dans tout le BOAMP » : elle filtre par **département**, **type de marché**, **CPV** et **date limite encore ouverte**. |
| **B2. Pas de perte de recall avec filtres** | Avec un post-filtrage naïf (top-100 puis filtre « département 75 »), il peut ne rester que 2 résultats valides. Il faut *k* résultats valides garantis. |
| **B2bis. Latence** | La recherche Top-20 doit tenir dans un budget de **< 40 ms** (sur un retrieval total < 200 ms), même avec filtres. |
| **B3. Simplicité d'orchestration locale** | Projet mené seul : une commande `docker compose up -d` doit suffire. |
| **B4. Montée en charge** | Cible ≈ 5 M de chunks (historique complet du BOAMP). |
| **B5. Observabilité pour l'audit** | Visualiser la collection, les points et les payloads sans écrire de code. |

## 2. Comparaison

| Critère | **Qdrant** | Milvus | pgvector |
|---|---|---|---|
| B1/B2 Filtrage | ✅ **Filtrage intégré au parcours HNSW** + index de payload (keyword, float) | ✅ Filtrage scalaire | ⚠️ Pré/post-filtrage SQL : risque de recall dégradé ou de scan coûteux |
| B2bis Latence | ✅ Rust natif, HNSW en mémoire, `hnsw_ef` réglable par requête : quelques ms sur notre volumétrie | ✅ Très faible à grande échelle (index GPU possibles) | ⚠️ Correcte, mais sensible au plan SQL avec filtres |
| B3 Déploiement | ✅ **1 conteneur léger** | ❌ Lourd (etcd + MinIO + plusieurs services) | ✅ Déjà présent si PostgreSQL |
| B4 Échelle 5 M vecteurs | ✅ Quantization scalaire int8, vecteurs sur disque | ✅✅ Conçu pour > 50 M vecteurs | ⚠️ Acceptable, réglage délicat |
| B5 Observabilité | ✅ **Dashboard web** (port 6333) | ✅ Attu (outil séparé) | ❌ Requêtes SQL uniquement |
| API | REST + gRPC, client Python async | gRPC | SQL |
| Recommandation du module | ✅ Privilégié | — | — |

## 3. Justification finale

1. **B1 et B2 sont décisifs.** Qdrant évalue les prédicats de payload pendant la navigation dans le graphe HNSW. La requête « *nettoyage de locaux, département 13, date limite après le 15/01* » renvoie exactement 5 avis valides, sans perte de recall. Nos champs filtrables sont indexés : `departement`, `category`, `type_marche`, `cpv`, `section`, `doc_id` en *keyword*, et `date_limite_ts` en *float* pour les filtres de plage.
2. **Latence (B2bis)** : moteur écrit en Rust et index HNSW en mémoire. La latence de recherche est **mesurée et affichée** par `scripts/search_test.py` (encodage et recherche séparés), avec `--ef` pour démontrer en direct le compromis précision/latence.
3. **B3** : un seul conteneur, volume nommé `qdrant_data`, healthcheck, prêt en quelques secondes.
4. **PostgreSQL reste utile, mais pour un autre rôle** : métadonnées relationnelles (table `avis`) pour le futur copilote BI Text-to-SQL, et journal MLOps (`ingestion_runs`). Chaque base fait ce qu'elle fait de mieux.
5. **Pourquoi pas Milvus** : sa puissance au-delà de 50 M de vecteurs n'est pas nécessaire (cible ≈ 5 M) et son coût d'exploitation local est disproportionné.

## 4. Paramètres retenus

| Paramètre | Valeur | Raison |
|---|---|---|
| Distance | **Cosine** | Standard RAG, insensible à la norme. Nos vecteurs sont normalisés L2, donc cosinus = produit scalaire. |
| HNSW `m` | 16 | Bon compromis mémoire/recall (32 liens par nœud en couche 0) |
| HNSW `ef_construct` | 100 | Qualité de construction du graphe (valeur du gabarit) |
| `hnsw_ef` (recherche) | 128 | Réglable par requête (`--ef`) : compromis précision/latence démontrable |
| Version serveur / client | v1.9.0 / `qdrant-client>=1.9,<1.10` | Versions alignées (gabarit du module), pas d'incompatibilité d'API |
