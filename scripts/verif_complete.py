"""Vérification complète S1 → S4 : vrai serveur Uvicorn + vraie requête SSE (comme curl -N)."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8001"  # 8001 : ne gêne pas un serveur déjà lancé sur 8000
Q = "À quoi correspond la référence 27SRP03 et quelle est sa date limite ?"

print("== S4 : démarrage d'Uvicorn (python -m uvicorn app.api.main:app --port 8001)")
srv = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "app.api.main:app", "--port", "8001"],
    cwd=ROOT,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.STDOUT,
)
try:
    for _ in range(90):
        try:
            if httpx.get(f"{BASE}/health", timeout=2).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(1)
    print("GET /health ->", httpx.get(f"{BASE}/health", timeout=10).json())
    print("GET /docs ->", httpx.get(f"{BASE}/docs", timeout=10).status_code, "(Swagger)")
    r = httpx.post(f"{BASE}/api/v1/chat/stream", json={"prompt": ""}, timeout=10)
    print("POST prompt vide ->", r.status_code, r.json())
    print("\nPOST /api/v1/chat/stream (SSE, réception au fil de l'eau) :")
    t0 = time.perf_counter()
    with httpx.stream(
        "POST", f"{BASE}/api/v1/chat/stream", json={"prompt": Q, "session_id": "verif"}, timeout=60
    ) as s:
        for line in s.iter_lines():
            if line.startswith("data:"):
                d = json.loads(line[5:])
                ms = (time.perf_counter() - t0) * 1000
                if d["type"] == "token":
                    print(d["content"], end="", flush=True)
                else:
                    extra = d.get("message") or [c["document_id"] for c in d.get("citations") or []] or d
                    print(f"\n  [{ms:6.0f} ms] {d['type']}: {extra}")
    time.sleep(1.5)
    h = httpx.get(f"{BASE}/api/v1/history?limit=2&session_id=verif", timeout=10).json()
    print(
        "\nGET /api/v1/history -> total",
        h["total"],
        "| dernier :",
        h["items"][0]["role"],
        h["items"][0]["content"][:80],
    )
finally:
    srv.terminate()
    srv.wait(timeout=15)
    print("\nServeur arrêté.")
