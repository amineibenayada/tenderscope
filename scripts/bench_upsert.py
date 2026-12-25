"""Banc de mesure isolé de la latence d'insertion Qdrant (critère US-02 : < 50 ms par lot de 64).

Pendant l'ingestion, la latence mesurée inclut la concurrence avec le calcul des embeddings
(CPU saturé). Ce script mesure l'upsert seul, sur des vecteurs déjà calculés :
  - lit N points (vecteurs + payloads) de la collection principale ;
  - les ré-insère par lots de 64 dans une collection temporaire (même config HNSW) ;
  - compare 3 modes : REST wait=True, REST wait=False, gRPC wait=True ;
  - écrit reports/bench_upsert.json puis supprime la collection temporaire.

Usage : python scripts/bench_upsert.py [--source tenderscope_avis] [--points 1280]
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qdrant_client import QdrantClient  # noqa: E402
from qdrant_client.http import models as qm  # noqa: E402

from app.ingestion.config import get_settings  # noqa: E402

TMP = "tenderscope_bench_upsert"


def pct(values: list[float], q: float) -> float:
    s = sorted(values)
    return round(s[min(len(s) - 1, int(round(q * (len(s) - 1))))], 1)


def load_points(client: QdrantClient, source: str, n: int) -> list[qm.PointStruct]:
    points, offset = [], None
    while len(points) < n:
        recs, offset = client.scroll(
            source, limit=min(256, n - len(points)), offset=offset, with_vectors=True, with_payload=True
        )
        points += [qm.PointStruct(id=r.id, vector=r.vector, payload=r.payload) for r in recs]
        if offset is None:
            break
    return points


def run_mode(
    client: QdrantClient, points: list[qm.PointStruct], batch: int, wait: bool, dim: int, m: int, ef: int
) -> list[float]:
    client.recreate_collection(
        TMP,
        vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE),
        hnsw_config=qm.HnswConfigDiff(m=m, ef_construct=ef),
    )
    lat = []
    for i in range(0, len(points), batch):
        t0 = time.perf_counter()
        client.upsert(TMP, points=points[i : i + batch], wait=wait)
        lat.append((time.perf_counter() - t0) * 1000)
    return lat


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=s.collection)
    ap.add_argument("--points", type=int, default=1280)
    ap.add_argument("--batch", type=int, default=64)
    args = ap.parse_args()

    rest = QdrantClient(host=s.qdrant_host, port=s.qdrant_port, timeout=60)
    grpc = QdrantClient(
        host=s.qdrant_host, port=s.qdrant_port, grpc_port=s.qdrant_grpc_port, prefer_grpc=True, timeout=60
    )
    points = load_points(rest, args.source, args.points)
    dim = len(points[0].vector)
    print(f"{len(points)} points chargés depuis '{args.source}' (dim={dim}), lots de {args.batch}")

    results = {}
    for name, client, wait in (
        ("rest_wait_true", rest, True),
        ("rest_wait_false", rest, False),
        ("grpc_wait_true", grpc, True),
    ):
        run_mode(
            client, points[: args.batch * 2], args.batch, wait, dim, s.hnsw_m, s.hnsw_ef_construct
        )  # échauffement (connexions, JIT)
        lat = run_mode(client, points, args.batch, wait, dim, s.hnsw_m, s.hnsw_ef_construct)
        results[name] = {
            "batches": len(lat),
            "p50_ms": pct(lat, 0.5),
            "p95_ms": pct(lat, 0.95),
            "mean_ms": round(statistics.mean(lat), 1),
            "sla_lt_50ms_p50": pct(lat, 0.5) < 50,
        }
        r = results[name]
        print(
            f"  {name:16s} p50={r['p50_ms']:7.1f} ms  p95={r['p95_ms']:7.1f} ms  "
            f"SLA <50 ms : {'OK' if r['sla_lt_50ms_p50'] else 'HORS SLA'}"
        )
    rest.delete_collection(TMP)

    out = ROOT / "reports" / "bench_upsert.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "source": args.source,
                "points": len(points),
                "batch_size": args.batch,
                "hnsw": {"m": s.hnsw_m, "ef_construct": s.hnsw_ef_construct},
                "results": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Rapport : {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
