"""Choix du reranker par la mesure (Séance 3) : qualité ET latence sur le Golden Dataset.

Les 20 candidats hybrides (dense + BM25 + RRF) sont calculés UNE fois par question, puis chaque
configuration de Cross-Encoder les reclasse. On compare au même hybride sans reranker.

    python scripts/benchmark_rerankers.py
Sorties : reports/benchmark_rerankers.json et docs/S3/choix_reranker.md
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sentence_transformers import CrossEncoder  # noqa: E402

from app.services.rag_engine import CANDIDATES, HybridRAGEngine  # noqa: E402

CONFIGS = [
    ("BAAI/bge-reranker-base", 256, 20),
    ("BAAI/bge-reranker-base", 128, 10),
    ("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", 256, 20),
    ("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", 128, 20),
    ("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", 128, 10),
]


def first_rank(docs: list[str], expected: set[str]) -> int | None:
    seen: list[str] = []
    for d in docs:
        if d not in seen:
            seen.append(d)
    return next((i for i, d in enumerate(seen[:5], 1) if d in expected), None)


def metrics(ranks: list[int | None]) -> dict[str, float]:
    n = len(ranks)
    return {
        "recall_at_5": sum(r is not None for r in ranks) / n,
        "mrr_at_5": sum(1 / r for r in ranks if r) / n,
        "hit_at_1": sum(r == 1 for r in ranks) / n,
    }


def main() -> None:
    golden = json.loads((ROOT / "data" / "benchmark_golden.json").read_text(encoding="utf-8"))["triplets"]
    engine = HybridRAGEngine(load_reranker=False)
    cands = {}
    for t in golden:
        dense, _ = engine.dense_search(t["question"], CANDIDATES)
        sparse, _ = engine.sparse_search(t["question"], CANDIDATES)
        cands[t["id"]], _ = engine.reciprocal_rank_fusion(dense, sparse)

    rows = [
        {
            "config": "Hybride sans reranker (RRF seul)",
            "model": None,
            "max_length": None,
            "candidates": CANDIDATES,
            "latency_ms_mean": 0.0,
            "latency_ms_p95": 0.0,
            **metrics(
                [first_rank([h.doc_id for h in cands[t["id"]]], set(t["expected_doc_ids"])) for t in golden]
            ),
            "ranks": {
                t["id"]: first_rank([h.doc_id for h in cands[t["id"]]], set(t["expected_doc_ids"]))
                for t in golden
            },
        }
    ]
    for name, max_len, n_cand in CONFIGS:
        model = CrossEncoder(name, max_length=max_len, device="cpu")
        model.predict([("échauffement", "texte")], show_progress_bar=False)
        ranks, lat = {}, []
        for t in golden:
            pool = cands[t["id"]][:n_cand]
            t0 = time.perf_counter()
            scores = model.predict(
                [(t["question"], h.text) for h in pool], batch_size=len(pool), show_progress_bar=False
            )
            lat.append((time.perf_counter() - t0) * 1000)
            order = [h.doc_id for _, h in sorted(zip(scores, pool, strict=True), key=lambda x: -x[0])]
            ranks[t["id"]] = first_rank(
                order + [h.doc_id for h in cands[t["id"]][n_cand:]], set(t["expected_doc_ids"])
            )
        s = sorted(lat)
        rows.append(
            {
                "config": f"{name.split('/')[-1]} · {max_len} tokens · Top-{n_cand}",
                "model": name,
                "max_length": max_len,
                "candidates": n_cand,
                "latency_ms_mean": round(statistics.mean(lat), 1),
                "latency_ms_p95": round(s[min(len(s) - 1, round(0.95 * (len(s) - 1)))], 1),
                **metrics(list(ranks.values())),
                "ranks": ranks,
            }
        )
        r = rows[-1]
        print(
            f"{r['config']:60s} Recall@5={r['recall_at_5']:.0%} MRR={r['mrr_at_5']:.3f} "
            f"Hit@1={r['hit_at_1']:.0%} latence={r['latency_ms_mean']} ms"
        )

    (ROOT / "reports" / "benchmark_rerankers.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    lines = [
        "# Choix du reranker par la mesure — Séance 3",
        "",
        "Mêmes 20 candidats hybrides (dense + BM25 + RRF) pour chaque configuration ; Golden Dataset "
        f"de {len(golden)} questions ; CPU (aucun GPU) ; seuil SLA du reranking : < 150 ms.",
        "",
        "| Configuration | Recall@5 | MRR@5 | Hit@1 | Latence moy. (ms) | p95 (ms) | SLA < 150 ms |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        sla = "—" if r["model"] is None else ("Validé" if r["latency_ms_mean"] < 150 else "Hors SLA")
        lines.append(
            f"| {r['config']} | {r['recall_at_5']:.0%} | {r['mrr_at_5']:.3f} | {r['hit_at_1']:.0%} | "
            f"{r['latency_ms_mean']} | {r['latency_ms_p95']} | {sla} |"
        )
    (ROOT / "docs" / "S3").mkdir(parents=True, exist_ok=True)
    (ROOT / "docs" / "S3" / "choix_reranker.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Rapports : reports/benchmark_rerankers.json, docs/S3/choix_reranker.md")


if __name__ == "__main__":
    main()
