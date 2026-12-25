"""Collecte des avis de marchés publics depuis l'API Open Data officielle du BOAMP (DILA).

Source : https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/records
Licence Ouverte (Etalab) : réutilisation libre, mention de la source et de la date obligatoire.

Contraintes de l'API (Opendatasoft Explore v2.1) prises en compte :
- 100 enregistrements maximum par page ; offset + limit <= 10 000 -> on collecte JOUR PAR JOUR ;
- ``order_by`` obligatoire pour une pagination stable ;
- HTTP 429 / 5xx -> retry avec backoff exponentiel.

Sorties :
- data/raw/boamp/boamp_avis_<debut>_<fin>.jsonl : brut complet (ignoré par Git, contient des PII) ;
- data/raw/sample/boamp_sample.jsonl : échantillon nettoyé des PII, versionné dans Git.

Exemples :
    python scripts/fetch_boamp.py --days 7
    python scripts/fetch_boamp.py --from 2026-11-01 --to 2026-11-30 --max 5000
    python scripts/fetch_boamp.py --reference      # corpus figé du benchmark
    python scripts/fetch_boamp.py --stats
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ingestion.pii import scrub_record  # noqa: E402

API = "https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/records"
HEADERS = {"User-Agent": "TenderScope/0.2 (projet academique M2)", "Accept": "application/json"}
PAGE_SIZE = 100
# Corpus de référence figé (reproductibilité du benchmark data/benchmark/questions_s2.json)
REFERENCE_FROM = date(2026, 11, 27)
REFERENCE_TO = date(2026, 12, 3)
OFFSET_CAP = 10_000

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fetch_boamp")


def get_with_retry(session: requests.Session, params: dict, tries: int = 5) -> dict:
    for attempt in range(tries):
        resp = session.get(API, params=params, headers=HEADERS, timeout=(10, 60))
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code == 429 or resp.status_code >= 500:
            wait = 5 * 2**attempt
            logger.warning("HTTP %s, nouvelle tentative dans %ss", resp.status_code, wait)
            time.sleep(wait)
            continue
        raise RuntimeError(f"HTTP {resp.status_code} : {resp.text[:300]}")
    raise RuntimeError(f"Abandon après {tries} tentatives")


def build_where(day: date, nature: str) -> str:
    where = f"dateparution = date'{day.isoformat()}'"
    if nature:
        safe = nature.replace("\\", "\\\\").replace('"', '\\"')
        where += f' and nature_libelle = "{safe}"'
    return where


def fetch_day(session: requests.Session, day: date, nature: str, remaining: int) -> list[dict]:
    records: list[dict] = []
    offset = 0
    while len(records) < remaining:
        params = {
            "where": build_where(day, nature),
            "order_by": "idweb",
            "limit": PAGE_SIZE,
            "offset": offset,
        }
        data = get_with_retry(session, params)
        batch = data.get("results") or []
        records.extend(batch)
        offset += PAGE_SIZE
        total = int(data.get("total_count", 0))
        if not batch or offset >= total:
            break
        if offset + PAGE_SIZE > OFFSET_CAP:
            logger.warning("%s dépasse le plafond de 10 000 de /records : troncature.", day)
            break
        time.sleep(0.5)  # politesse envers l'API publique
    return records[:remaining]


def print_stats(session: requests.Session) -> None:
    total = get_with_retry(session, {"limit": 1}).get("total_count")
    avis = get_with_retry(session, {"limit": 1, "where": 'nature_libelle = "Avis de marché"'})
    logger.info("Volume total du dataset BOAMP : %s annonces", total)
    logger.info("Dont 'Avis de marché' : %s", avis.get("total_count"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Collecte des avis BOAMP (open data DILA)")
    parser.add_argument("--from", dest="date_from", type=date.fromisoformat)
    parser.add_argument("--to", dest="date_to", type=date.fromisoformat)
    parser.add_argument("--days", type=int, default=7, help="N derniers jours (si --from absent)")
    parser.add_argument(
        "--nature", default="Avis de marché", help="Filtre nature_libelle ('' = toutes natures)"
    )
    parser.add_argument("--max", type=int, default=5000, help="Nombre maximum d'avis")
    parser.add_argument("--out", default="data/raw/boamp")
    parser.add_argument(
        "--sample", type=int, default=200, help="Taille de l'échantillon nettoyé versionné dans Git"
    )
    parser.add_argument("--stats", action="store_true", help="Affiche la volumétrie et quitte")
    parser.add_argument(
        "--reference",
        action="store_true",
        help="Corpus de référence figé du benchmark : 2026-11-27 -> 2026-12-03",
    )
    args = parser.parse_args()

    with requests.Session() as session:
        if args.stats:
            print_stats(session)
            return
        if args.reference:
            args.date_from, args.date_to = REFERENCE_FROM, REFERENCE_TO
        date_to = args.date_to or date.today()
        date_from = args.date_from or date_to - timedelta(days=args.days - 1)
        logger.info(
            "Collecte des avis du %s au %s (max %d, nature='%s')", date_from, date_to, args.max, args.nature
        )

        records: list[dict] = []
        day = date_to
        while day >= date_from and len(records) < args.max:  # du plus récent au plus ancien
            day_records = fetch_day(session, day, args.nature, args.max - len(records))
            logger.info("  %s : %d avis", day, len(day_records))
            records.extend(day_records)
            day -= timedelta(days=1)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / f"boamp_avis_{date_from}_{date_to}.jsonl"
    with raw_path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    logger.info("%d avis bruts écrits dans %s (ignoré par Git)", len(records), raw_path)

    sample_dir = Path("data/raw/sample")
    sample_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)  # échantillon reproductible
    sample = rng.sample(records, min(args.sample, len(records)))
    sample_path = sample_dir / "boamp_sample.jsonl"
    with sample_path.open("w", encoding="utf-8") as fh:
        for rec in sample:
            fh.write(json.dumps(scrub_record(rec), ensure_ascii=False) + "\n")
    logger.info("Échantillon nettoyé des PII (%d avis) : %s", len(sample), sample_path)
    logger.info("Source : BOAMP / DILA, Licence Ouverte, extraction du %s", date.today())


if __name__ == "__main__":
    main()
