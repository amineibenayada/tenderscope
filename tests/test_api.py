"""Tests des endpoints de l'API S4 avec un faux moteur RAG (ni modèle, ni Qdrant, ni LLM).

La base est une SQLite asynchrone temporaire (aiosqlite) : on vérifie aussi la persistance.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field

import pytest

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./.pytest_api.db"
pytest.importorskip("fastapi")
pytest.importorskip("sse_starlette")
pytest.importorskip("aiosqlite")

from fastapi.testclient import TestClient  # noqa: E402

import app.api.main as api_main  # noqa: E402


@dataclass
class FakeHit:
    chunk_id: str = "26-116311_c001"
    doc_id: str = "26-116311"
    text: str = "27SRP03 - Réhabilitation du pont de Saint Just"
    payload: dict = field(default_factory=lambda: {"objet": "27SRP03 - Pont", "acheteur": "Ardèche"})
    score_dense: float | None = 0.8
    score_rrf: float | None = 0.03
    score_rerank: float | None = 0.13


@dataclass
class FakeResult:
    hits: list
    timings: dict


class FakeEngine:
    collection = "tenderscope_avis"
    llm = {"provider": "fake", "model": "fake-llm"}
    llm_model = "fake-llm"
    reranker = object()

    class client:  # noqa: N801
        @staticmethod
        def get_collection(_name):
            return type("Info", (), {"points_count": 42})()

    def __init__(self):
        self.calls = []

    def retrieve(self, query, top_k, filters, mode):
        self.calls.append((query, top_k, filters, mode))
        return FakeResult([FakeHit()], {"encode": 1.0, "retrieval_total": 2.0})

    async def astream_generate(self, question, hits, timings, usage):
        for tok in ["La ", "référence ", "27SRP03 ", "[Avis BOAMP 26-116311]."]:
            yield tok
        usage.update({"prompt_tokens": 10, "completion_tokens": 4})


@pytest.fixture(scope="module")
def client():
    if os.path.exists(".pytest_api.db"):
        os.remove(".pytest_api.db")
    api_main.ENGINE_FACTORY = FakeEngine
    with TestClient(api_main.app) as c:
        yield c
    if os.path.exists(".pytest_api.db"):
        os.remove(".pytest_api.db")


def _events(resp) -> list[dict]:
    return [json.loads(line[5:]) for line in resp.iter_lines() if line.startswith("data:")]


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "healthy"
    assert body["services"] == {"qdrant": True, "postgresql": True, "reranker": True}
    assert body["collection_points"] == 42


@pytest.mark.parametrize(
    "payload",
    [
        {"prompt": "x"},
        {"prompt": "   "},
        {"prompt": "question valide", "top_k": 0},
        {"prompt": "ok ok", "bad": 1},
    ],
)
def test_validation_422(client, payload):
    r = client.post("/api/v1/chat/stream", json=payload)
    assert r.status_code == 422
    assert r.json()["error"] == "Requête invalide"
    assert "Traceback" not in r.text


def test_stream_sse_order_and_format(client):
    with client.stream("POST", "/api/v1/chat/stream", json={"prompt": "27SRP03 ?", "session_id": "t1"}) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        events = _events(r)
    types = [e["type"] for e in events]
    assert types[:3] == ["status", "status", "sources"]
    assert types[-1] == "done"
    assert "".join(e["content"] for e in events if e["type"] == "token").startswith("La référence")
    assert events[2]["citations"][0]["document_id"] == "26-116311"
    assert events[-1]["total_latency_ms"] >= 0 and events[-1]["usage"]["completion_tokens"] == 4


def test_filters_are_forwarded(client):
    eng = client.app.state.engine
    body = {"prompt": "marché de travaux", "filters": {"departement": "07", "category": "TRAVAUX"}}
    client.post("/api/v1/chat/sync", json=body)
    assert eng.calls[-1][2] == {"departement": "07", "category": "TRAVAUX"}


def test_sync_and_history_persisted(client):
    r = client.post("/api/v1/chat/sync", json={"prompt": "27SRP03 ?", "session_id": "t2"})
    assert r.status_code == 200
    assert r.json()["citations"][0]["chunk_id"] == "26-116311_c001"
    for _ in range(20):  # la persistance est une tâche de fond
        h = client.get("/api/v1/history", params={"session_id": "t2"}).json()
        if h["total"] == 2:
            break
        time.sleep(0.05)
    assert h["total"] == 2
    roles = {i["role"] for i in h["items"]}
    assert roles == {"user", "assistant"}
    assistant = next(i for i in h["items"] if i["role"] == "assistant")
    assert assistant["citations_data"][0]["document_id"] == "26-116311"
    assert assistant["tokens_out"] == 4


def test_history_pagination_validation(client):
    assert client.get("/api/v1/history", params={"limit": 0}).status_code == 422
    assert client.get("/api/v1/history", params={"limit": 1}).json()["limit"] == 1


def test_openapi_documents_dtos(client):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    for name in ("QueryRequest", "CitationDTO", "QueryResponse", "HealthCheckResponse", "ErrorResponse"):
        assert name in schemas
    assert schemas["QueryRequest"]["properties"]["prompt"]["minLength"] == 3


def test_sources_expose_full_chunk_for_drawer(client):
    """S5 : le Source Drawer affiche le texte intégral du chunk et ses scores."""
    with client.stream("POST", "/api/v1/chat/stream", json={"prompt": "27SRP03 ?"}) as r:
        cit = next(e for e in _events(r) if e["type"] == "sources")["citations"][0]
    assert cit["content"].startswith("27SRP03")
    assert cit["score_rerank"] == 0.13 and cit["score_cosine"] == 0.8


def test_cors_allows_frontend(client):
    r = client.options(
        "/api/v1/chat/stream",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
