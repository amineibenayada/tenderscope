"""Benchmark de deux stratégies de chunking (livrable asynchrone Séance 2 -> Séance 3).

Pré-requis : deux collections construites avec le même corpus et le même modèle :
    python scripts/ingest.py --collection tenderscope_c256 --chunk-size 256 --chunk-overlap 32 --recreate
    python scripts/ingest.py --collection tenderscope_c512 --chunk-size 512 --chunk-overlap 64 --recreate

Puis :
    python scripts/benchmark_chunking.py --collections tenderscope_c256 tenderscope_c512

Métriques (au niveau AVIS, pas chunk : plusieurs chunks d'un même avis = 1 avis) :
- Recall@5 : l'avis attendu figure dans les 5 premiers avis distincts ;
- MRR@5   : 1 / rang du premier avis pertinent (0 si absent du top-5) ;
- Hit@1   : l'avis attendu est classé premier ;
- latence moyenne et p95 de recherche (ms), nombre de chunks de la collection.
Résultat : docs/S2/benchmark_chunking.md + reports/benchmark_chunking.json
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ingestion.config import get_settings  # noqa: E402
from app.ingestion.embeddings import Embedder  # noqa: E402
from app.ingestion.qdrant_store import sync_client  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def distinct_docs(hits, k: int) -> list[str]:
    docs: list[str] = []
    for h in hits:
        doc = (h.payload or {}).get("doc_id")
        if doc and doc not in docs:
            docs.append(doc)
        if len(docs) == k:
            break
    return docs


def evaluate(client, embedder, collection: str, questions: list[dict], k: int) -> dict:
    recalls, rrs, hits1, latencies, details = [], [], [], [], []
    for q in questions:
        vector = embedder.encode_query(q["question"])
        t0 = time.perf_counter()
        hits = client.search(collection_name=collection, query_vector=vector, limit=k * 4,
                             with_payload=["doc_id"])
        latencies.append((time.perf_counter() - t0) * 1000)
        ranked = distinct_docs(hits, k)
        expected = set(q["expected_doc_ids"])
        rank = next((i for i, d in enumerate(ranked, 1) if d in expected), None)
        recalls.append(1.0 if rank else 0.0)
        rrs.append(1.0 / rank if rank else 0.0)
        hits1.append(1.0 if rank == 1 else 0.0)
        details.append({"id": q["id"], "rank": rank, "top_docs": ranked})
    return {
        "collection": collection,
        "chunks": client.count(collection, exact=True).count,
        f"recall@{k}": round(statistics.mean(recalls), 3),
        f"mrr@{k}": round(statistics.mean(rrs), 3),
        "hit@1": round(statistics.mean(hits1), 3),
        "latency_ms_mean": round(statistics.mean(latencies), 1),
        "latency_ms_p95": round(sorted(latencies)[max(0, round(0.95 * len(latencies)) - 1)], 1),
        "details": details,
    }


def to_markdown(results: list[dict], questions: list[dict], k: int, model: str) -> str:
    lines = [
        "# Benchmark initial du retrieval — 2 stratégies de chunking",
        "",
        f"- **Date d'exécution :** {date.today().isoformat()}",
        f"- **Modèle d'embeddings :** `{model}` | **Distance :** Cosine | **Index :** HNSW",
        f"- **Jeu de test :** {len(questions)} questions reformulées à la main, "
        "vérité terrain = n° d'avis BOAMP (`data/benchmark/questions_s2.json`)",
        f"- **Niveau d'évaluation :** avis distincts (dédoublonnage des chunks), top-{k}",
        "",
        f"| Collection | Chunks | Recall@{k} | MRR@{k} | Hit@1 | Latence moy. (ms) | "
        "Latence p95 (ms) |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| `{r['collection']}` | {r['chunks']} | {r[f'recall@{k}']:.0%} | "
                     f"{r[f'mrr@{k}']:.3f} | {r['hit@1']:.0%} | {r['latency_ms_mean']} | "
                     f"{r['latency_ms_p95']} |")
    lines += ["", "## Détail par question (rang de l'avis attendu, — = absent du top-5)", "",
              "| ID | Question | " + " | ".join(r["collection"] for r in results) + " |",
              "|---|---|" + "---|" * len(results)]
    for i, q in enumerate(questions):
        ranks = [str(r["details"][i]["rank"] or "—") for r in results]
        lines.append(f"| {q['id']} | {q['question']} | " + " | ".join(ranks) + " |")
    best = max(results, key=lambda r: (r[f"recall@{k}"], r[f"mrr@{k}"]))
    lines += ["", "## Conclusion", "",
              f"Meilleure stratégie sur ce jeu : **`{best['collection']}`** "
              f"(Recall@{k} = {best[f'recall@{k}']:.0%}, MRR@{k} = {best[f'mrr@{k}']:.3f}).",
              "",
              "> À compléter : interprétation (granularité vs dilution du contexte), limites "
              "(10 questions = échantillon réduit, intervalle de confiance large) et décision "
              "retenue pour la Séance 3.", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--collections", nargs="+",
                        default=["tenderscope_c256", "tenderscope_c512"])
    parser.add_argument("--questions", default="data/benchmark/questions_s2.json")
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()

    questions = json.loads(Path(args.questions).read_text(encoding="utf-8"))
    empty = [q["id"] for q in questions if not q.get("question", "").strip()]
    if empty:
        sys.exit(f"Questions non rédigées : {empty}. Reformulez-les avant de lancer le benchmark.")

    settings = get_settings()
    embedder = Embedder(settings.embedding_model, settings.embedding_device,
                        settings.query_prefix, settings.passage_prefix)
    client = sync_client(settings.qdrant_host, settings.qdrant_port)
    results = [evaluate(client, embedder, c, questions, args.k) for c in args.collections]

    md = to_markdown(results, questions, args.k, settings.embedding_model)
    (ROOT / "docs" / "S2" / "benchmark_chunking.md").write_text(md, encoding="utf-8")
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "benchmark_chunking.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
