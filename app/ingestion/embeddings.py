"""Encapsulation du modèle d'embeddings (bi-encoder), avec PyTorch ou ONNX Runtime.

- import paresseux : les tests unitaires n'ont pas besoin de torch ;
- gestion des préfixes E5 ('query: ' / 'passage: ') ;
- vecteurs normalisés L2 -> similarité cosinus = produit scalaire ;
- ``token_len`` expose le VRAI tokenizer du modèle au chunker.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from app.ingestion.config import Settings

logger = logging.getLogger(__name__)


class EmbedderProtocol(Protocol):
    dim: int
    max_seq_length: int

    def token_len(self, text: str) -> int: ...
    def encode_passages(self, texts: list[str]) -> list[list[float]]: ...
    def encode_query(self, query: str) -> list[float]: ...


def load_embedder(settings: Settings) -> EmbedderProtocol:
    """INFERENCE_BACKEND=onnx en production (image légère), torch en développement."""
    if settings.inference_backend == "onnx":
        from app.services.onnx_models import OnnxEmbedder

        return OnnxEmbedder(settings.models_dir, settings.query_prefix, settings.passage_prefix)
    return Embedder(
        settings.embedding_model, settings.embedding_device, settings.query_prefix, settings.passage_prefix
    )


class Embedder:
    def __init__(
        self,
        model_name: str,
        device: str = "cpu",
        query_prefix: str = "",
        passage_prefix: str = "",
        batch_size: int = 64,
    ) -> None:
        from sentence_transformers import SentenceTransformer  # import paresseux

        logger.info("Chargement du modèle d'embeddings %s (device=%s)...", model_name, device)
        self.model_name = model_name
        self.model = SentenceTransformer(model_name, device=device)
        self.query_prefix = query_prefix
        self.passage_prefix = passage_prefix
        self.batch_size = batch_size
        self.dim = int(self.model.get_sentence_embedding_dimension())
        self.max_seq_length = int(getattr(self.model, "max_seq_length", 512) or 512)
        logger.info("Modèle prêt : dimension=%d, max_seq_length=%d", self.dim, self.max_seq_length)

    def token_len(self, text: str) -> int:
        tokenizer = getattr(self.model, "tokenizer", None)
        if tokenizer is None:
            return max(1, len(text) // 4)
        return len(tokenizer(text, add_special_tokens=False, verbose=False)["input_ids"])

    def encode_passages(self, texts: list[str]) -> list[list[float]]:
        vectors = self.model.encode(
            [self.passage_prefix + t for t in texts],
            batch_size=self.batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vectors.tolist()

    def encode_query(self, query: str) -> list[float]:
        vector = self.model.encode(
            self.query_prefix + query, normalize_embeddings=True, show_progress_bar=False
        )
        return vector.tolist()
