# Pitch Flash-Audit Séance 1 — Cadrage (4 min chrono)

> Grille : Problème métier /5 · Architecture RAG /5 · Métriques /4 · Backlog MoSCoW /4 · Pitch + Git /2
> À l'écran : README GitHub (schéma d'architecture), puis fiche de cadrage, puis backlog.

---

## Minute 1 — Problème métier, persona, douleur (critère /5)

> « Bonjour. Notre projet s'appelle **TenderScope**, un copilote RAG pour la veille des marchés publics.
>
> Notre utilisatrice, c'est **Sarah**, responsable commerciale d'une PME numérique de 40 personnes. Son chiffre d'affaires dépend des marchés publics. Le problème : le BOAMP publie **plusieurs centaines d'avis par jour**, et le jeu de données ouvert en compte **1,73 million d'annonces**. Sarah les lit un par un, puis cherche à la main la date limite, les critères et les justificatifs. Résultat : des marchés ratés et du temps commercial perdu.
>
> Pourquoi pas une simple recherche par mots-clés ? Parce que « infogérance », « maintenance du parc informatique » et « support des postes de travail » désignent le **même besoin** avec des mots différents. Il faut du **sémantique**. Mais le sémantique seul rate les **codes CPV**, les **numéros d'avis** et les **départements**. Il faut aussi du **lexical**. C'est exactement le cas d'usage d'un **RAG hybride**. »

## Minute 2 — Architecture RAG (critère /5)

*(montrer le schéma mermaid du README)*

> « Côté **ingestion** : on collecte les avis via l'**API open data officielle du BOAMP**, sous Licence Ouverte. On normalise des données très hétérogènes (formulaires nationaux, MAPA, eForms européens) et on **masque les données personnelles** de contact avant toute vectorisation. Ensuite : chunking structuré et embeddings multilingues. Le corpus est 100 % français, donc pas de modèle anglais : **e5-small** en développement, **bge-m3** en 1024 dimensions en cible.
>
> **Base vectorielle : Qdrant.** La raison est précise : nos utilisateurs filtrent toujours par **département, type de marché et date limite**. Qdrant applique ces filtres **pendant** le parcours du graphe HNSW, sans perte de recall. **PostgreSQL** stocke les métadonnées structurées, base d'un futur copilote BI Text-to-SQL.
>
> Côté **serving** : recherche **dense + BM25 fusionnée par RRF** en Top-20, **Cross-Encoder** pour garder le Top-5, LLM en **streaming SSE** avec **citations** vers l'avis officiel dans un Source Drawer. »

## Minute 3 — Métriques et backlog Must Have (critères /4 + /4)

*(montrer le tableau §5 de la fiche, puis le backlog)*

> « Nos objectifs sont chiffrés : **Recall@5 ≥ 80 %**, **Faithfulness ≥ 0,85**, **Answer Relevance ≥ 0,80**, **Time-to-First-Token < 800 ms**, retrieval complet **< 200 ms**. Et un KPI métier : **100 % d'exactitude sur les dates limites**, parce qu'une date inventée fait perdre un marché à la PME.
>
> Le backlog **Must Have** suit la feuille de route du module. Chaque User Story a des critères mesurables : par exemple « insertion < 50 ms par lot de 64 chunks » ou « HTTP 422 sur requête vide ». J'ai ajouté une User Story propre au sujet, **US-15 : masquage des données personnelles**, et une exclusion explicite en **Won't Have** : on ne rédige pas les réponses aux appels d'offres à la place de l'entreprise.
>
> Le dépôt GitHub est initialisé : `.gitignore` étanche, `.env.example`, Conventional Commits, CI GitHub Actions. »

## Minute 4 — Questions / Réponses (voir aussi pitch_S2.md)

| Question probable | Réponse courte |
|---|---|
| Pourquoi ce sujet et pas un rapport financier ? | Besoin réel et quotidien, données **officielles, ouvertes et volumineuses**, et la recherche hybride y est indispensable (codes CPV + synonymes métier). |
| Vos données sont-elles réelles ? | Oui : API officielle de la DILA, Licence Ouverte. Le script `fetch_boamp.py --stats` affiche le volume exact en direct. |
| Risque d'hallucination ? | Directive « le corpus ne permet pas de conclure », citation obligatoire de l'avis, Faithfulness ≥ 0,85 mesurée par Ragas, contrôle exact des dates limites sur le Golden Dataset. |
| Données personnelles ? | Les avis contiennent des contacts nominatifs : ils sont **masqués avant vectorisation**. Seul un échantillon nettoyé est dans Git, et des tests unitaires le vérifient. |
| Passage à l'échelle ? | 5 M de chunks en 1024 dimensions ≈ 21 Go en float32. Avec la quantization int8 de Qdrant ≈ 5 Go de RAM, vecteurs originaux sur disque. |
| Pourquoi pas pgvector puisque vous avez PostgreSQL ? | Le filtrage intégré au HNSW et le dashboard de Qdrant. Chaque base a son rôle : Qdrant pour les vecteurs, PostgreSQL pour le relationnel et le BI. |
