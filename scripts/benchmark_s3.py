"""Benchmark du retrieval S3 sur le Golden Dataset (aucun LLM nécessaire).

Compare trois configurations sur les mêmes 15 questions :
  - dense          : recherche vectorielle seule (état S2)
  - hybrid         : dense + BM25 fusionnés par RRF (k = 60)
  - hybrid_rerank  : hybrid puis Cross-Encoder sur les 20 candidats (S3)

Métriques au niveau de l'AVIS (chunks dédoublonnés) : Recall@5, MRR@5, Hit@1, et latence de
chaque étape (moyenne / p95).

    python scripts/benchmark_s3.py
Sorties : reports/benchmark_s3.json et docs/S3/benchmark_retrieval_s3.md
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.rag_engine import SLA_MS, HybridRAGEngine  # noqa: E402

MODES = ("dense", "hybrid", "hybrid_rerank")
LABELS = {
    "dense": "Dense seul (S2)",
    "hybrid": "Hybride dense + BM25 (RRF)",
    "hybrid_rerank": "Hybride + reranker (S3)",
}


def doc_ranking(hits) -> list[str]:
    seen: list[str] = []
    for h in hits:
        if h.doc_id not in seen:
            seen.append(h.doc_id)
    return seen


def p95(values: list[float]) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, round(0.95 * (len(s) - 1)))]


def main() -> None:
    golden = json.loads((ROOT / "data" / "benchmark_golden.json").read_text(encoding="utf-8"))
    triplets = golden["triplets"]
    engine = HybridRAGEngine()

    results = {m: {"per_question": [], "timings": {}} for m in MODES}
    for t in triplets:
        expected = set(t["expected_doc_ids"])
        for mode in MODES:
            # On garde 10 chunks pour avoir 5 avis distincts (plusieurs chunks peuvent venir du même avis).
            res = engine.retrieve(t["question"], top_k=10, mode=mode)
            docs = doc_ranking(res.hits)[:5]
            rank = next((i for i, d in enumerate(docs, 1) if d in expected), None)
            results[mode]["per_question"].append({"id": t["id"], "rank": rank, "top5": docs})
            for k, v in res.timings.items():
                results[mode]["timings"].setdefault(k, []).append(v)
        print(
            f"{t['id']}: " + "  ".join(f"{m}={results[m]['per_question'][-1]['rank'] or '—'}" for m in MODES)
        )

    summary = {}
    for mode in MODES:
        ranks = [q["rank"] for q in results[mode]["per_question"]]
        n = len(ranks)
        summary[mode] = {
            "recall_at_5": sum(r is not None for r in ranks) / n,
            "mrr_at_5": sum(1 / r for r in ranks if r) / n,
            "hit_at_1": sum(r == 1 for r in ranks) / n,
            "latency_ms": {
                k: {"mean": round(statistics.mean(v), 1), "p95": round(p95(v), 1)}
                for k, v in results[mode]["timings"].items()
            },
        }

    out = {
        "date": date.today().isoformat(),
        "questions": len(triplets),
        "candidates": 20,
        "rrf_k": 60,
        "reranker": engine.reranker_name,
        "summary": summary,
        "per_question": {m: results[m]["per_question"] for m in MODES},
    }
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "benchmark_s3.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# Benchmark du retrieval S3 : dense contre hybride contre hybride + reranker",
        "",
        f"- **Date :** {out['date']} | **Golden Dataset :** {len(triplets)} questions "
        "(`data/benchmark_golden.json`)",
        f"- **Candidats :** 20 par voie | **RRF :** k = 60 | "
        f"**Reranker :** `{engine.reranker_name}` sur les 10 premiers (128 tokens)",
        "- **Niveau :** avis distincts (chunks dédoublonnés), Top-5",
        "",
        "| Configuration | Recall@5 | MRR@5 | Hit@1 | Latence retrieval moy. (ms) | p95 (ms) |",
        "|---|---|---|---|---|---|",
    ]
    for m in MODES:
        s = summary[m]
        lat = s["latency_ms"]["retrieval_total"]
        lines.append(
            f"| {LABELS[m]} | {s['recall_at_5']:.0%} | {s['mrr_at_5']:.3f} | {s['hit_at_1']:.0%} "
            f"| {lat['mean']} | {lat['p95']} |"
        )
    lines += [
        "",
        "## Latence par étape (configuration S3)",
        "",
        "| Étape | Moyenne (ms) | p95 (ms) | Seuil SLA (ms) | Statut |",
        "|---|---|---|---|---|",
    ]
    names = {
        "encode": "1. Encodage requête (E5)",
        "dense": "2. Recherche dense Qdrant (Top-20)",
        "sparse": "3. Recherche BM25 (Top-20)",
        "rrf": "4. Fusion RRF",
        "rerank": "5. Reranking Cross-Encoder (10 → 5)",
    }
    for k, label in names.items():
        lat = summary["hybrid_rerank"]["latency_ms"].get(k)
        if lat:
            ok = lat["mean"] < SLA_MS[k]
            lines.append(
                f"| {label} | {lat['mean']} | {lat['p95']} | < {SLA_MS[k]} | "
                f"{'Validé' if ok else 'Hors SLA'} |"
            )
    lines += [
        "",
        "## Rang de l'avis attendu par question (— = absent du Top-5)",
        "",
        "| ID | Type | Question | Dense | Hybride | Hybride + reranker |",
        "|---|---|---|---|---|---|",
    ]
    for i, t in enumerate(triplets):
        r = [results[m]["per_question"][i]["rank"] or "—" for m in MODES]
        lines.append(f"| {t['id']} | {t['type']} | {t['question']} | {r[0]} | {r[1]} | {r[2]} |")
    (ROOT / "docs" / "S3").mkdir(parents=True, exist_ok=True)
    (ROOT / "docs" / "S3" / "benchmark_retrieval_s3.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n" + "=" * 78)
    for m in MODES:
        s = summary[m]
        print(
            f" {LABELS[m]:30s} Recall@5={s['recall_at_5']:.0%}  MRR@5={s['mrr_at_5']:.3f}  "
            f"Hit@1={s['hit_at_1']:.0%}  latence={s['latency_ms']['retrieval_total']['mean']} ms"
        )
    print("=" * 78)
    print("Rapports : reports/benchmark_s3.json, docs/S3/benchmark_retrieval_s3.md")


if __name__ == "__main__":
    main()
