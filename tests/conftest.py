"""Fixtures partagées : le vrai moteur et la vraie API, avec toutes les E/S externes simulées.

Aucun test n'appelle Qdrant, PostgreSQL, Hugging Face ou Gemini : la fixture ``no_network`` fait
échouer immédiatement toute tentative de connexion sortante.
"""

from __future__ import annotations

import os
import socket
from collections.abc import AsyncIterator, Iterator
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./.pytest_api.db"
os.environ["GEMINI_API_KEY"] = "cle-factice"  # jamais utilisée : le client LLM est simulé
os.environ["LLM_PROVIDER"] = "gemini"
os.environ["INFERENCE_BACKEND"] = "torch"

import httpx  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402

import app.api.main as api_main  # noqa: E402
from app.core.database import Base  # noqa: E402
from app.core.database import engine as db_engine  # noqa: E402
from app.services import llm_client, rag_engine  # noqa: E402

CORPUS = [
    (
        "26-116311",
        "27SRP03 - Réhabilitation du pont de Saint Just",
        "Département de l'Ardèche",
        "07",
        "TRAVAUX",
    ),
    ("26-115433", "Nettoyage des locaux de la CCI des Landes", "CCI des Landes", "40", "SERVICES"),
    ("26-116360", "Fourniture de lanternes pour l'éclairage public", "SYANE", "74", "FOURNITURES"),
]
TOKENS = ["La référence 27SRP03 ", "désigne un pont ", "[Avis BOAMP 26-116311]."]


def point(doc: tuple[str, str, str, str, str], score: float = 0.8) -> SimpleNamespace:
    doc_id, objet, acheteur, dep, category = doc
    payload = {
        "doc_id": doc_id,
        "chunk_id": f"{doc_id}_c000",
        "objet": objet,
        "acheteur": acheteur,
        "departement": [dep],
        "category": category,
        "section": "Fiche synthèse",
        "content": f"Objet : {objet}. Date limite : 29/01/2027 à 12h00.",
        "date_limite": "2027-01-29T12:00:00+01:00",
        "source_url": f"https://www.boamp.fr/pages/avis/?q=idweb:{doc_id}",
    }
    return SimpleNamespace(payload=payload, score=score)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    real_connect = socket.socket.connect

    def guarded(self, address):
        # Windows : la boucle asyncio ouvre une paire de sockets locales, sans rapport avec le réseau.
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1"):
            raise RuntimeError(f"Appel réseau interdit dans les tests : {address}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)


@pytest.fixture
def mock_qdrant_client(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Client Qdrant simulé : renvoie des points prédéfinis (l'avis 27SRP03 n'est PAS dans le dense)."""
    client = MagicMock(name="QdrantClient")
    client.count.return_value = SimpleNamespace(count=len(CORPUS))
    client.scroll.return_value = ([point(d) for d in CORPUS], None)
    client.search.return_value = [point(CORPUS[1], 0.84), point(CORPUS[2], 0.83)]
    client.get_collection.return_value = SimpleNamespace(points_count=len(CORPUS))
    monkeypatch.setattr("qdrant_client.QdrantClient", lambda **_: client)
    return client


@pytest.fixture
def mock_cross_encoder(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Cross-Encoder simulé : score élevé si le passage contient le code demandé. Aucun poids chargé."""
    encoder = MagicMock(name="CrossEncoder")
    encoder.predict.side_effect = lambda pairs, **_: np.array(
        [0.9 if "27SRP03" in q and "27SRP03" in text else 0.1 for q, text in pairs]
    )
    monkeypatch.setattr(rag_engine, "build_reranker", lambda *_: encoder)
    return encoder


@pytest.fixture
def mock_embedder(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    embedder = MagicMock(name="Embedder", dim=384)
    embedder.encode_query.return_value = [0.1] * 384
    monkeypatch.setattr(rag_engine, "load_embedder", lambda _settings: embedder)
    return embedder


@pytest.fixture
def mock_llm(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """LLM simulé : flux de tokens fixe, donc réponses déterministes et gratuites."""
    started = AsyncMock(name="astream_chat")

    async def fake_stream(
        llm, model, messages, timings=None, usage=None, max_tokens=1024
    ) -> AsyncIterator[str]:
        await started(model=model, messages=messages)
        if timings is not None:
            timings.update(ttft=1.0, generation=2.0)
        for token in TOKENS:
            yield token
        if usage is not None:
            usage.update(prompt_tokens=100, completion_tokens=len(TOKENS))

    monkeypatch.setattr(llm_client, "astream_chat", fake_stream)
    return started


@pytest.fixture
def rag(
    mock_qdrant_client, mock_cross_encoder, mock_embedder, monkeypatch, tmp_path
) -> rag_engine.HybridRAGEngine:
    """Le VRAI moteur hybride (BM25, RRF, reranking, repli), branché sur les doublures."""
    monkeypatch.setattr(rag_engine, "CACHE_DIR", tmp_path)
    return rag_engine.HybridRAGEngine()


@pytest.fixture
async def async_client(rag, mock_llm) -> AsyncIterator[httpx.AsyncClient]:
    """httpx.AsyncClient relié directement à l'application FastAPI (ASGITransport, sans port réseau)."""
    async with db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    application = api_main.create_app()
    application.state.engine = rag
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture(scope="session", autouse=True)
def _clean_database_file() -> Iterator[None]:
    yield
    if os.path.exists(".pytest_api.db"):
        try:
            os.remove(".pytest_api.db")
        except PermissionError:  # Windows : fichier encore ouvert par le pool
            pass
