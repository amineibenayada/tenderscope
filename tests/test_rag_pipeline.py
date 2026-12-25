"""Tests unitaires : DTOs Pydantic v2, formule RRF et pipeline hybride (vrai moteur, E/S simulées)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.chat import Percentiles, QueryRequest
from app.services import llm_client
from app.services.rag_engine import REFUSAL, Hit, HybridRAGEngine, llm_config

QUESTION = "À quoi correspond la référence 27SRP03 ?"


# --- DTOs ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("prompt", ["", "  ", "ab", "x" * 2001])
def test_prompt_out_of_bounds_is_rejected(prompt):
    with pytest.raises(ValidationError):
        QueryRequest(prompt=prompt)


@pytest.mark.parametrize("top_k", [1, 5, 20])
def test_top_k_accepts_bounds(top_k):
    assert QueryRequest(prompt="question valide", top_k=top_k).top_k == top_k


@pytest.mark.parametrize("top_k", [0, -1, 21])
def test_top_k_rejects_out_of_bounds(top_k):
    with pytest.raises(ValidationError):
        QueryRequest(prompt="question valide", top_k=top_k)


def test_unknown_fields_and_bad_filters_are_rejected():
    with pytest.raises(ValidationError):
        QueryRequest(prompt="question valide", temperature=2)
    with pytest.raises(ValidationError):
        QueryRequest(prompt="question valide", filters={"departement": "Paris"})


def test_percentiles():
    assert Percentiles.of([]).p50 is None
    assert Percentiles.of([float(i) for i in range(101)]).model_dump() == {"p50": 50.0, "p95": 95.0}


# --- Fusion RRF ---------------------------------------------------------------------------------
def test_rrf_matches_hand_computed_scores():
    def ranked(*ids):
        return [Hit(i, i, "", {}) for i in ids]

    fused, _ = HybridRAGEngine.reciprocal_rank_fusion(ranked("A", "B", "C"), ranked("C", "A"), k=60)
    assert [h.chunk_id for h in fused] == ["A", "C", "B"]
    assert [h.score_rrf for h in fused] == pytest.approx([1 / 61 + 1 / 62, 1 / 63 + 1 / 61, 1 / 62])


def test_rrf_top_n_and_empty_lists():
    hits = [Hit(str(i), str(i), "", {}) for i in range(30)]
    assert len(HybridRAGEngine.reciprocal_rank_fusion(hits, [], top_n=20)[0]) == 20
    assert HybridRAGEngine.reciprocal_rank_fusion([], [])[0] == []


# --- Pipeline -----------------------------------------------------------------------------------
def test_hybrid_finds_rare_code_that_dense_misses(rag):
    """Le cas de démonstration : un code sans sens sémantique, retrouvé par BM25 puis classé n° 1."""
    dense = rag.retrieve(QUESTION, mode="dense")
    assert "26-116311" not in [h.doc_id for h in dense.hits]

    hybrid = rag.retrieve(QUESTION, mode="hybrid_rerank")
    assert hybrid.hits[0].doc_id == "26-116311"
    assert hybrid.hits[0].score_rerank == pytest.approx(0.9)
    assert {"encode", "dense", "sparse", "rrf", "rerank", "retrieval_total"} <= hybrid.timings.keys()


def test_hybrid_mode_skips_the_reranker(rag, mock_cross_encoder):
    mock_cross_encoder.predict.reset_mock()
    rag.retrieve(QUESTION, mode="hybrid")
    mock_cross_encoder.predict.assert_not_called()


def test_filters_apply_to_both_search_paths(rag, mock_qdrant_client):
    mock_qdrant_client.search.return_value = []
    result = rag.retrieve(QUESTION, filters={"departement": "40"})
    assert result.hits == []  # l'avis 27SRP03 est dans le 07 : BM25 doit l'écarter aussi
    assert mock_qdrant_client.search.call_args_list[0].kwargs["query_filter"] is not None


def test_bm25_only_hits_get_a_cosine_score(rag, mock_qdrant_client):
    from tests.conftest import CORPUS, point

    mock_qdrant_client.search.side_effect = [[point(CORPUS[1], 0.84)], [point(CORPUS[0], 0.82)]]
    best = rag.retrieve(QUESTION).hits[0]
    assert best.score_dense == pytest.approx(0.82) and best.rank_dense is None


def test_qdrant_outage_falls_back_to_bm25(rag, mock_qdrant_client):
    mock_qdrant_client.search.side_effect = ConnectionError("Qdrant arrêté")
    result = rag.retrieve(QUESTION)
    assert result.degraded and result.hits[0].doc_id == "26-116311"


def test_prompt_contains_context_and_guardrails(rag):
    system, user = rag.build_messages(QUESTION, rag.retrieve(QUESTION).hits)
    assert "UNIQUEMENT" in system["content"] and "N'invente jamais" in system["content"]
    assert "Avis BOAMP 26-116311" in user["content"] and user["content"].endswith(QUESTION)


def test_bm25_index_is_reloaded_from_cache(rag, mock_qdrant_client):
    HybridRAGEngine()
    assert mock_qdrant_client.scroll.call_count == 1


def test_llm_config_reads_environment(monkeypatch):
    monkeypatch.setenv("LLM_MODEL_NAME", "modele-test")
    assert llm_config("ollama")["api_key"] == "ollama"
    assert llm_config("fournisseur-inconnu")["provider"] == "gemini"
    assert llm_config()["model"] == "modele-test"


def scripted_llm(monkeypatch, *replies):
    """LLM simulé : une réponse par appel, par petits morceaux ; une exception est levée."""
    calls = []

    async def fake_stream(llm, model, messages, timings=None, usage=None, max_tokens=1024):
        reply = replies[len(calls)]
        calls.append(messages)
        if isinstance(reply, Exception):
            raise reply
        for i in range(0, len(reply), 7):
            yield reply[i : i + 7]
        if usage is not None:
            usage.update(prompt_tokens=100)

    monkeypatch.setattr(llm_client, "astream_chat", fake_stream)
    return calls


async def generate(rag, question=QUESTION, usage=None):
    hits = rag.retrieve(question).hits
    return "".join([t async for t in rag.astream_generate(question, hits, {}, usage)])


async def test_wrong_refusal_is_retried_once_and_hidden(rag, monkeypatch):
    calls = scripted_llm(monkeypatch, REFUSAL, "Un pont [Avis 26-116311].")
    usage: dict[str, int] = {}
    assert await generate(rag, usage=usage) == "Un pont [Avis 26-116311]."
    assert len(calls) == 2 and usage["prompt_tokens"] == 200


async def test_second_refusal_is_respected(rag, monkeypatch):
    calls = scripted_llm(monkeypatch, REFUSAL, REFUSAL)
    assert await generate(rag) == REFUSAL and len(calls) == 2


async def test_refusal_is_kept_when_the_retry_fails(rag, monkeypatch):
    scripted_llm(monkeypatch, REFUSAL, llm_client.LLMError("quota"))
    assert await generate(rag) == REFUSAL


async def test_refusal_without_relevant_passage_is_not_retried(rag, monkeypatch):
    calls = scripted_llm(monkeypatch, REFUSAL)
    hits = rag.retrieve(QUESTION, mode="hybrid").hits  # aucun score Cross-Encoder
    assert "".join([t async for t in rag.astream_generate(QUESTION, hits)]) == REFUSAL and len(calls) == 1


async def test_answer_starting_like_a_refusal_is_complete(rag, monkeypatch):
    text = "Je ne trouve que deux lots [Avis 26-116311]."
    calls = scripted_llm(monkeypatch, text)
    assert await generate(rag) == text and len(calls) == 1
