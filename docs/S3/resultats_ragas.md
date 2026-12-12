# Résultats Ragas — Séance 3

- **Date :** 2026-12-12 | **Questions :** 5 (`data/benchmark_golden.json`)
- **Générateur :** `gemini-3.5-flash-lite` | **Juge :** `gemini-3.1-flash-lite` | **Reranker :** `BAAI/bge-reranker-base`

| ID | Question | Faithfulness ≥ 0,85 | Answer Relevance ≥ 0,80 | Context Recall ≥ 0,80 |
|---|---|---|---|---|
| G01 | Quel acheteur public cherche un prestataire pour préparer et livrer des repas froids aux collèges de Meurthe-et-Moselle, et jusqu'à quand peut-on répondre ? | — | — | 1.00 ✅ |
| G02 | Combien de badges télépéage le Département de l'Ain peut-il commander au maximum par période, pour chaque lot ? | 1.00 ✅ | 0.91 ✅ | 0.75 ⚠️ |
| G03 | Quel département lance des études sur les chutes de blocs et les talus instables, et comment l'accord-cadre est-il exécuté ? | 1.00 ✅ | 0.93 ✅ | 1.00 ✅ |
| G04 | À quoi correspond la référence 27SRP03 et quelle est sa date limite ? | 1.00 ✅ | 0.97 ✅ | 1.00 ✅ |
| G05 | Le Conseil départemental du Gard cherche-t-il un garage pour entretenir ses poids lourds et ses engins de travaux publics ? | 1.00 ✅ | 0.96 ✅ | 1.00 ✅ |
| **MOYENNE** | | **1.00 ✅** | **0.94 ✅** | **0.95 ✅** |

## Latence moyenne et budget de tokens

| Étape | Moyenne (ms) | Seuil (ms) |
|---|---|---|
| encode | 56.0 | < 30 |
| dense | 9.1 | < 40 |
| sparse | 2.3 | < 15 |
| rrf | 0.1 | < 5 |
| rerank | 1284.9 | < 150 |
| ttft | 1111.9 | < 600 |
| total | 2462.5 | < 1000 |

Tokens par question (moyenne) : 1297.4 en entrée, 128.8 en sortie.

## Réponses générées

**G01 — Quel acheteur public cherche un prestataire pour préparer et livrer des repas froids aux collèges de Meurthe-et-Moselle, et jusqu'à quand peut-on répondre ?**

> Le Conseil départemental de Meurthe-et-Moselle recherche un prestataire pour la confection et la livraison de repas en liaison froide pour les besoins du Département et des collèges de Meurthe-et-Moselle [Avis BOAMP 26-116304]. La date limite de réponse pour cet avis est fixée au 7 janvier 2027 à 16h00 [Avis BOAMP 26-116304].

**G02 — Combien de badges télépéage le Département de l'Ain peut-il commander au maximum par période, pour chaque lot ?**

> Pour le lot n°2, le Département de l'Ain peut commander un maximum de 130 badges télépéage pour la période initiale et chaque période de reconduction éventuelle [Avis BOAMP 26-116306]. Pour le lot n°1, le maximum est de 670 badges télépéage pour la période initiale et chaque période de reconduction éventuelle [Avis BOAMP 26-116306]. Cela représente un total maximal de 520 badges pour le lot n°2 et de 2 680 badges pour le lot n°1 sur la durée totale de l'accord-cadre [Avis BOAMP 26-116306].

**G03 — Quel département lance des études sur les chutes de blocs et les talus instables, et comment l'accord-cadre est-il exécuté ?**

> Le Département de l'Ardèche lance des études de risques de chutes de blocs, de talus instables et de surveillance des équipements [Avis BOAMP 26-116309]. Cet accord-cadre est exécuté par l'émission de bons de commande [Avis BOAMP 26-116309]. Les prestations sont réglées par des prix unitaires [Avis BOAMP 26-116309]. L'exécution des prestations débute à compter de la date de notification du contrat [Avis BOAMP 26-116309].

**G04 — À quoi correspond la référence 27SRP03 et quelle est sa date limite ?**

> La référence 27SRP03 correspond à la réhabilitation du pont de Saint Just, un marché de travaux lancé par le Département de l'Ardèche (dép. 07) [Avis BOAMP 26-116311]. La date limite de réponse pour cette consultation est fixée au 29 janvier 2027 à 12h00 [Avis BOAMP 26-116311].

**G05 — Le Conseil départemental du Gard cherche-t-il un garage pour entretenir ses poids lourds et ses engins de travaux publics ?**

> Le Conseil départemental du Gard recherche effectivement des prestataires pour l'entretien et la réparation de sa flotte de véhicules, de poids lourds, d'engins agricoles et d'engins de TP [Avis 26-116316]. Cet accord-cadre multi-attributaires concerne notamment les engins de travaux publics et les pelles mécaniques de marques Liebherr et Caterpillar dans le département du Gard [Avis 26-116316]. La date limite de réponse pour cette consultation est fixée au 5 janvier 2027 à 16h00 [Avis 26-116316].

