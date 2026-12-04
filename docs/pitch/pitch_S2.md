# Pitch Démo Live Séance 2 — Ingestion & recherche vectorielle (4 min chrono)

> Grille : Stratégie de chunking /5 · Docker Compose /5 · Démo live Top-k /6 · Payload /2 · Q&A /2
> **Avant de passer** : conteneurs démarrés, collection indexée, 3 terminaux ouverts, requêtes testées la veille.

---

## Minute 1 — Corpus et stratégie de chunking (critère /5)

*(écran : `docs/S2/strategie_chunking.md` §2 + terminal avec le résumé de `ingest.py`)*

> « Le corpus : **[X] avis réels** du BOAMP collectés via l'API officielle sur [N] jours, soit **[Y] chunks** *(lire le résumé d'ingestion)*.
>
> Chaque avis est restructuré en deux sections : une **fiche synthèse** construite à partir des champs structurés (objet, acheteur, département, dates, critères) et des **rubriques détaillées** extraites du JSON imbriqué.
>
> Chunking **récursif structure-aware** à **512 tokens avec un overlap de 64**, mesurés avec le **vrai tokenizer** du modèle. On coupe d'abord entre rubriques, puis entre paragraphes. Les **tableaux ne sont jamais coupés au milieu d'une ligne** et leur en-tête est répété (c'est testé). Et une innovation : chaque chunk est préfixé d'un **en-tête contextuel** (numéro d'avis, objet, acheteur), sinon un chunk « critères : prix 60 % » ne dit pas de quel marché il parle.
>
> J'ai aussi préparé un **benchmark 256 contre 512 tokens** sur 10 questions, avec Recall@5 et MRR. »

## Minute 2 — Infrastructure Docker (critère /5)

*(terminal)*
```bash
docker compose ps
```
*(puis navigateur : http://localhost:6333/dashboard → collection `tenderscope_avis` → nombre de points → ouvrir un point → payload)*

> « Deux services, **Qdrant 1.9** et **PostgreSQL 16**, avec **volumes nommés persistants**, **healthchecks** et un **réseau privé**. Les ports sont publiés sur **127.0.0.1 uniquement**, et les secrets viennent du `.env`, qui n'est pas dans Git.
>
> Dans le dashboard : la collection, **[Y] points**, distance **Cosine**. Voici le **payload** d'un point : `doc_id`, `chunk_id`, `source_url`, `page`, `section`, `category`, `departement`, `cpv`, `date_limite`… et pour la traçabilité MLOps, le **modèle** et la **stratégie de chunking** qui ont produit ce vecteur. »

## Minute 3 — Démo live Top-k (critère /6)

```bash
# 1) Recherche sémantique pure : synonymes, pas de mot-clé exact
python scripts/search_test.py --query "entretien et dépannage des ordinateurs des agents"

# 2) Même besoin, filtré à chaud par département
python scripts/search_test.py --query "entretien et dépannage des ordinateurs des agents" --departement 75

# 3) Filtre combiné : catégorie + date limite encore ouverte
python scripts/search_test.py --query "rénovation énergétique d'un bâtiment scolaire" --category TRAVAUX --deadline-after 2026-12-15
```

> « Première requête : je n'utilise **aucun mot** de l'objet officiel, et les avis de **maintenance informatique** remontent avec des scores cosinus cohérents. C'est la recherche sémantique.
> Deuxième : le **même besoin filtré sur Paris**. Qdrant filtre **pendant** le parcours HNSW, donc j'obtiens bien 5 résultats valides, pas 5 résultats filtrés après coup.
> Troisième : filtre combiné **travaux + date limite encore ouverte**. Notez la latence affichée : encodage et recherche, quelques millisecondes. »

*(Adapter les requêtes aux avis réellement collectés : les tester la veille.)*

## Minute 4 — Questions / Réponses (critère /2)

| Question probable | Réponse |
|---|---|
| **Comment fonctionne HNSW ?** | Graphe multicouche « petit monde » : couches hautes clairsemées avec des liens longs pour naviguer vite, couche 0 dense pour converger vers les voisins. Recherche en **O(log N)** au lieu de O(N). |
| **Vos paramètres m et ef ?** | `m=16` : 16 voisins par nœud (32 en couche 0), compromis recall/mémoire. `ef_construct=100` : qualité de construction. `hnsw_ef=128` à la recherche, réglable par requête (`--ef`) pour arbitrer précision et latence. |
| **Pourquoi Cosine ?** | Mesure l'angle, insensible à la longueur du texte. Nos vecteurs sont **normalisés L2**, donc cosinus = produit scalaire : on peut passer en Dot sans changer les résultats. |
| **Coût mémoire ?** | PoC : 15 000 chunks × 384 dimensions × 4 octets ≈ **25 Mo**. Cible : 5 M de chunks × 1024 dimensions ≈ **21 Go** en float32, ramené à **~5 Go** avec la **quantization int8** de Qdrant, vecteurs originaux sur disque pour le rescoring. |
| **Pourquoi 512 tokens ?** | Fenêtre maximale de l'encodeur e5 (512). Un avis produit quelques chunks (valeur exacte dans le rapport d'ingestion) : 512 garde une rubrique entière, 256 est plus précis mais fragmente. C'est **mesuré** par le benchmark, pas supposé. |
| **Que se passe-t-il si on relance l'ingestion ?** | Les UUID sont **déterministes** (UUID v5) et chaque avis a une **empreinte SHA-256**. Un avis inchangé est ignoré, un avis modifié voit ses anciens chunks supprimés puis réindexés : **ingestion idempotente et incrémentale**. |
| **Asynchrone, concrètement ?** | `AsyncQdrantClient` : l'encodage d'un lot tourne dans un thread pendant que les upserts des lots précédents partent sur le réseau (concurrence bornée par sémaphore), avec retry exponentiel. La latence p50/p95 par lot de 64 est mesurée et comparée au SLA de 50 ms. |
| **Pré-filtrage vs post-filtrage ?** | Post-filtrage : top-100 puis filtre, il peut ne rester que 2 résultats. Pré-filtrage sans index : scan complet. Qdrant combine **index de payload + parcours HNSW conditionné** : exactement *k* résultats valides. |
| **Données personnelles ?** | Le JSON des avis contient des noms, e-mails et téléphones de contacts : supprimés ou masqués **avant** vectorisation, avec des tests unitaires dédiés. |

---

### Version combinée S1 + S2 (si l'enseignant accorde un seul passage)
1. **0:00-1:00** Minute 1 du pitch S1 (persona + pourquoi hybride).
2. **1:00-1:45** Architecture + choix Qdrant (minute 2 du pitch S1, version courte).
3. **1:45-2:30** `docker compose ps` + dashboard + payload.
4. **2:30-3:30** Deux requêtes live (sémantique pure, puis filtrée).
5. **3:30-4:00** Métriques cibles + backlog (US-01, US-02, US-15 faits) → questions.
