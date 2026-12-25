"""Tests unitaires du moteur hybride S3 (sans Qdrant, sans modèle, sans LLM)."""

from __future__ import annotations

import pytest

from app.services.rag_engine import BM25Index, Hit, HybridRAGEngine, _payload_matches, tokenize


def test_tokenize_accents_stopwords_plural():
    assert tokenize("Les lanternes de l'éclairage public") == ["lanterne", "eclairage", "public"]


def test_tokenize_keeps_codes():
    assert "27srp03" in tokenize("Référence 27SRP03")


def test_bm25_ranks_exact_term_first():
    docs = [
        "fourniture de lanternes pour l'éclairage public",
        "nettoyage des bureaux",
        "réhabilitation du pont de saint just 27SRP03",
        "travaux de voirie",
    ]
    index = BM25Index([tokenize(d) for d in docs])
    scores = index.scores(tokenize("27SRP03"))
    assert scores.argmax() == 2
    assert scores[[0, 1, 3]].sum() == 0


def test_bm25_unknown_term_gives_zero():
    index = BM25Index([tokenize("nettoyage des bureaux")])
    assert index.scores(tokenize("hélicoptère")).sum() == 0


def _hit(cid: str, **kw) -> Hit:
    return Hit(cid, cid.split("_")[0], "texte", {}, **kw)


def test_rrf_formula_and_order():
    dense = [_hit("A_c0", score_dense=0.9, rank_dense=1), _hit("B_c0", score_dense=0.8, rank_dense=2)]
    sparse = [_hit("B_c0", score_bm25=7.0, rank_bm25=1), _hit("C_c0", score_bm25=3.0, rank_bm25=2)]
    fused, timings = HybridRAGEngine.reciprocal_rank_fusion(dense, sparse, k=60)
    assert [h.chunk_id for h in fused] == ["B_c0", "A_c0", "C_c0"]
    assert fused[0].score_rrf == pytest.approx(1 / 62 + 1 / 61)
    assert fused[0].rank_dense == 2 and fused[0].rank_bm25 == 1
    assert "rrf" in timings


def test_payload_filter():
    p = {"departement": ["40"], "category": "SERVICES", "date_limite_ts": 100.0}
    assert _payload_matches(p, {"departement": "40", "category": "services"})
    assert not _payload_matches(p, {"departement": "75"})
    assert not _payload_matches(p, {"deadline_after_ts": 200.0})
    assert _payload_matches(p, None)
