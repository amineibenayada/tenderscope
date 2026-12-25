"""Teste 4 appels rapides sur chaque modèle Gemini pour voir les limites de quota (429)."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import requests

from app.ingestion import config  # noqa: F401
from app.services.rag_engine import llm_config

cfg = llm_config()
for model in ("gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-3-flash-preview"):
    for i in range(2):
        t0 = time.perf_counter()
        r = requests.post(
            f"{cfg['base_url']}/chat/completions",
            headers={"Authorization": f"Bearer {cfg['api_key']}"},
            json={
                "model": model,
                "messages": [{"role": "user", "content": "Dis OK"}],
                "max_tokens": 5,
                "reasoning_effort": "minimal",
            },
            timeout=60,
        )
        msg = "" if r.ok else r.text[:400].replace("\n", " ")
        print(
            f"{model} appel {i + 1}: {r.status_code} {(time.perf_counter() - t0) * 1000:.0f} ms {msg}",
            flush=True,
        )
