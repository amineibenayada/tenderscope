"""Chargement du Cross-Encoder : PyTorch (développement) ou ONNX Runtime int8 (production)."""

from __future__ import annotations

import logging
from typing import Any

from app.ingestion.config import Settings

logger = logging.getLogger(__name__)


def load_reranker(settings: Settings, model_name: str, max_length: int) -> Any:
    """Renvoie un objet exposant ``predict(paires) -> scores dans [0, 1]``."""
    logger.info("Chargement du Cross-Encoder %s (%s)...", model_name, settings.inference_backend)
    if settings.inference_backend == "onnx":
        from app.services.onnx_models import OnnxCrossEncoder

        return OnnxCrossEncoder(settings.models_dir, max_length)
    from sentence_transformers import CrossEncoder

    return CrossEncoder(model_name, max_length=max_length, device=settings.embedding_device)
