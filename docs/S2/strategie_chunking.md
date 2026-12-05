# Séance 2 — Ingestion, chunking et indexation vectorielle

## 1. Pipeline implémenté

```mermaid
flowchart LR
  A[API BOAMP] -->|fetch_boamp.py| B[JSONL brut<br/>data/raw/boamp]
  B --> C[parse_record<br/>normalisation + PII]
  C --> D{Empreinte SHA-256<br/>inchangée ?}
  D -- oui --> X[ignoré : incrémental]
  D -- non --> E[split_text<br/>récursif table-aware]
  E --> F[En-tête contextuel<br/>+ payload]
  F --> G[Embeddings batch 64<br/>thread dédié]
  G -->|upsert async<br/>concurrence 2| H[(Qdrant HNSW Cosine)]
  C --> I[(PostgreSQL : avis<br/>+ ingestion_runs)]
```

| Étape | Fichier | Point d'ingénierie |
|---|---|---|
| Collecte | `scripts/fetch_boamp.py` | Pagination **jour par jour** (l'API plafonne `offset+limit` à 10 000), `order_by` stable, retry exponentiel 429/5xx |
| Parsing | `app/ingestion/boamp.py` | Clés insensibles à la casse, champs liste ou chaîne unifiés, `donnees` (JSON sérialisé, schéma variable) parcouru récursivement, CPV extraits selon le chemin (`CPV` ou `ItemClassificationCode` en eForms) |
| Normalisation | `app/ingestion/normalize.py` | Double désescape HTML, espaces insécables U+00A0/U+202F, apostrophes typographiques, Unicode NFC, caractères de contrôle, départements `7 → 07`, `20A → 2A` |
| Garde-fou PII | `app/ingestion/pii.py` | Clés de contact supprimées, e-mails et téléphones masqués **avant** vectorisation |
| Chunking | `app/ingestion/chunking.py` | Récursif `### ` → `\n\n` → `\n` → `. ` → `; ` → `, ` → mot ; tableaux atomiques |
| Payload | `app/ingestion/payload.py` | UUID v5 déterministe, en-tête contextuel, 30 champs de traçabilité et de filtrage |
| Indexation | `app/ingestion/qdrant_store.py`, `scripts/ingest.py` | Client **AsyncQdrantClient**, encodage dans un thread pendant que les upserts précédents s'exécutent, retry, suppression des chunks orphelins d'un avis modifié |

## 2. Ce que l'analyse des vraies données a changé

Avant de figer le pipeline, nous avons analysé **355 avis de marché réels** (publiés du 27/11 au 03/12/2026) via l'API :

| Constat sur les données réelles | Décision d'ingénierie |
|---|---|
| 3 familles de formulaires : **JOUE/eForms 84 %**, FNS 14 %, MAPA 3 % | Parcours générique du JSON + table de rubriques en français pour les 3 schémas |
| Le JSON eForms contient beaucoup de **bruit** : URL, adresses postales, UUID, identifiants d'entreprise | Filtre des clés techniques (`URI`, `StreetName`, `CompanyID`…), textes de moins de 4 mots écartés |
| Les textes utiles sont dans `ProcurementProject/Description`, `SubordinateAwardingCriterion`, `ContractExecutionRequirement`… | Rubriques lisibles : « Objet et description », « Critères d'attribution », « Conditions d'exécution »… |
| CPV présents dans 100 % des eForms, 98 % des FNS, **0 % des MAPA** | Pour les MAPA, la recherche s'appuie sur l'objet et les descripteurs (d'où l'intérêt du sémantique) |
| **Bug détecté** : le filtre PII par sous-chaîne supprimait `datelimitereponse` (contient « tel ») | Filtre PII par **mots** de la clé + test de non-régression |
| `datelimitereponse` est en UTC ; `gestion.DATE_LIMITE_REPONSE` garde l'**heure locale officielle** | La date limite est lue en priorité dans `gestion` (test dédié) |

## 2 bis. Stratégie de chunking et justification

**Structure d'un avis après parsing :**
1. **Fiche synthèse** (construite à partir des champs structurés) : objet, acheteur, département, type, descripteurs, procédure, dates, CPV, critères. Section courte et dense, c'est elle qui répond à « quoi / où / quand ».
2. **Détails de l'avis** : rubriques extraites de `donnees` (description, conditions, lots…), chacune titrée `### Rubrique`.

**Choix : Recursive Character structure-aware. L'hypothèse initiale de 512/64 a été comparée à 256/32 ; le benchmark sur données réelles a retenu 256/32** (Recall@5 de 70 % contre 60 %, voir [`benchmark_chunking.md`](benchmark_chunking.md)). C'est désormais la valeur par défaut de `scripts/ingest.py`.
- Les avis sont **courts et déjà structurés**. Un chunking sémantique (ruptures de similarité) n'apporte rien sur un texte déjà découpé en rubriques et coûterait un encodage supplémentaire.
- Le découpage suit d'abord les **titres de rubriques**, puis les paragraphes : une rubrique « Conditions de participation » n'est jamais mélangée à la moitié de « Description ».
- **Tableaux** (lots, montants) : bloc atomique. Un tableau trop long est découpé par lignes **avec répétition de l'en-tête**, donc aucune cellule n'est orpheline (US-01 « pas de perte d'information sur les tableaux », test `test_table_never_cut_mid_row_and_header_repeated`).
- **Taille mesurée avec le tokenizer réel** du modèle (pas en caractères). Le budget inclut l'en-tête contextuel, donc aucun chunk ne dépasse la fenêtre de 512 tokens de l'encodeur (sinon il serait tronqué silencieusement).
- **Overlap 64 tokens (12,5 %)** : conserve la continuité d'une phrase coupée entre deux chunks sans trop dupliquer l'index.

**Innovation : en-tête contextuel (Contextual Chunk Header).** Seul, le chunk *« Critères : prix 60 %, valeur technique 40 % »* ne dit pas de quel marché il parle. Avant vectorisation, il est préfixé de `[Avis BOAMP 26-100546 | Maintenance du logiciel … | Région X | dép. 75 | Fiche synthèse]`. Le vecteur porte alors le contexte de l'avis. Le payload `content` garde le texte brut pour l'affichage et les citations.

## 3. Schéma du payload (métadonnées)

```json
{
  "doc_id": "26-100546",
  "chunk_id": "26-100546_c001",
  "chunk_index": 1,
  "source": "BOAMP",
  "source_url": "https://www.boamp.fr/pages/avis/?q=idweb:26-100546",
  "page": 1, "page_number": 1,
  "section": "Détails de l'avis",
  "rubriques": ["Description", "Conditions"],
  "category": "SERVICES",
  "content": "### Description\n…",
  "departement": ["75"], "type_marche": ["SERVICES"], "cpv": ["72253000"],
  "descripteurs": ["Informatique (prestations)"],
  "acheteur": "…", "objet": "…", "nature": "Avis de marché", "procedure": "…", "famille": "…",
  "date_parution": "2026-12-01", "date_limite": "2026-12-20T12:00:00+00:00",
  "date_limite_ts": 1797768000.0,
  "char_count": 812, "token_count": 214,
  "content_hash": "a1b2…", "chunk_hash": "c3d4…",
  "chunk_strategy": "recursive_256_32",
  "embedding_model": "intfloat/multilingual-e5-small",
  "ingested_at": "2026-12-04T18:00:00+00:00"
}
```

- **Traçabilité / citation** : `doc_id`, `chunk_id`, `source_url`, `page`, `section`.
- **Filtrage à chaud (indexé)** : `departement`, `category`, `type_marche`, `cpv`, `section`, `doc_id` (keyword), `date_limite_ts` (float → filtres de plage).
- **Reproductibilité MLOps** : `chunk_strategy`, `embedding_model`, empreintes, horodatage. On sait toujours quel modèle et quelle stratégie ont produit chaque vecteur.
- `page = 1` : un avis BOAMP est une page web unique. Le champ est conservé pour la compatibilité avec les PDF de DCE (US-14), qui auront des pages réelles.

## 4. Index HNSW et estimation mémoire

**HNSW** (*Hierarchical Navigable Small World*) : graphe multicouche. Les couches hautes, clairsemées, ont des liens longs pour une navigation globale rapide. La couche 0, dense, sert à converger vers les plus proches voisins. La recherche est en **O(log N)** au lieu du parcours exhaustif O(N).
- `m = 16` : nombre de voisins par nœud (32 en couche 0). Plus de liens = meilleur recall, plus de mémoire.
- `ef_construct = 100` : taille de la liste de candidats à la construction (qualité du graphe).
- `hnsw_ef = 128` à la recherche : réglable par requête pour arbitrer précision et latence.

**Estimation mémoire (float32 = 4 octets) :**

| Scénario | Calcul | Ordre de grandeur |
|---|---|---|
| PoC : 15 000 chunks × 384 dim (e5-small) | 15 000 × (384 × 4 o + ~128 o de liens) | **≈ 25 Mo** |
| Cible : 5 M chunks × 1024 dim (bge-m3) | 5·10⁶ × 1024 × 4 o = 20,5 Go + ~0,6 Go de graphe | **≈ 21 Go** |
| Cible + **quantization scalaire int8** | 20,5 Go / 4, vecteurs originaux sur disque (rescoring) | **≈ 5–6 Go de RAM** |

**Conclusion :** le PoC tient sur un portable. Pour l'échelle cible, Qdrant permet la quantization int8 (×4 de compression) et le stockage des vecteurs sur disque, sans changer le code applicatif.

## 5. Choix de la distance

Les vecteurs sont **normalisés L2** à l'encodage, donc cosinus et produit scalaire sont équivalents. La distance **Cosine** est déclarée explicitement (lisibilité, standard RAG). Elle mesure l'angle entre deux vecteurs, indépendamment de leur norme et donc de la longueur des textes.

## 6. Mesures produites automatiquement

`scripts/ingest.py` écrit `reports/ingestion_<collection>.json` et une ligne dans la table PostgreSQL `ingestion_runs` :
- avis lus, indexés, ignorés (incrémental), lignes corrompues, doublons ;
- chunks indexés, chunks par avis, tokens moyens et maximum ;
- latence d'**upsert par lot de 64 : p50 / p95**, verdict SLA < 50 ms (US-02) ;
- débit (chunks/s) et durée totale.

Le **benchmark 256/32 vs 512/64** sur 10 questions (Recall@5, MRR@5, Hit@1, latence) est produit par `scripts/benchmark_chunking.py` dans `docs/S2/benchmark_chunking.md`.
