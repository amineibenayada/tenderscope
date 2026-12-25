"""Pipeline d'ingestion asynchrone TenderScope (Séance 2 — US-01 / US-02).

Étapes :
  1. lecture robuste des fichiers JSONL de data/raw (lignes corrompues comptées, pas de crash) ;
  2. parsing + normalisation + masquage PII de chaque avis BOAMP ;
  3. ingestion INCRÉMENTALE : un avis inchangé (même empreinte) n'est pas ré-encodé ;
  4. chunking récursif table-aware mesuré avec le VRAI tokenizer du modèle ;
  5. vectorisation par lots de 64 (thread dédié) PENDANT que les lots précédents
     sont insérés dans Qdrant (pipeline asynchrone, upserts concurrents bornés) ;
  6. métadonnées structurées des avis dans PostgreSQL + journal d'exécution ;
  7. rapport MLOps JSON : volumétrie, débit, latence d'insertion p50/p95 par lot.

Exemples :
    python scripts/ingest.py
    python scripts/ingest.py --input data/raw/sample --recreate
    python scripts/ingest.py --collection tenderscope_c256 --chunk-size 256 --chunk-overlap 32
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ingestion.boamp import Notice, iter_raw_records, parse_record  # noqa: E402
from app.ingestion.config import get_settings  # noqa: E402
from app.ingestion.payload import ChunkRecord, build_chunks  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ingest")
ROOT = Path(__file__).resolve().parents[1]


def load_notices(input_path: Path, limit: int | None) -> tuple[list[Notice], dict]:
    files = sorted(input_path.rglob("*.jsonl")) if input_path.is_dir() else [input_path]
    stats = {"files": len(files), "lines_invalid": 0, "records_rejected": 0, "duplicates": 0}
    notices: dict[str, Notice] = {}
    for file in files:
        try:
            lines = file.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            logger.error("Lecture impossible de %s : %s", file, exc)
            continue
        for rec in iter_raw_records(lines):
            if rec is None:
                stats["lines_invalid"] += 1
                continue
            try:
                notice = parse_record(rec)
            except Exception as exc:  # noqa: BLE001 - un avis malformé ne doit pas tout arrêter
                logger.debug("Avis rejeté : %s", exc)
                notice = None
            if notice is None:
                stats["records_rejected"] += 1
                continue
            if notice.doc_id in notices:
                stats["duplicates"] += 1
            notices[notice.doc_id] = notice  # la version la plus récente gagne
            if limit and len(notices) >= limit:
                break
        logger.info("Fichier %s lu (%d avis valides cumulés)", file.name, len(notices))
    return list(notices.values()), stats


def load_state(path: Path) -> dict[str, str]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return ordered[k]


async def index_chunks(
    client, embedder, collection: str, chunks: list[ChunkRecord], batch_size: int, concurrency: int
) -> tuple[list[float], float]:
    from qdrant_client.http import models as qm

    from app.ingestion.qdrant_store import upsert_batch

    upsert_latencies: list[float] = []
    encode_seconds = 0.0
    semaphore = asyncio.Semaphore(concurrency)
    pending: set[asyncio.Task] = set()
    total = len(chunks)

    async def _upsert(points: list[qm.PointStruct]) -> None:
        async with semaphore:
            upsert_latencies.append(await upsert_batch(client, collection, points))

    for start in range(0, total, batch_size):
        batch = chunks[start : start + batch_size]
        t0 = time.perf_counter()
        # Le calcul d'embeddings (CPU/GPU) tourne dans un thread : la boucle d'événements
        # reste libre pour faire avancer les upserts réseau des lots précédents.
        vectors = await asyncio.to_thread(embedder.encode_passages, [c.text_to_embed for c in batch])
        encode_seconds += time.perf_counter() - t0
        points = [
            qm.PointStruct(id=c.point_id, vector=v, payload=c.payload)
            for c, v in zip(batch, vectors, strict=True)
        ]
        task = asyncio.create_task(_upsert(points))
        pending.add(task)
        task.add_done_callback(pending.discard)
        if len(pending) >= concurrency * 2:
            await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
        done = min(start + batch_size, total)
        if (start // batch_size) % 10 == 0 or done == total:
            logger.info("Progression : %d / %d chunks vectorisés", done, total)
    if pending:
        await asyncio.gather(*pending)
    return upsert_latencies, encode_seconds


async def run(args: argparse.Namespace) -> dict:
    from qdrant_client import AsyncQdrantClient

    from app.ingestion.embeddings import load_embedder
    from app.ingestion.qdrant_store import delete_doc_points, ensure_collection

    settings = get_settings()
    collection = args.collection or settings.collection
    strategy = f"recursive_{args.chunk_size}_{args.chunk_overlap}"
    t_start = time.perf_counter()

    input_path = (
        Path(args.input)
        if args.input
        else (ROOT / "data/raw/boamp" if (ROOT / "data/raw/boamp").exists() else ROOT / "data/raw/sample")
    )
    logger.info("Source des données : %s", input_path)
    notices, read_stats = load_notices(input_path, args.limit)
    if not notices:
        logger.warning("Aucun avis exploitable dans %s. Lancez d'abord scripts/fetch_boamp.py.", input_path)
        return {}

    state_path = ROOT / "data" / "processed" / f"ingest_state_{collection}.json"
    state = {} if (args.recreate or args.full) else load_state(state_path)
    to_index = [n for n in notices if state.get(n.doc_id) != n.content_hash()]
    changed = [n.doc_id for n in to_index if n.doc_id in state]
    logger.info(
        "%d avis lus | %d nouveaux ou modifiés | %d inchangés (ignorés)",
        len(notices),
        len(to_index),
        len(notices) - len(to_index),
    )
    if not to_index:
        logger.info("Index déjà à jour : rien à ré-encoder (utilisez --full pour forcer).")
        return {}

    embedder = load_embedder(settings)
    length_fn = embedder.token_len
    if args.chunk_size > embedder.max_seq_length:
        logger.warning(
            "chunk_size=%d > max_seq_length=%d du modèle : risque de troncature.",
            args.chunk_size,
            embedder.max_seq_length,
        )

    t_chunk = time.perf_counter()
    chunks: list[ChunkRecord] = []
    for notice in to_index:
        chunks.extend(
            build_chunks(
                notice, args.chunk_size, args.chunk_overlap, length_fn, strategy, settings.embedding_model
            )
        )
    chunk_seconds = time.perf_counter() - t_chunk
    logger.info("%d chunks produits en %.1fs (stratégie %s)", len(chunks), chunk_seconds, strategy)

    client = AsyncQdrantClient(
        host=settings.qdrant_host,
        port=settings.qdrant_port,
        grpc_port=settings.qdrant_grpc_port,
        prefer_grpc=settings.qdrant_prefer_grpc,
        timeout=60,
    )
    logger.info("Transport Qdrant : %s", "gRPC" if settings.qdrant_prefer_grpc else "REST")
    try:
        await ensure_collection(
            client,
            collection,
            embedder.dim,
            settings.hnsw_m,
            settings.hnsw_ef_construct,
            recreate=args.recreate,
        )
        await delete_doc_points(client, collection, changed)
        latencies, encode_seconds = await index_chunks(
            client, embedder, collection, chunks, args.batch_size, args.concurrency
        )
        total_points = (await client.count(collection, exact=True)).count
    finally:
        await client.close()

    for n in to_index:
        state[n.doc_id] = n.content_hash()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state), encoding="utf-8")

    duration = time.perf_counter() - t_start
    token_counts = [c.payload["token_count"] for c in chunks] or [0]
    report = {
        "collection": collection,
        "chunk_strategy": strategy,
        "qdrant_transport": "grpc" if settings.qdrant_prefer_grpc else "rest",
        "embedding_model": settings.embedding_model,
        "vector_dim": embedder.dim,
        "batch_size": args.batch_size,
        "read": read_stats,
        "notices_read": len(notices),
        "notices_indexed": len(to_index),
        "notices_skipped_unchanged": len(notices) - len(to_index),
        "chunks_indexed": len(chunks),
        "chunks_per_notice": round(len(chunks) / max(1, len(to_index)), 2),
        "tokens_per_chunk_mean": round(statistics.mean(token_counts), 1),
        "tokens_per_chunk_max": max(token_counts),
        "points_in_collection": total_points,
        "chunking_s": round(chunk_seconds, 2),
        "embedding_s": round(encode_seconds, 2),
        "upsert_batches": len(latencies),
        "upsert_ms_p50": round(percentile(latencies, 0.50), 1),
        "upsert_ms_p95": round(percentile(latencies, 0.95), 1),
        "sla_upsert_lt_50ms_per_batch": percentile(latencies, 0.50) < 50,
        "throughput_chunks_per_s": round(len(chunks) / max(duration, 1e-9), 1),
        "duration_s": round(duration, 2),
    }

    if not args.skip_postgres:
        try:
            from app.ingestion.postgres_store import save_notices, save_run

            saved = await save_notices(settings.database_url, to_index)
            await save_run(settings.database_url, report)
            logger.info("PostgreSQL : %d avis upsertés + journal d'exécution enregistré.", saved)
        except Exception as exc:  # noqa: BLE001 - Postgres n'est pas bloquant pour l'index
            logger.warning(
                "PostgreSQL indisponible (%s) : index vectoriel OK, métadonnées SQL "
                "non écrites. Utilisez --skip-postgres pour masquer ce message.",
                exc,
            )

    reports_dir = ROOT / "reports"
    reports_dir.mkdir(exist_ok=True)
    out = reports_dir / f"ingestion_{collection}.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def print_summary(report: dict) -> None:
    if not report:
        return
    print("\n" + "=" * 72)
    print(f" INGESTION TERMINÉE — collection '{report['collection']}'")
    print("=" * 72)
    print(
        f" Avis lus / indexés / inchangés : {report['notices_read']} / "
        f"{report['notices_indexed']} / {report['notices_skipped_unchanged']}"
    )
    print(
        f" Chunks indexés                 : {report['chunks_indexed']} "
        f"({report['chunks_per_notice']} par avis, {report['tokens_per_chunk_mean']} tokens moy.)"
    )
    print(f" Points dans Qdrant             : {report['points_in_collection']}")
    print(
        f" Latence upsert / lot de {report['batch_size']}    : p50={report['upsert_ms_p50']} ms "
        f"| p95={report['upsert_ms_p95']} ms | SLA <50 ms : "
        f"{'OK' if report['sla_upsert_lt_50ms_per_batch'] else 'HORS SLA'}"
    )
    print(
        f" Débit global                   : {report['throughput_chunks_per_s']} chunks/s "
        f"(durée {report['duration_s']} s)"
    )
    print("=" * 72 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestion asynchrone des avis BOAMP dans Qdrant")
    parser.add_argument(
        "--input",
        default=None,
        help="Fichier JSONL ou dossier (défaut : data/raw/boamp, sinon l'échantillon)",
    )
    parser.add_argument("--collection", default=None, help="Défaut : QDRANT_COLLECTION_NAME")
    parser.add_argument(
        "--chunk-size", type=int, default=256, help="Taille max en tokens (256 retenu par le benchmark S2)"
    )
    parser.add_argument("--chunk-overlap", type=int, default=32)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--concurrency", type=int, default=2, help="Upserts simultanés")
    parser.add_argument("--limit", type=int, default=None, help="Nombre max d'avis (tests)")
    parser.add_argument("--recreate", action="store_true", help="Supprime et recrée la collection")
    parser.add_argument("--full", action="store_true", help="Ignore l'état incrémental")
    parser.add_argument("--skip-postgres", action="store_true")
    args = parser.parse_args()
    print_summary(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
