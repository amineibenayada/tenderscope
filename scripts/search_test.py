"""Démo live : recherche sémantique Top-k filtrée par métadonnées (audit Séance 2).

Exemples :
    python scripts/search_test.py --query "maintenance du parc informatique et support utilisateurs"
    python scripts/search_test.py --query "nettoyage des locaux" --departement 75 --top-k 5
    python scripts/search_test.py --query "travaux de rénovation énergétique" \\
        --category TRAVAUX --deadline-after 2026-12-15
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ingestion.config import get_settings  # noqa: E402
from app.ingestion.embeddings import Embedder  # noqa: E402
from app.ingestion.normalize import normalize_departement  # noqa: E402
from app.ingestion.qdrant_store import build_filter, sync_client  # noqa: E402

DEFAULT_QUERY = "maintenance du parc informatique et assistance aux utilisateurs"


def main() -> None:
    parser = argparse.ArgumentParser(description="Recherche Top-k dans la collection TenderScope")
    parser.add_argument("--query", "-q", default=DEFAULT_QUERY)
    parser.add_argument("--top-k", "-k", type=int, default=5)
    parser.add_argument("--collection", default=None)
    parser.add_argument("--departement", "-d", help="Ex. 75, 13, 2A")
    parser.add_argument("--category", "-c", help="SERVICES | TRAVAUX | FOURNITURES")
    parser.add_argument("--cpv", help="Code CPV exact à 8 chiffres, ex. 72000000")
    parser.add_argument("--deadline-after", help="Date limite de réponse >= AAAA-MM-JJ")
    parser.add_argument("--ef", type=int, default=128, help="hnsw_ef à la recherche (précision)")
    parser.add_argument("--json", action="store_true", help="Sortie JSON brute")
    args = parser.parse_args()

    settings = get_settings()
    collection = args.collection or settings.collection
    deadline_ts = None
    if args.deadline_after:
        deadline_ts = datetime.fromisoformat(args.deadline_after).replace(
            tzinfo=UTC).timestamp()
    query_filter = build_filter(normalize_departement(args.departement), args.category,
                                args.cpv, deadline_ts)

    embedder = Embedder(settings.embedding_model, settings.embedding_device,
                        settings.query_prefix, settings.passage_prefix)
    client = sync_client(settings.qdrant_host, settings.qdrant_port)

    from qdrant_client.http import models as qm

    t0 = time.perf_counter()
    vector = embedder.encode_query(args.query)
    t1 = time.perf_counter()
    hits = client.search(
        collection_name=collection,
        query_vector=vector,
        query_filter=query_filter,
        limit=args.top_k,
        search_params=qm.SearchParams(hnsw_ef=args.ef),
        with_payload=True,
    )
    t2 = time.perf_counter()
    total = client.count(collection, exact=True).count

    if args.json:
        print(json.dumps([{"score": h.score, **(h.payload or {})} for h in hits],
                         ensure_ascii=False, indent=2))
        return

    filters = {k: v for k, v in {"departement": args.departement, "category": args.category,
                                 "cpv": args.cpv, "deadline_after": args.deadline_after}.items()
               if v}
    print("\n" + "=" * 88)
    print(f" TENDERSCOPE — Retrieval dense Top-{args.top_k}  |  collection '{collection}' "
          f"({total} chunks)")
    print(f" Question : « {args.query} »")
    print(f" Filtres  : {filters or 'aucun'}")
    print(f" Latence  : encodage {1000 * (t1 - t0):.1f} ms | recherche HNSW "
          f"{1000 * (t2 - t1):.1f} ms")
    print("=" * 88)
    if not hits:
        print(" Aucun résultat (filtres trop restrictifs ?)")
    for rank, hit in enumerate(hits, 1):
        p = hit.payload or {}
        extract = " ".join(str(p.get("content", "")).split())[:260]
        print(f"\n[{rank}] Score cosinus : {hit.score:.4f} | Avis {p.get('doc_id')} | "
              f"{p.get('chunk_id')} | section « {p.get('section')} »")
        print(f"    Objet    : {str(p.get('objet', ''))[:110]}")
        print(f"    Acheteur : {str(p.get('acheteur', ''))[:60]} | dép. "
              f"{', '.join(p.get('departement') or []) or '?'} | {p.get('category')} | "
              f"limite : {p.get('date_limite') or 'n.c.'}")
        print(f"    Source   : {p.get('source_url')}")
        print(f"    Extrait  : {extract}...")
    print("\n" + "=" * 88 + "\n")


if __name__ == "__main__":
    main()
