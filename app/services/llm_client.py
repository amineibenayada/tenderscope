"""Client LLM 100 % asynchrone (httpx.AsyncClient) : streaming SSE de l'API compatible OpenAI.

Aucun appel bloquant : la boucle d'événements continue de servir les autres requêtes
pendant que Gemini génère. Réessais espacés (await asyncio.sleep) sur 429 / 503 / coupure réseau.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

RETRY_STATUS = {429, 503}


class LLMError(RuntimeError):
    """Erreur du fournisseur LLM (clé absente, quota, indisponibilité)."""


async def astream_chat(
    llm: dict[str, Any],
    model: str,
    messages: list[dict[str, str]],
    timings: dict[str, float] | None = None,
    usage: dict[str, int] | None = None,
    max_tokens: int = 1024,
) -> AsyncIterator[str]:
    key = llm.get("api_key") or ""
    if not key or key.startswith("your_"):
        raise LLMError(f"Clé API absente pour {llm.get('provider')} : complétez le fichier .env.")
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": max_tokens,  # inclut les tokens de réflexion de Gemini
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    effort = os.getenv("LLM_REASONING_EFFORT", "minimal" if llm.get("provider") == "gemini" else "")
    if effort:
        body["reasoning_effort"] = effort
    url = f"{llm['base_url']}/chat/completions"
    headers = {"Authorization": f"Bearer {key}"}
    t0 = time.perf_counter()
    timeout = httpx.Timeout(120.0, connect=15.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        for attempt in range(6):
            try:
                async with client.stream("POST", url, json=body, headers=headers) as resp:
                    if resp.status_code == 400 and "reasoning_effort" in body:
                        body.pop("reasoning_effort")  # modèle sans réglage de réflexion
                        continue
                    if resp.status_code in RETRY_STATUS and attempt < 5:
                        await asyncio.sleep(2**attempt)
                        continue
                    if resp.status_code >= 400:
                        detail = (await resp.aread()).decode("utf-8", "replace")[:300]
                        raise LLMError(f"LLM HTTP {resp.status_code} : {detail}")
                    first = True
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        data = line[6:].strip()
                        if data == "[DONE]":
                            break
                        chunk = json.loads(data)
                        if chunk.get("usage") and usage is not None:
                            usage.update({k: v for k, v in chunk["usage"].items() if isinstance(v, int)})
                        delta = (chunk.get("choices") or [{}])[0].get("delta", {}).get("content")
                        if delta:
                            if first and timings is not None:
                                timings["ttft"] = (time.perf_counter() - t0) * 1000
                                first = False
                            yield delta
                    if timings is not None:
                        timings["generation"] = (time.perf_counter() - t0) * 1000
                    return
            except (httpx.ConnectError, httpx.ReadTimeout) as exc:
                if attempt == 5:
                    raise LLMError(f"LLM injoignable : {exc}") from exc
                await asyncio.sleep(2 * (attempt + 1))
    raise LLMError("LLM indisponible après plusieurs essais")
