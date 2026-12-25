"""Client LLM asynchrone : lecture du flux SSE, TTFT, usage, réessai sur 429 (sans réseau)."""

from __future__ import annotations

import json

import httpx
import pytest

from app.services import llm_client

LLM = {"provider": "gemini", "base_url": "https://llm.test/v1", "api_key": "test-key"}


def _sse(*chunks: dict) -> bytes:
    lines = [f"data: {json.dumps(c)}\n\n" for c in chunks] + ["data: [DONE]\n\n"]
    return "".join(lines).encode()


def _patch(monkeypatch, handler):
    real = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real(*args, **kwargs)

    monkeypatch.setattr(llm_client.httpx, "AsyncClient", factory)
    monkeypatch.setattr(llm_client.asyncio, "sleep", _no_sleep)


async def _no_sleep(_s):
    return None


async def test_stream_tokens_usage_and_retry(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, text="quota")
        body = json.loads(request.content)
        assert body["stream"] is True and request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(
            200,
            content=_sse(
                {"choices": [{"delta": {"content": "Bon"}}]},
                {"choices": [{"delta": {"content": "jour"}}]},
                {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 2}},
            ),
        )

    _patch(monkeypatch, handler)
    timings, usage = {}, {}
    tokens = [t async for t in llm_client.astream_chat(LLM, "m", [], timings, usage)]
    assert tokens == ["Bon", "jour"]
    assert usage == {"prompt_tokens": 7, "completion_tokens": 2}
    assert "ttft" in timings and calls["n"] == 2


async def test_missing_key_raises():
    with pytest.raises(llm_client.LLMError):
        [t async for t in llm_client.astream_chat({**LLM, "api_key": ""}, "m", [])]


async def test_http_error_raises(monkeypatch):
    _patch(monkeypatch, lambda r: httpx.Response(401, text="bad key"))
    with pytest.raises(llm_client.LLMError, match="401"):
        [t async for t in llm_client.astream_chat(LLM, "m", [])]
