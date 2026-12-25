"""Orchestration RAG de l'API : retrieval (thread), génération LLM async, persistance async."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from app.core.database import AsyncSessionLocal
from app.models.chat import ChatMessageModel, ChatSessionModel
from app.schemas.chat import CitationDTO, QueryRequest, StreamChunkDTO

log = logging.getLogger("tenderscope.chat")
_background: set[asyncio.Task] = set()  # garde une référence aux tâches de fond


@dataclass
class ChatTrace:
    """Ce qui est mesuré pendant une requête, puis enregistré en base."""

    t0: float = field(default_factory=time.perf_counter)
    parts: list[str] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)
    citations: list[CitationDTO] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)
    ttft_ms: float | None = None
    final_ms: float | None = None  # figée à l'événement done

    @property
    def answer(self) -> str:
        return "".join(self.parts).strip()

    @property
    def latency_ms(self) -> float:
        if self.final_ms is not None:
            return self.final_ms
        return round((time.perf_counter() - self.t0) * 1000, 1)


def to_citations(hits: list[Any]) -> list[CitationDTO]:
    out = []
    for i, h in enumerate(hits, 1):
        score = next((s for s in (h.score_rerank, h.score_rrf, h.score_dense) if s is not None), 0.0)
        p = h.payload
        out.append(
            CitationDTO(
                rank=i,
                chunk_id=h.chunk_id,
                document_id=h.doc_id,
                score=round(float(score), 4),
                objet=str(p.get("objet", ""))[:200],
                acheteur=str(p.get("acheteur", "")),
                url=str(p.get("source_url", "")),
                content_snippet=h.text[:300],
                content=str(p.get("content") or h.text),
                section=str(p.get("section") or ""),
                departements=[str(d) for d in p.get("departement") or []],
                category=str(p.get("category") or ""),
                date_limite=str(p["date_limite"]) if p.get("date_limite") else None,
                score_rerank=None if h.score_rerank is None else round(float(h.score_rerank), 4),
                score_cosine=None if h.score_dense is None else round(float(h.score_dense), 4),
            )
        )
    return out


async def retrieve(engine: Any, req: QueryRequest):
    """Retrieval hybride. Calcul CPU (E5 + Cross-Encoder PyTorch) : exécuté dans un thread
    (asyncio.to_thread) pour ne jamais bloquer la boucle d'événements."""
    flt = req.filters.model_dump(exclude_none=True) if req.filters else None
    return await asyncio.to_thread(engine.retrieve, req.prompt, req.top_k, flt or None, req.mode)


async def run_chat(engine: Any, req: QueryRequest, trace: ChatTrace) -> AsyncIterator[StreamChunkDTO]:
    """Pipeline commun aux routes /stream et /sync : status → sources → tokens → done."""
    yield StreamChunkDTO(type="status", message="Recherche hybride : Qdrant (dense) + BM25, fusion RRF…")
    result = await retrieve(engine, req)
    trace.timings = result.timings
    trace.citations = to_citations(result.hits)
    if getattr(result, "degraded", False):
        yield StreamChunkDTO(
            type="status", message="Base vectorielle indisponible : recherche par mots exacts seule…"
        )
    yield StreamChunkDTO(type="status", message="Reranking Cross-Encoder terminé, génération en cours…")
    yield StreamChunkDTO(type="sources", citations=trace.citations)
    async for token in engine.astream_generate(req.prompt, result.hits, result.timings, trace.usage):
        if trace.ttft_ms is None:
            trace.ttft_ms = round((time.perf_counter() - trace.t0) * 1000, 1)
        trace.parts.append(token)
        yield StreamChunkDTO(type="token", content=token)
    trace.final_ms = trace.latency_ms
    yield StreamChunkDTO(
        type="done",
        session_id=req.session_id,
        total_latency_ms=trace.latency_ms,
        ttft_ms=trace.ttft_ms,
        timings_ms={k: round(v, 1) for k, v in trace.timings.items()},
        usage=trace.usage,
    )


async def persist(req: QueryRequest, trace: ChatTrace, model: str | None) -> None:
    """Enregistre la question, la réponse agrégée et les chunks cités (transaction async)."""
    try:
        async with AsyncSessionLocal() as db, db.begin():
            if await db.get(ChatSessionModel, req.session_id) is None:
                db.add(ChatSessionModel(id=req.session_id))
            db.add(ChatMessageModel(session_id=req.session_id, role="user", content=req.prompt))
            db.add(
                ChatMessageModel(
                    session_id=req.session_id,
                    role="assistant",
                    content=trace.answer,
                    latency_ms=trace.latency_ms,
                    ttft_ms=trace.ttft_ms,
                    tokens_in=trace.usage.get("prompt_tokens"),
                    tokens_out=trace.usage.get("completion_tokens"),
                    model=model,
                    citations_data=[c.model_dump() for c in trace.citations],
                )
            )
    except Exception as exc:  # noqa: BLE001  (la base ne doit jamais casser la réponse)
        log.warning("Persistance impossible : %s", exc)


def persist_in_background(req: QueryRequest, trace: ChatTrace, model: str | None) -> None:
    """Lance l'enregistrement sans retarder la réponse HTTP."""
    task = asyncio.create_task(persist(req, trace, model))
    _background.add(task)
    task.add_done_callback(_background.discard)
