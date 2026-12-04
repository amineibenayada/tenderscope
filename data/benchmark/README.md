# Jeu de questions du benchmark S2

`questions_s2.json` : 10 questions de référence. La vérité terrain est le numéro d'avis BOAMP (`expected_doc_ids`).

- **Corpus de référence figé** : avis de marché publiés du 27/11/2026 au 03/12/2026, collectés par
  `python scripts/fetch_boamp.py --reference`. Figer le corpus rend le benchmark **reproductible**.
- **Règle anti-vibe-check** : les questions sont reformulées dans le vocabulaire d'une PME, sans recopier
  l'objet officiel. Elles mesurent donc la compréhension sémantique et pas la simple correspondance de mots.
- Les questions Q04 et Q10 contiennent un nom propre ou un terme précis : elles favorisent la recherche
  lexicale (BM25) et serviront à démontrer l'apport du **retrieval hybride** en Séance 3.
