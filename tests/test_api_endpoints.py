"""Tests d'intégration E2E : FastAPI + moteur RAG réel, via httpx.AsyncClient et ASGITransport."""

from __future__ import annotations

import asyncio
import json

import pytest

from app.services.llm_client import LLMError

pytestmark = pytest.mark.e2e
PAYLOAD = {"prompt": "À quoi correspond la référence 27SRP03 ?", "session_id": "e2e"}


async def read_events(client, payload=PAYLOAD) -> list[dict]:
    async with client.stream("POST", "/api/v1/chat/stream", json=payload) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        return [json.loads(line[5:]) async for line in response.aiter_lines() if line.startswith("data:")]


async def test_chat_stream_protocol(async_client):
    events = await read_events(async_client)
    types = [e["type"] for e in events]
    # Ordre du protocole : status… → sources → token… → done
    assert types[0] == "status" and types[-1] == "done"
    assert types.index("sources") < types.index("token")
    assert types.count("sources") == types.count("done") == 1

    sources = next(e for e in events if e["type"] == "sources")["citations"]
    assert sources[0]["document_id"] == "26-116311" and sources[0]["score_rerank"] == 0.9
    answer = "".join(e["content"] for e in events if e["type"] == "token")
    assert answer.endswith("[Avis BOAMP 26-116311].")
    done = events[-1]
    assert done["total_latency_ms"] >= done["ttft_ms"] >= 0
    assert done["usage"] == {"prompt_tokens": 100, "completion_tokens": 3}


async def test_every_citation_of_the_answer_exists_in_the_sources(async_client):
    import re

    events = await read_events(async_client)
    answer = "".join(e.get("content", "") for e in events if e["type"] == "token")
    known = {c["document_id"] for e in events if e["type"] == "sources" for c in e["citations"]}
    assert set(re.findall(r"\d{2}-\d{6}", answer)) <= known


async def test_llm_is_called_once_with_the_retrieved_context(async_client, mock_llm):
    await read_events(async_client)
    mock_llm.assert_awaited_once()
    assert "27SRP03" in mock_llm.await_args.kwargs["messages"][1]["content"]


@pytest.mark.parametrize("payload", [{}, {"prompt": ""}, {"prompt": "valide", "top_k": 21}, {"prompt": 12}])
async def test_invalid_requests_return_422(async_client, payload):
    response = await async_client.post("/api/v1/chat/stream", json=payload)
    assert response.status_code == 422
    assert response.json()["error"] == "Requête invalide"


async def test_qdrant_outage_is_announced_and_answered(async_client, mock_qdrant_client):
    mock_qdrant_client.search.side_effect = ConnectionError("arrêté")
    events = await read_events(async_client)
    assert any("mots exacts seule" in e.get("message", "") for e in events)
    assert events[-1]["type"] == "done"


async def test_llm_failure_becomes_an_error_event(async_client, mock_llm):
    mock_llm.side_effect = LLMError("quota dépassé")
    events = await read_events(async_client)
    assert events[-1] == {"type": "error", "message": "quota dépassé"}


async def test_unexpected_failure_hides_technical_details(async_client, mock_llm):
    mock_llm.side_effect = ValueError("mot de passe=secret")
    events = await read_events(async_client)
    assert events[-1]["type"] == "error" and "secret" not in events[-1]["message"]


async def test_sync_llm_failure_returns_503(async_client, mock_llm):
    mock_llm.side_effect = LLMError("quota dépassé")
    response = await async_client.post("/api/v1/chat/sync", json=PAYLOAD)
    assert response.status_code == 503


async def test_concurrent_requests_are_all_served(async_client):
    results = await asyncio.gather(
        *(async_client.post("/api/v1/chat/sync", json={"prompt": f"27SRP03 {i}"}) for i in range(8))
    )
    assert [r.status_code for r in results] == [200] * 8


async def test_history_and_metrics_after_an_answer(async_client):
    await read_events(async_client)
    for _ in range(50):  # l'enregistrement est une tâche de fond
        metrics = (await async_client.get("/api/v1/metrics")).json()
        if metrics["answers"]:
            break
        await asyncio.sleep(0.02)
    assert metrics["answers"] == 1 and metrics["tokens_out_total"] == 3
    assert metrics["latency_ms"]["p95"] >= 0
    history = (await async_client.get("/api/v1/history", params={"session_id": "e2e"})).json()
    assert [m["role"] for m in history["items"]].count("assistant") == 1


async def test_probes(async_client, mock_qdrant_client):
    assert (await async_client.get("/health/live")).json() == {"status": "alive"}
    assert (await async_client.get("/health/ready")).status_code == 200
    mock_qdrant_client.get_collection.side_effect = ConnectionError
    ready = await async_client.get("/health/ready")
    assert ready.status_code == 503 and ready.json()["services"]["qdrant"] is False
    assert (await async_client.get("/health")).json()["status"] == "degraded"


async def test_unknown_route_returns_normalized_json(async_client):
    response = await async_client.get("/inconnue")
    assert response.status_code == 404 and "error" in response.json()
