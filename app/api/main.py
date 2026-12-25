"""API TenderScope — Séance 4 : FastAPI async, Pydantic v2, streaming SSE, PostgreSQL async.

Lancement :  python -m uvicorn app.api.main:app --port 8000
Swagger   :  http://localhost:8000/docs

Architecture :
  app/core/      configuration (pydantic-settings) et base de données (SQLAlchemy 2.0 + asyncpg)
  app/schemas/   DTOs Pydantic v2 (QueryRequest, StreamChunkDTO, CitationDTO…)
  app/models/    modèles relationnels (chat_sessions, chat_messages)
  app/services/  moteur RAG hybride (S3), client LLM async (httpx), orchestration du chat
  app/api/       application, routes et gestion globale des erreurs
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_exception_handlers
from app.api.routes import router
from app.core.config import get_api_settings
from app.core.database import engine as db_engine
from app.core.database import init_db
from app.services.rag_engine import HybridRAGEngine

log = logging.getLogger("tenderscope.api")
ENGINE_FACTORY = HybridRAGEngine  # remplacé par un faux moteur dans les tests


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Démarrage : modèles (E5, BM25, Cross-Encoder) chargés UNE fois, hors de la boucle d'événements.
    app.state.engine = await asyncio.to_thread(ENGINE_FACTORY)
    try:
        await init_db()
    except Exception as exc:  # noqa: BLE001  (l'API reste utilisable sans base, /health le signale)
        log.warning("PostgreSQL indisponible : %s", exc)
    yield
    # Arrêt : fermeture propre du pool de connexions.
    await db_engine.dispose()


def create_app() -> FastAPI:
    settings = get_api_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=(
            "Copilote RAG hybride des marchés publics BOAMP — Séance 4.\n\n"
            "Recherche dense (Qdrant) + BM25, fusion RRF, reranking Cross-Encoder, "
            "génération Gemini en streaming SSE, historique PostgreSQL."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    register_exception_handlers(app)
    app.include_router(router)
    return app


app = create_app()
