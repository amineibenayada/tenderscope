"""Préparation de la Séance 3 : vérifie que le reranker Cross-Encoder et Ragas sont prêts.

Livrable « Préparation du Reranker » (avant S3) :
  1. télécharge et met en cache le modèle de reranking (BAAI/bge-reranker-base par défaut) ;
  2. teste le reranking sur une paire statique (question, passage pertinent / non pertinent),
     exactement comme demandé dans la première étape du sprint S3 ;
  3. mesure la latence de scoring de 20 paires (budget S3 : < 150 ms pour le Top-20) ;
  4. vérifie l'installation de Ragas et de datasets.
Résultat : reports/s3_preparation.json

    pip install -r requirements-s3.txt
    python scripts/prepare_s3.py
"""

from __future__ import annotations

import argparse
import importlib
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

QUESTION = "Quelle collectivité recherche une entreprise de ménage pour ses bureaux ?"
PERTINENT = ("Objet : Prestations de nettoyage de locaux. Entretien quotidien des bureaux et "
             "des sanitaires des bâtiments communaux.")
NON_PERTINENT = ("Objet : Réhabilitation du pont de Saint Just. Travaux de génie civil sur "
                 "l'ouvrage d'art et reprise des maçonneries.")


def check_package(name: str) -> str:
    try:
        module = importlib.import_module(name)
        return getattr(module, "__version__", "installé")
    except ImportError:
        return "MANQUANT"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="BAAI/bge-reranker-base")
    args = parser.parse_args()

    from sentence_transformers import CrossEncoder

    t0 = time.perf_counter()
    reranker = CrossEncoder(args.model, max_length=512)
    load_s = time.perf_counter() - t0

    scores = reranker.predict([[QUESTION, PERTINENT], [QUESTION, NON_PERTINENT]])
    pairs = [[QUESTION, PERTINENT if i % 2 else NON_PERTINENT] for i in range(20)]
    reranker.predict(pairs)  # échauffement
    t1 = time.perf_counter()
    reranker.predict(pairs)
    top20_ms = (time.perf_counter() - t1) * 1000

    report = {
        "reranker_model": args.model,
        "load_s": round(load_s, 2),
        "score_pertinent": round(float(scores[0]), 4),
        "score_non_pertinent": round(float(scores[1]), 4),
        "classement_correct": bool(scores[0] > scores[1]),
        "latence_rerank_top20_ms": round(top20_ms, 1),
        "budget_s3_lt_150ms": top20_ms < 150,
        "ragas": check_package("ragas"),
        "datasets": check_package("datasets"),
        "rank_bm25": check_package("rank_bm25"),
    }
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "s3_preparation.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== Préparation Séance 3 ===")
    for key, value in report.items():
        print(f"  {key:<26}: {value}")
    if not report["classement_correct"]:
        print("  ATTENTION : le passage pertinent n'est pas classé premier.")
    if not report["budget_s3_lt_150ms"]:
        print("  Note : > 150 ms sur CPU. Pistes S3 : GPU, max_length réduit, Top-10 au lieu de Top-20.")


if __name__ == "__main__":
    main()
