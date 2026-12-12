"""Démo live S3 : comparaison AVANT (dense seul) / APRÈS (hybride + reranker) sur une question.

    python scripts/demo_s3.py -q "Je vends des luminaires pour l'éclairage des rues en Haute-Savoie"
    python scripts/demo_s3.py -q "À quoi correspond la référence 27SRP03 ?" --generate

--generate : ajoute la réponse de Gemini en streaming, avec ses sources et le TTFT.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ingestion.normalize import normalize_departement  # noqa: E402
from app.services.rag_engine import SLA_MS, HybridRAGEngine  # noqa: E402

DEFAULT_Q = "Je vends des luminaires pour l'éclairage des rues : y a-t-il un marché en Haute-Savoie ?"
W = 100


def show(title: str, hits, score_label: str, score_attr: str) -> None:
    print(f"\n{title}")
    print("-" * W)
    for i, h in enumerate(hits, 1):
        extra = []
        if h.rank_dense:
            extra.append(f"dense #{h.rank_dense}")
        if h.rank_bm25:
            extra.append(f"BM25 #{h.rank_bm25}")
        print(f" [{i}] {score_label} {getattr(h, score_attr):7.3f} | Avis {h.doc_id} | {', '.join(extra)}")
        print(f"     {h.payload.get('objet', '')[:88]}")
        print(
            f"     {h.payload.get('acheteur', '')[:60]} | "
            f"dép. {', '.join(h.payload.get('departement') or [])}"
        )


def main() -> None:
    ap = argparse.ArgumentParser(description="Comparaison avant/après reranking")
    ap.add_argument("-q", "--query", default=DEFAULT_Q)
    ap.add_argument("-d", "--departement")
    ap.add_argument("-c", "--category")
    ap.add_argument("--generate", action="store_true", help="Réponse du LLM en streaming")
    args = ap.parse_args()
    filters = {"departement": normalize_departement(args.departement), "category": args.category}
    filters = {k: v for k, v in filters.items() if v} or None

    engine = HybridRAGEngine()
    before = engine.retrieve(args.query, top_k=5, filters=filters, mode="dense")
    after = engine.retrieve(args.query, top_k=5, filters=filters, mode="hybrid_rerank")

    print("\n" + "=" * W)
    print(f" Question : « {args.query} »" + (f"   Filtres : {filters}" if filters else ""))
    print("=" * W)
    show("AVANT — recherche dense seule (S2)", before.hits, "cosinus", "score_dense")
    show("APRÈS — dense + BM25 → RRF (k=60) → Cross-Encoder (S3)", after.hits, "rerank ", "score_rerank")

    t = after.timings
    print("\nLatence par étape (S3)")
    print("-" * W)
    for key, label in (
        ("encode", "Encodage E5"),
        ("dense", "Dense Qdrant Top-20"),
        ("sparse", "BM25 Top-20"),
        ("rrf", "Fusion RRF"),
        ("rerank", "Cross-Encoder 10→5"),
    ):
        ok = "OK " if t[key] < SLA_MS[key] else "HORS SLA"
        print(f"  {label:22s} {t[key]:8.1f} ms   (seuil < {SLA_MS[key]} ms)  {ok}")
    print(f"  {'Retrieval total':22s} {t['retrieval_total']:8.1f} ms   (dense et BM25 en parallèle)")

    if args.generate:
        print(f"\nRéponse ({engine.llm_model}, streaming)")
        print("-" * W)
        usage: dict[str, int] = {}
        for piece in engine.stream_generate(args.query, after.hits, t, usage):
            print(piece, end="", flush=True)
        total = t["retrieval_total"] + t.get("ttft", 0)
        print(
            f"\n\n  TTFT {t.get('ttft', 0):.0f} ms | latence avant affichage {total:.0f} ms "
            f"(seuil < 1000) | tokens : {usage.get('prompt_tokens', '?')} en entrée, "
            f"{usage.get('completion_tokens', '?')} en sortie"
        )


if __name__ == "__main__":
    main()
