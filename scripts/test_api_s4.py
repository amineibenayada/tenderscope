"""Test de bout en bout de l'API S4 : /health, 422, /api/v1/chat/stream (SSE), /api/v1/history."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.api.main import app  # noqa: E402

Q = "À quoi correspond la référence 27SRP03 et quelle est sa date limite ?"

with TestClient(app) as client:
    print("GET /health ->", client.get("/health").json())
    r = client.post("/api/v1/chat/stream", json={"prompt": "x"})
    print("POST prompt trop court ->", r.status_code, r.json())
    print("\nPOST /api/v1/chat/stream (SSE) :")
    with client.stream("POST", "/api/v1/chat/stream", json={"prompt": Q, "session_id": "demo-s4"}) as resp:
        print("  ", resp.status_code, resp.headers.get("content-type"))
        for line in resp.iter_lines():
            if not line.startswith("data:"):
                continue
            d = json.loads(line[5:])
            if d["type"] == "token":
                print(d["content"], end="", flush=True)
            elif d["type"] == "sources":
                print(f"   [sources] {[c['document_id'] for c in d['citations']]}")
            else:
                print(f"\n   [{d['type']}] {d}")
    time.sleep(2)
    print(
        "\nGET /api/v1/history ->",
        json.dumps(client.get("/api/v1/history?limit=2").json(), ensure_ascii=False)[:600],
    )
