# Séance 7 : déploiement Docker et Kubernetes

## Production locale

```bash
docker compose -f docker-compose.prod.yml up --build -d
docker compose -f docker-compose.prod.yml ps
```

Interface : http://localhost:3000 · Swagger : http://localhost:8000/docs · Qdrant : http://localhost:6333/dashboard

Au premier lancement, le service `models` télécharge environ 430 Mo de modèles dans un volume, puis s'arrête. Le backend attend que Qdrant, PostgreSQL et les modèles soient prêts ; l'interface attend le backend. Les volumes sont ceux du développement : les avis déjà indexés sont réutilisés.

## Pourquoi ONNX Runtime

La grille impose une image backend de moins de 350 Mo. PyTorch dépasse à lui seul cette taille. En production, les mêmes modèles (E5 et `bge-reranker-base`) sont exécutés par ONNX Runtime avec des poids quantifiés en int8. PyTorch reste utilisé en développement ; la variable `INFERENCE_BACKEND` choisit le moteur.

La quantification modifie légèrement les scores : elle se valide sur le Golden Dataset, jamais au ressenti.

### Mesures (15 questions, i7-13650HX, sans GPU)

| Moteur | Candidats × tokens | Recall@5 | Hit@1 | Reranking | Recherche complète |
|---|---|---|---|---|---|
| PyTorch (S3) | 10 × 128 | 87 % | 87 % | 484 ms | 507 ms |
| ONNX int8, tous les cœurs | 10 × 128 | 87 % | 87 % | 1 104 ms | 1 162 ms |
| ONNX int8, 6 threads | 10 × 128 | 87 % | 87 % | 235 ms | 256 ms |
| ONNX int8, 6 threads | 10 × 96 | 87 % | 87 % | 152 ms | 172 ms |
| **ONNX int8, 6 threads (retenu)** | **8 × 96** | **87 %** | **87 %** | **135 ms** | **155 ms** |
| ONNX int8, 6 threads | 10 × 64 | 87 % | 87 % | 108 ms | 127 ms |

Objectifs : reranking < 150 ms, recherche complète < 200 ms. Une seconde série, avec le PC plus chargé, donne 158 ms et 178 ms : le reranking est donc à la limite de son objectif (135 à 158 ms en moyenne, 225 ms au maximum), et la recherche complète tient le sien. Ces séries enchaînent les questions. Dans l'interface, sur deux questions isolées posées après une pause, le reranking a pris 402 et 224 ms.

- **Threads.** Le processeur a 6 cœurs rapides et 8 cœurs économes. En les utilisant tous, les rapides attendent les lents à chaque couche du modèle, et les threads de l'embedder et du reranker se disputent les cœurs. Limiter le reranker à 6 threads et supprimer l'attente active de l'embedder divise le temps par 4,7.
- **Pourquoi pas 10 × 64 ?** L'en-tête de chaque chunk (avis, objet, acheteur) occupe déjà une bonne partie des 64 tokens : le reranker ne lirait presque plus le contenu.
- **Limite.** Sur 15 questions, une question vaut 7 points : ces résultats montrent l'absence de dégradation visible, pas une équivalence parfaite.

Taille de l'image backend : 335 Mo décompressée (109 Mo à télécharger). `docker images` peut afficher environ 445 Mo : avec le stockage containerd de Docker Desktop, il additionne les deux.

```bash
docker compose -f docker-compose.prod.yml run --rm --no-deps -v ./data:/app/data:ro backend python scripts/benchmark_onnx.py
```

## Sécurité

| Mesure | Où |
|---|---|
| Exécution sans root (UID 10001), capacités retirées, système de fichiers en lecture seule | `docker-compose.prod.yml`, `k8s/` |
| Aucun secret dans l'image | `.dockerignore` en liste blanche, `.env` lu à l'exécution |
| PostgreSQL sans port publié, autres ports sur 127.0.0.1 | `docker-compose.prod.yml` |
| Bases joignables depuis le backend seulement | `NetworkPolicy` |

## Kubernetes

```bash
docker build -f Dockerfile.backend -t tenderscope-backend:latest .
docker build -f Dockerfile.frontend --build-arg NEXT_PUBLIC_API_URL= -t tenderscope-frontend:k8s frontend
kubectl create namespace tenderscope
# créer le secret : commande dans k8s/secret.example.yaml
kubectl apply -k k8s
kubectl -n tenderscope get pods,svc,ingress,hpa
```

| Choix | Raison |
|---|---|
| Sondes `live` et `ready` séparées | Une panne de Qdrant retire le pod du trafic sans le redémarrer en boucle |
| HPA sur le CPU (2 à 8 pods, seuil 70 %) | Le reranker est l'étape qui sature le processeur |
| `proxy-buffering: off` sur l'Ingress | Sans cela, Nginx retiendrait le flux SSE jusqu'à la fin |
| StatefulSet pour Qdrant et PostgreSQL | Identité et volume stables |

Les manifests sont validés par rapport au schéma Kubernetes (kubeconform) ; ils n'ont pas encore été déployés sur un cluster.

## Passage à l'échelle (10 millions de documents)

- **Vecteurs** : 10 M d'avis × 4,8 chunks × 384 × 4 octets ≈ 74 Go en float32, environ 18 Go avec la quantification scalaire de Qdrant. Il faut alors plusieurs nœuds (sharding et réplication).
- **BM25** : l'index en mémoire du backend ne convient plus au-delà de quelques centaines de milliers de chunks. Il serait remplacé par les vecteurs creux de Qdrant ou par un moteur lexical dédié.
- **Reranker** : son coût ne dépend pas de la taille du corpus (10 candidats), mais du nombre de requêtes : HPA, ou GPU.
