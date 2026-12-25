"""Configuration centralisée, lue exclusivement depuis les variables d'environnement.

Aucun secret n'est écrit dans le code : les valeurs par défaut ne concernent
que l'environnement de développement local.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

try:  # python-dotenv est optionnel : en CI/production les variables sont injectées.
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _default_prefix(model_name: str, kind: str) -> str:
    """Les modèles de la famille E5 exigent les préfixes 'query: ' / 'passage: '."""
    if "e5" in model_name.lower():
        return "query: " if kind == "query" else "passage: "
    return ""


@dataclass(frozen=True)
class Settings:
    qdrant_host: str = field(default_factory=lambda: _env("QDRANT_HOST", "127.0.0.1"))
    qdrant_port: int = field(default_factory=lambda: int(_env("QDRANT_REST_PORT", "6333")))
    qdrant_grpc_port: int = field(default_factory=lambda: int(_env("QDRANT_GRPC_PORT", "6334")))
    # gRPC (protobuf) pour l'ingestion : ~3x plus rapide que REST/JSON (voir reports/bench_upsert.json)
    qdrant_prefer_grpc: bool = field(
        default_factory=lambda: _env("QDRANT_PREFER_GRPC", "true").lower() in ("1", "true", "yes")
    )
    collection: str = field(default_factory=lambda: _env("QDRANT_COLLECTION_NAME", "tenderscope_avis"))
    embedding_model: str = field(
        default_factory=lambda: _env("EMBEDDING_MODEL_NAME", "intfloat/multilingual-e5-small")
    )
    # torch : sentence-transformers (développement). onnx : ONNX Runtime int8 (image Docker < 350 Mo).
    inference_backend: str = field(default_factory=lambda: _env("INFERENCE_BACKEND", "torch").lower())
    models_dir: str = field(default_factory=lambda: _env("MODELS_DIR", "models"))
    embedding_device: str = field(default_factory=lambda: _env("EMBEDDING_DEVICE", "cpu"))
    database_url: str = field(
        default_factory=lambda: _env(
            "DATABASE_URL", "postgresql://appuser:change_me_local_dev@127.0.0.1:5432/tenderscope"
        )
    )
    hnsw_m: int = field(default_factory=lambda: int(_env("QDRANT_HNSW_M", "16")))
    hnsw_ef_construct: int = field(default_factory=lambda: int(_env("QDRANT_HNSW_EF_CONSTRUCT", "100")))

    @property
    def query_prefix(self) -> str:
        return os.getenv("EMBEDDING_QUERY_PREFIX", _default_prefix(self.embedding_model, "query"))

    @property
    def passage_prefix(self) -> str:
        return os.getenv("EMBEDDING_PASSAGE_PREFIX", _default_prefix(self.embedding_model, "passage"))


def get_settings() -> Settings:
    return Settings()
