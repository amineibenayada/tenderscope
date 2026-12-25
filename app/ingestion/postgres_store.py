"""Stockage relationnel PostgreSQL (asyncpg).

Rôle dans l'architecture :
- table ``avis`` : métadonnées structurées de chaque avis -> socle du futur
  copilote BI Text-to-SQL (US-13) et de l'historique ;
- table ``ingestion_runs`` : journal d'audit MLOps de chaque exécution.
Le schéma est créé par infra/postgres/init.sql au premier démarrage du conteneur.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from app.ingestion.boamp import Notice

logger = logging.getLogger(__name__)

UPSERT_AVIS = """
INSERT INTO avis (doc_id, objet, acheteur, departements, type_marche, descripteurs, cpv,
                  nature, procedure, famille, date_parution, date_limite, url, content_hash)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
ON CONFLICT (doc_id) DO UPDATE SET
  objet=EXCLUDED.objet, acheteur=EXCLUDED.acheteur, departements=EXCLUDED.departements,
  type_marche=EXCLUDED.type_marche, descripteurs=EXCLUDED.descripteurs, cpv=EXCLUDED.cpv,
  nature=EXCLUDED.nature, procedure=EXCLUDED.procedure, famille=EXCLUDED.famille,
  date_parution=EXCLUDED.date_parution, date_limite=EXCLUDED.date_limite, url=EXCLUDED.url,
  content_hash=EXCLUDED.content_hash, updated_at=now()
"""


def _to_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)  # TIMESTAMPTZ exige une date "aware"


async def save_notices(database_url: str, notices: list[Notice]) -> int:
    import asyncpg  # import paresseux

    conn = await asyncpg.connect(database_url)
    try:
        rows = [
            (
                n.doc_id,
                n.objet,
                n.acheteur,
                n.departements,
                n.type_marche,
                n.descripteurs,
                n.cpv,
                n.nature,
                n.procedure,
                n.famille,
                _to_dt(n.date_parution),
                _to_dt(n.date_limite),
                n.url,
                n.content_hash(),
            )
            for n in notices
        ]
        await conn.executemany(UPSERT_AVIS, rows)
        return len(rows)
    finally:
        await conn.close()


async def save_run(database_url: str, report: dict) -> None:
    import asyncpg

    conn = await asyncpg.connect(database_url)
    try:
        await conn.execute(
            "INSERT INTO ingestion_runs (collection, strategy, embedding_model, notices, chunks,"
            " duration_s, report) VALUES ($1,$2,$3,$4,$5,$6,$7::jsonb)",
            report["collection"],
            report["chunk_strategy"],
            report["embedding_model"],
            report["notices_indexed"],
            report["chunks_indexed"],
            report["duration_s"],
            json.dumps(report, ensure_ascii=False),
        )
    finally:
        await conn.close()
