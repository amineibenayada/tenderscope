"""Valide l'inférence ONNX int8 sur le Golden Dataset : même qualité ? quelle latence ?

À lancer dans l'image de production (commande dans docs/S7/deploiement.md). Écrit sur la sortie standard.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.rag_engine import SLA_MS, HybridRAGEngine  # noqa: E402


def main() -> None:
    triplets = json.loads((ROOT / "data/benchmark_golden.json").read_text("utf-8"))["triplets"]
    engine = HybridRAGEngine()
    ranks: list[int | None] = []
    timings: dict[str, list[float]] = {}
    for t in triplets:
        result = engine.retrieve(t["question"], top_k=10)
        docs = list(dict.fromkeys(h.doc_id for h in result.hits))[:5]
        ranks.append(next((i for i, d in enumerate(docs, 1) if d in t["expected_doc_ids"]), None))
        for key, value in result.timings.items():
            timings.setdefault(key, []).append(value)
        print(f"{t['id']} rang={ranks[-1] or 'absent'} rerank={result.timings['rerank']:.0f} ms", flush=True)
    n = len(ranks)
    found, first = sum(r is not None for r in ranks), sum(r == 1 for r in ranks)
    print(f"\nMoteur : {engine.settings.inference_backend} | {n} questions")
    print(f"Recall@5 = {found / n:.0%} | Hit@1 = {first / n:.0%}")
    for key, values in timings.items():
        limit = f"(objectif < {SLA_MS[key]} ms)" if key in SLA_MS else ""
        print(f"{key:16s} moyenne {statistics.mean(values):7.1f} ms | max {max(values):7.1f} ms {limit}")


if __name__ == "__main__":
    main()
