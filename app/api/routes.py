"""Routes HTTP de l'API (contrat d'interface de la Séance 4)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.core.config import get_api_settings
from app.core.database import engine as db_engine
from app.core.database import get_db_session
from app.models.chat import ChatMessageModel
from app.schemas.chat import (
    ErrorResponse,
    HealthCheckResponse,
    HistoryItem,
    HistoryResponse,
    MetricsResponse,
    Percentiles,
    QueryRequest,
    QueryResponse,
    StreamChunkDTO,
)
from app.services.chat_service import ChatTrace, persist_in_background, run_chat
from app.services.llm_client import LLMError

log = logging.getLogger("tenderscope.api")
router = APIRouter()
ERRORS: dict[int | str, dict[str, Any]] = {
    422: {"model": ErrorResponse, "description": "Requête invalide (validation Pydantic v2)"},
    500: {"model": ErrorResponse, "description": "Erreur interne"},
}


def get_engine(request: Request) -> Any:
    """Dépendance : moteur RAG chargé une seule fois dans le lifespan."""
    return request.app.state.engine


@router.get("/health", response_model=HealthCheckResponse, tags=["Observabilité"])
async def health(engine: Any = Depends(get_engine)) -> HealthCheckResponse:  # noqa: B008
    """Disponibilité de l'API, de Qdrant, de PostgreSQL et du reranker."""
    points = None
    try:
        info = await asyncio.to_thread(engine.client.get_collection, engine.collection)
        points = info.points_count
    except Exception:  # noqa: BLE001
        pass
    db_ok = False
    try:
        async with db_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        pass
    services = {
        "qdrant": points is not None,
        "postgresql": db_ok,
        "reranker": getattr(engine, "reranker", None) is not None,
    }
    return HealthCheckResponse(
        status="healthy" if all(services.values()) else "degraded",
        version=get_api_settings().version,
        services=services,
        collection_points=points,
        llm=f"{engine.llm['provider']}:{engine.llm_model}",
    )


@router.get("/health/live", tags=["Observabilité"])
async def live() -> dict[str, str]:
    """Sonde de vie (Kubernetes liveness) : le processus répond, sans toucher aux dépendances."""
    return {"status": "alive"}


@router.get("/health/ready", response_model=HealthCheckResponse, tags=["Observabilité"])
async def ready(response: Response, state: HealthCheckResponse = Depends(health)) -> HealthCheckResponse:  # noqa: B008
    """Sonde de disponibilité (readiness) : 503 tant qu'une dépendance manque."""
    if state.status != "healthy":
        response.status_code = 503
    return state


@router.get("/api/v1/metrics", response_model=MetricsResponse, tags=["Observabilité"], responses=ERRORS)
async def metrics(db: AsyncSession = Depends(get_db_session)) -> MetricsResponse:  # noqa: B008
    """Performances mesurées sur les 500 dernières réponses enregistrées dans PostgreSQL."""
    rows = await db.execute(
        select(ChatMessageModel.latency_ms, ChatMessageModel.ttft_ms, ChatMessageModel.tokens_out)
        .where(ChatMessageModel.role == "assistant", ChatMessageModel.latency_ms.is_not(None))
        .order_by(ChatMessageModel.created_at.desc())
        .limit(500)
    )
    data = rows.all()
    return MetricsResponse(
        answers=len(data),
        latency_ms=Percentiles.of([r.latency_ms for r in data]),
        ttft_ms=Percentiles.of([r.ttft_ms for r in data if r.ttft_ms is not None]),
        tokens_out_total=sum(r.tokens_out or 0 for r in data),
    )


@router.post(
    "/api/v1/chat/stream",
    tags=["RAG"],
    responses=ERRORS | {200: {"content": {"text/event-stream": {}}, "description": "Flux SSE"}},
)
async def chat_stream(
    req: QueryRequest,
    request: Request,
    engine: Any = Depends(get_engine),  # noqa: B008
) -> EventSourceResponse:
    """Streaming Server-Sent Events : `status` → `sources` → `token`… → `done`.

    ```
    curl.exe -N -X POST http://localhost:8000/api/v1/chat/stream \\
         -H "Content-Type: application/json" -d "@docs/S4/requete.json"
    ```
    """
    trace = ChatTrace()

    async def event_generator():
        try:
            async for event in run_chat(engine, req, trace):
                if await request.is_disconnected():  # le client a annulé : on arrête de générer
                    break
                yield {"data": event.model_dump_json(exclude_none=True)}
        except Exception as exc:  # noqa: BLE001  (erreur signalée dans le flux, pas de coupure brutale)
            log.exception("Échec pendant le flux SSE")
            message = str(exc)[:200] if isinstance(exc, LLMError) else "Service de recherche indisponible."
            err = StreamChunkDTO(type="error", message=message)
            yield {"data": err.model_dump_json(exclude_none=True)}
        finally:
            if trace.parts:
                persist_in_background(req, trace, engine.llm_model)

    return EventSourceResponse(event_generator(), ping=15)


@router.post("/api/v1/chat/sync", response_model=QueryResponse, tags=["RAG"], responses=ERRORS)
async def chat_sync(req: QueryRequest, engine: Any = Depends(get_engine)) -> QueryResponse:  # noqa: B008
    """Réponse complète en JSON (clients sans streaming, évaluation batch)."""
    trace = ChatTrace()
    async for _ in run_chat(engine, req, trace):
        pass
    persist_in_background(req, trace, engine.llm_model)
    return QueryResponse(
        session_id=req.session_id,
        query=req.prompt,
        response=trace.answer,
        citations=trace.citations,
        latency_ms=trace.latency_ms,
        timings_ms={k: round(v, 1) for k, v in trace.timings.items()},
    )


@router.get("/api/v1/history", response_model=HistoryResponse, tags=["Historique"], responses=ERRORS)
async def history(
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session_id: str | None = Query(None, max_length=64),
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> HistoryResponse:
    """Historique paginé des messages enregistrés dans PostgreSQL."""
    query = select(ChatMessageModel)
    count = select(func.count()).select_from(ChatMessageModel)
    if session_id:
        query = query.where(ChatMessageModel.session_id == session_id)
        count = count.where(ChatMessageModel.session_id == session_id)
    total = (await db.execute(count)).scalar_one()
    rows = await db.execute(query.order_by(ChatMessageModel.created_at.desc()).limit(limit).offset(offset))
    items = [HistoryItem.model_validate(r) for r in rows.scalars()]
    return HistoryResponse(total=total, limit=limit, offset=offset, items=items)
