"""Inférence ONNX Runtime (CPU, int8) : mêmes modèles qu'en PyTorch, sans PyTorch.

Pourquoi : PyTorch pèse à lui seul plus du double de la cible d'image (350 Mo). ONNX Runtime
exécute les mêmes poids, quantifiés en int8, avec les instructions vectorielles du processeur.

Les fichiers sont téléchargés par ``scripts/download_models.py`` dans MODELS_DIR :
    models/embedder/{model.onnx, tokenizer.json}
    models/reranker/{model.onnx, tokenizer.json}
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np

MAX_TOKENS = 512


class _OnnxModel:
    def __init__(self, folder: Path, max_length: int) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        if not (folder / "model.onnx").exists():
            raise FileNotFoundError(
                f"Modèle absent : {folder / 'model.onnx'}. Lancez python scripts/download_models.py."
            )
        options = ort.SessionOptions()
        options.intra_op_num_threads = int(os.getenv("ONNX_THREADS", "0"))  # 0 : tous les cœurs physiques
        self.session = ort.InferenceSession(
            str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self.inputs = {i.name for i in self.session.get_inputs()}
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length)
        pad_id = self.tokenizer.token_to_id("<pad>")
        self.tokenizer.enable_padding(pad_id=1 if pad_id is None else pad_id, pad_token="<pad>")

    def run(self, texts: list[Any]) -> tuple[np.ndarray, np.ndarray]:
        """Renvoie (première sortie du modèle, masque d'attention)."""
        encoded = self.tokenizer.encode_batch(texts)
        ids = np.array([e.ids for e in encoded], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        output = self.session.run(None, {k: v for k, v in feeds.items() if k in self.inputs})[0]
        return output, mask


class OnnxEmbedder:
    """Bi-encoder E5 : moyenne des tokens (mean pooling), puis normalisation L2."""

    def __init__(self, models_dir: str, query_prefix: str, passage_prefix: str, batch_size: int = 32) -> None:
        self.model = _OnnxModel(Path(models_dir) / "embedder", MAX_TOKENS)
        self.query_prefix = query_prefix
        self.passage_prefix = passage_prefix
        self.batch_size = batch_size
        self.max_seq_length = MAX_TOKENS
        self.dim = len(self.encode_query("dimension"))

    def _encode(self, texts: list[str]) -> np.ndarray:
        hidden, mask = self.model.run(texts)
        weights = mask[:, :, None].astype(np.float32)
        pooled = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
        return pooled / np.linalg.norm(pooled, axis=1, keepdims=True)

    def token_len(self, text: str) -> int:
        self.model.tokenizer.no_truncation()
        try:
            return len(self.model.tokenizer.encode(text, add_special_tokens=False).ids)
        finally:
            self.model.tokenizer.enable_truncation(MAX_TOKENS)

    def encode_passages(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = [self.passage_prefix + t for t in texts[i : i + self.batch_size]]
            out.extend(self._encode(batch).tolist())
        return out

    def encode_query(self, query: str) -> list[float]:
        return self._encode([self.query_prefix + query])[0].tolist()


class OnnxCrossEncoder:
    """Cross-Encoder : un logit par paire (question, passage), ramené dans [0, 1] par une sigmoïde."""

    def __init__(self, models_dir: str, max_length: int) -> None:
        self.model = _OnnxModel(Path(models_dir) / "reranker", max_length)

    def predict(self, pairs: list[tuple[str, str]], **_: Any) -> np.ndarray:
        logits, _mask = self.model.run(list(pairs))
        return 1.0 / (1.0 + np.exp(-logits.reshape(len(pairs))))
