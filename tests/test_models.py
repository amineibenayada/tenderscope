"""Embeddings et reranker : enveloppe PyTorch simulée, et inférence ONNX sur de vrais mini-modèles."""

from __future__ import annotations

import sys
from unittest.mock import MagicMock

import numpy as np
import pytest

from app.ingestion.config import Settings
from app.ingestion.embeddings import load_embedder
from app.services.reranker import load_reranker


@pytest.fixture
def sentence_transformers(monkeypatch) -> MagicMock:
    module = MagicMock()
    model = module.SentenceTransformer.return_value
    model.get_sentence_embedding_dimension.return_value = 384
    model.max_seq_length = 512
    model.encode.side_effect = lambda x, **_: np.zeros((len(x), 384) if isinstance(x, list) else 384)
    model.tokenizer.return_value = {"input_ids": [1, 2, 3]}
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    return module


def test_torch_backend_adds_e5_prefixes(sentence_transformers):
    embedder = load_embedder(Settings(inference_backend="torch"))
    embedder.encode_query("pont")
    model = sentence_transformers.SentenceTransformer.return_value
    assert model.encode.call_args.args[0] == "query: pont"
    assert len(embedder.encode_passages(["a", "b"])) == 2
    assert model.encode.call_args.args[0] == ["passage: a", "passage: b"]
    assert embedder.token_len("abc") == 3 and embedder.dim == 384


def test_torch_reranker_is_configured(sentence_transformers):
    load_reranker(Settings(inference_backend="torch"), "modele", 128)
    sentence_transformers.CrossEncoder.assert_called_once_with("modele", max_length=128, device="cpu")


@pytest.fixture
def onnx_dir(tmp_path):
    """Mini-modèles ONNX (quelques octets) : embedding = identifiant du token, logit = somme des tokens."""
    onnx = pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    from onnx import TensorProto, helper
    from tokenizers import Tokenizer, models, pre_tokenizers

    vocab = {"<pad>": 0, "query:": 1, "passage:": 2, "pont": 3, "eau": 4, "dimension": 5, "<unk>": 6}
    tokenizer = Tokenizer(models.WordLevel(vocab, unk_token="<unk>"))
    tokenizer.pre_tokenizer = pre_tokenizers.WhitespaceSplit()
    ids = helper.make_tensor_value_info("input_ids", TensorProto.INT64, ["b", "s"])
    mask = helper.make_tensor_value_info("attention_mask", TensorProto.INT64, ["b", "s"])

    table = helper.make_tensor("table", TensorProto.FLOAT, [7, 2], [9, 9, 1, 0, 1, 0, 0, 2, 0, 4, 1, 1, 1, 0])
    embed = helper.make_graph(
        [
            helper.make_node("Gather", ["table", "input_ids"], ["out"]),
            helper.make_node("Identity", ["attention_mask"], ["m"]),
        ],
        "embedder",
        [ids, mask],
        [helper.make_tensor_value_info("out", TensorProto.FLOAT, ["b", "s", 2])],
        [table],
    )
    axes = helper.make_tensor("axes", TensorProto.INT64, [1], [1])
    rerank = helper.make_graph(
        [
            helper.make_node("Cast", ["input_ids"], ["f"], to=TensorProto.FLOAT),
            helper.make_node("ReduceSum", ["f", "axes"], ["out"], keepdims=1),
        ],
        "reranker",
        [ids],
        [helper.make_tensor_value_info("out", TensorProto.FLOAT, ["b", 1])],
        [axes],
    )
    for name, graph in (("embedder", embed), ("reranker", rerank)):
        (tmp_path / name).mkdir()
        model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=8)
        onnx.save(model, str(tmp_path / name / "model.onnx"))
        tokenizer.save(str(tmp_path / name / "tokenizer.json"))
    return tmp_path


def test_onnx_embedder_mean_pools_and_normalizes(onnx_dir):
    embedder = load_embedder(Settings(inference_backend="onnx", models_dir=str(onnx_dir)))
    assert embedder.dim == 2
    # « query: pont » : moyenne de [1, 0] et [0, 2], puis norme 1
    assert embedder.encode_query("pont") == pytest.approx(np.array([0.5, 1.0]) / np.hypot(0.5, 1.0))
    # Le remplissage (pad = [9, 9]) ne doit pas influencer le vecteur d'un texte court.
    alone = embedder.encode_passages(["pont"])[0]
    padded = embedder.encode_passages(["pont", "pont eau eau eau"])[0]
    assert alone == pytest.approx(padded)
    assert embedder.token_len("pont eau") == 2


def test_onnx_cross_encoder_returns_ordered_probabilities(onnx_dir):
    reranker = load_reranker(Settings(inference_backend="onnx", models_dir=str(onnx_dir)), "x", 128)
    low, high = reranker.predict([("pont", "pont"), ("pont", "eau eau")])
    assert 0 < low < high <= 1
    assert low == pytest.approx(1 / (1 + np.exp(-6)))


def test_missing_onnx_model_gives_the_fix(tmp_path):
    pytest.importorskip("onnxruntime")
    with pytest.raises(FileNotFoundError, match="download_models"):
        load_embedder(Settings(inference_backend="onnx", models_dir=str(tmp_path)))


def test_reranker_threads_are_capped_and_configurable(monkeypatch):
    from app.services.onnx_models import reranker_threads

    monkeypatch.delenv("ONNX_THREADS", raising=False)
    monkeypatch.setattr("os.cpu_count", lambda: 14)
    assert reranker_threads() == 6
    monkeypatch.setenv("ONNX_THREADS", "2")
    assert reranker_threads() == 2
