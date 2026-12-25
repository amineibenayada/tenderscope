"""Gestion globale des erreurs : JSON normalisé, jamais de stack trace renvoyée au client."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.chat import ErrorResponse
from app.services.llm_client import LLMError

log = logging.getLogger("tenderscope.api")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"champ": ".".join(map(str, e["loc"][1:])), "message": e["msg"]} for e in exc.errors()]
        body = ErrorResponse(error="Requête invalide", detail=errors)
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        body = ErrorResponse(error=str(exc.detail))
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(LLMError)
    async def llm_handler(_: Request, exc: LLMError) -> JSONResponse:
        log.warning("LLM : %s", exc)
        body = ErrorResponse(error="Service de génération indisponible", detail=str(exc)[:200])
        return JSONResponse(status_code=503, content=body.model_dump())

    @app.exception_handler(Exception)
    async def internal_handler(_: Request, exc: Exception) -> JSONResponse:
        log.exception("Erreur interne : %s", exc)
        body = ErrorResponse(error="Erreur interne du serveur")
        return JSONResponse(status_code=500, content=body.model_dump())
