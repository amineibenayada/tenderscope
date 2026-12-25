"""Télécharge les modèles ONNX int8 dans MODELS_DIR (reprise automatique après une coupure réseau).

    python scripts/download_models.py

Lancé par le service « models » de docker-compose.prod.yml et par l'initContainer Kubernetes.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx

HUB = "https://huggingface.co"
FILES = {
    "embedder/model.onnx": ("Xenova/multilingual-e5-small", "onnx/model_quantized.onnx"),
    "embedder/tokenizer.json": ("Xenova/multilingual-e5-small", "tokenizer.json"),
    "reranker/model.onnx": ("Xenova/bge-reranker-base", "onnx/model_quantized.onnx"),
    "reranker/tokenizer.json": ("Xenova/bge-reranker-base", "tokenizer.json"),
}


def download(url: str, target: Path, attempts: int = 30) -> None:
    if target.exists():
        print(f"déjà présent : {target}", flush=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    for attempt in range(1, attempts + 1):
        done = part.stat().st_size if part.exists() else 0
        headers = {"Accept-Encoding": "identity"} | ({"Range": f"bytes={done}-"} if done else {})
        try:
            with httpx.stream("GET", url, headers=headers, follow_redirects=True, timeout=30) as r:
                if r.status_code == 416:  # fichier partiel déjà complet
                    break
                r.raise_for_status()
                resumed = r.status_code == 206
                length = int(r.headers.get("content-length", 0))
                total = length + (done if resumed else 0)
                print(f"{target} ({total / 1e6:.0f} Mo, déjà {done / 1e6:.0f} Mo)", flush=True)
                with part.open("ab" if resumed else "wb") as f:
                    for block in r.iter_raw(1 << 20):
                        f.write(block)
            if length and part.stat().st_size != total:
                raise httpx.ReadError("téléchargement incomplet")
            break
        except httpx.HTTPError as exc:
            if attempt == attempts:
                raise
            print(f"  coupure ({exc}), reprise [{attempt}/{attempts}]", flush=True)
            time.sleep(3)
    part.replace(target)


def main() -> int:
    root = Path(os.getenv("MODELS_DIR", "models"))
    for name, (repo, path) in FILES.items():
        download(f"{HUB}/{repo}/resolve/main/{path}", root / name)
    print("Modèles prêts.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
