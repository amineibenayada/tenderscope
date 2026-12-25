"""Accès Qdrant et PostgreSQL de l'ingestion, avec AsyncMock (aucun service démarré)."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.ingestion import postgres_store, qdrant_store


def qdrant(existing: list[str], dim: int = 384) -> AsyncMock:
    client = AsyncMock(name="AsyncQdrantClient")
    client.get_collections.return_value = SimpleNamespace(
        collections=[SimpleNamespace(name=n) for n in existing]
    )
    client.get_collection.return_value = SimpleNamespace(
        config=SimpleNamespace(params=SimpleNamespace(vectors=SimpleNamespace(size=dim)))
    )
    return client


async def test_collection_is_created_with_cosine_and_payload_indexes():
    client = qdrant([])
    await qdrant_store.ensure_collection(client, "avis", 384)
    vectors = client.create_collection.await_args.kwargs["vectors_config"]
    assert vectors.size == 384 and vectors.distance.value == "Cosine"
    assert client.create_payload_index.await_count == len(qdrant_store.PAYLOAD_INDEXES)


async def test_existing_collection_is_reused_or_recreated():
    client = qdrant(["avis"])
    await qdrant_store.ensure_collection(client, "avis", 384)
    client.create_collection.assert_not_awaited()
    await qdrant_store.ensure_collection(client, "avis", 384, recreate=True)
    client.delete_collection.assert_awaited_once_with("avis")
    client.create_collection.assert_awaited_once()


async def test_dimension_mismatch_is_refused():
    with pytest.raises(ValueError, match="dimension 1024"):
        await qdrant_store.ensure_collection(qdrant(["avis"], dim=1024), "avis", 384)


async def test_upsert_retries_then_gives_up(monkeypatch):
    monkeypatch.setattr(qdrant_store.asyncio, "sleep", AsyncMock())
    client = AsyncMock()
    client.upsert.side_effect = [ConnectionError, ConnectionError, None]
    assert await qdrant_store.upsert_batch(client, "avis", []) >= 0
    client.upsert.side_effect = ConnectionError
    with pytest.raises(ConnectionError):
        await qdrant_store.upsert_batch(client, "avis", [], retries=2)


async def test_delete_doc_points():
    client = AsyncMock()
    await qdrant_store.delete_doc_points(client, "avis", [])
    client.delete.assert_not_awaited()
    await qdrant_store.delete_doc_points(client, "avis", ["26-1"])
    client.delete.assert_awaited_once()


def test_build_filter():
    assert qdrant_store.build_filter() is None
    built = qdrant_store.build_filter("07", "travaux", "45000000", 100.0)
    assert built is not None and [c.key for c in built.must] == [
        "departement",
        "category",
        "cpv",
        "date_limite_ts",
    ]
    assert built.must[1].match.value == "TRAVAUX"


@pytest.fixture
def connection(monkeypatch) -> AsyncMock:
    conn = AsyncMock(name="asyncpg.Connection")
    monkeypatch.setitem(sys.modules, "asyncpg", MagicMock(connect=AsyncMock(return_value=conn)))
    return conn


async def test_save_notices_uses_aware_dates_and_closes(connection):
    notice = MagicMock(doc_id="26-1", date_parution="2026-12-01", date_limite="date illisible")
    assert await postgres_store.save_notices("postgresql://x", [notice]) == 1
    row = connection.executemany.await_args.args[1][0]
    assert row[10].tzinfo is not None and row[11] is None
    connection.close.assert_awaited_once()


async def test_save_run_closes_connection_on_error(connection):
    connection.execute.side_effect = RuntimeError
    report = dict.fromkeys(
        (
            "collection",
            "chunk_strategy",
            "embedding_model",
            "notices_indexed",
            "chunks_indexed",
            "duration_s",
        ),
        1,
    )
    with pytest.raises(RuntimeError):
        await postgres_store.save_run("postgresql://x", report)
    connection.close.assert_awaited_once()
