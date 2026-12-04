"""Accès à Qdrant : création de collection HNSW/Cosine, index de payload, upsert résilient."""

from __future__ import annotations

import asyncio
import logging
import time

from qdrant_client import AsyncQdrantClient, QdrantClient
from qdrant_client.http import models as qm

logger = logging.getLogger(__name__)

# Champs filtrables à chaud : un index de payload évite le pré-filtrage par scan complet.
PAYLOAD_INDEXES: dict[str, qm.PayloadSchemaType] = {
    "doc_id": qm.PayloadSchemaType.KEYWORD,
    "departement": qm.PayloadSchemaType.KEYWORD,
    "category": qm.PayloadSchemaType.KEYWORD,
    "type_marche": qm.PayloadSchemaType.KEYWORD,
    "cpv": qm.PayloadSchemaType.KEYWORD,
    "section": qm.PayloadSchemaType.KEYWORD,
    "date_limite_ts": qm.PayloadSchemaType.FLOAT,
}


async def ensure_collection(
    client: AsyncQdrantClient,
    name: str,
    dim: int,
    m: int = 16,
    ef_construct: int = 100,
    recreate: bool = False,
) -> None:
    existing = {c.name for c in (await client.get_collections()).collections}
    if name in existing and recreate:
        logger.warning("Suppression de la collection existante '%s' (--recreate).", name)
        await client.delete_collection(name)
        existing.discard(name)
    if name in existing:
        info = await client.get_collection(name)
        current_dim = info.config.params.vectors.size  # type: ignore[union-attr]
        if current_dim != dim:
            raise ValueError(
                f"La collection '{name}' a une dimension {current_dim} mais le modèle produit "
                f"{dim}. Relancez avec --recreate ou changez QDRANT_COLLECTION_NAME."
            )
        logger.info("Collection '%s' déjà présente (dim=%d).", name, dim)
    else:
        logger.info("Création de '%s' (dim=%d, Cosine, HNSW m=%d, ef_construct=%d).",
                    name, dim, m, ef_construct)
        await client.create_collection(
            collection_name=name,
            vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE),
            hnsw_config=qm.HnswConfigDiff(m=m, ef_construct=ef_construct),
        )
    for field_name, schema in PAYLOAD_INDEXES.items():
        await client.create_payload_index(name, field_name=field_name, field_schema=schema)


async def upsert_batch(
    client: AsyncQdrantClient,
    collection: str,
    points: list[qm.PointStruct],
    retries: int = 4,
) -> float:
    """Insère un lot et retourne la latence réseau+indexation en ms (retry exponentiel)."""
    for attempt in range(1, retries + 1):
        t0 = time.perf_counter()
        try:
            await client.upsert(collection_name=collection, points=points, wait=True)
            return (time.perf_counter() - t0) * 1000
        except Exception as exc:  # noqa: BLE001 - on veut résister à toute erreur réseau
            if attempt == retries:
                raise
            delay = 0.5 * 2 ** (attempt - 1)
            logger.warning("Upsert échoué (%s), tentative %d/%d dans %.1fs", exc, attempt,
                           retries, delay)
            await asyncio.sleep(delay)
    raise RuntimeError("unreachable")


async def delete_doc_points(client: AsyncQdrantClient, collection: str, doc_ids: list[str]) -> None:
    """Supprime les anciens chunks d'avis modifiés (évite les chunks orphelins)."""
    if not doc_ids:
        return
    await client.delete(
        collection_name=collection,
        points_selector=qm.FilterSelector(
            filter=qm.Filter(must=[qm.FieldCondition(key="doc_id", match=qm.MatchAny(any=doc_ids))])
        ),
        wait=True,
    )


def build_filter(
    departement: str | None = None,
    category: str | None = None,
    cpv: str | None = None,
    deadline_after_ts: float | None = None,
) -> qm.Filter | None:
    must: list[qm.Condition] = []
    if departement:
        must.append(qm.FieldCondition(key="departement", match=qm.MatchValue(value=departement)))
    if category:
        must.append(qm.FieldCondition(key="category", match=qm.MatchValue(value=category.upper())))
    if cpv:
        must.append(qm.FieldCondition(key="cpv", match=qm.MatchValue(value=cpv)))
    if deadline_after_ts is not None:
        must.append(qm.FieldCondition(key="date_limite_ts", range=qm.Range(gte=deadline_after_ts)))
    return qm.Filter(must=must) if must else None


def sync_client(host: str, port: int) -> QdrantClient:
    return QdrantClient(host=host, port=port, timeout=30)
