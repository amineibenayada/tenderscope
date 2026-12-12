"""Vérifie la connexion au LLM configuré (.env) et liste les modèles disponibles."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import requests

from app.ingestion import config  # noqa: F401  (charge .env)
from app.services.rag_engine import llm_config

cfg = llm_config()
print(
    "Fournisseur :",
    cfg["provider"],
    "| modèle :",
    cfg["model"],
    "| clé présente :",
    bool(cfg["api_key"]) and not str(cfg["api_key"]).startswith("your_"),
)
r = requests.get(
    f"{cfg['base_url']}/models", headers={"Authorization": f"Bearer {cfg['api_key']}"}, timeout=30
)
print("GET /models :", r.status_code)
if r.ok:
    ids = sorted(m.get("id", "") for m in r.json().get("data", []))
    print(
        "Modèles :",
        ", ".join(
            i
            for i in ids
            if ("gemini-3" in i or "gemini-4" in i)
            and "audio" not in i
            and "tts" not in i
            and "image" not in i
        ),
    )
t0 = time.perf_counter()
r = requests.post(
    f"{cfg['base_url']}/chat/completions",
    headers={"Authorization": f"Bearer {cfg['api_key']}"},
    json={
        "model": cfg["model"],
        "messages": [{"role": "user", "content": "Réponds juste : OK"}],
        "max_tokens": 10,
    },
    timeout=60,
)
print("POST /chat/completions :", r.status_code, f"{(time.perf_counter() - t0) * 1000:.0f} ms", r.text[:300])
