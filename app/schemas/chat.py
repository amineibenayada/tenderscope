"""DTOs Pydantic v2 de l'API TenderScope (validation stricte, schéma OpenAPI 3.1)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class QueryFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    departement: str | None = Field(None, pattern=r"^(\d{2,3}|2A|2B)$", examples=["07"])
    category: Literal["SERVICES", "TRAVAUX", "FOURNITURES"] | None = None


class QueryRequest(BaseModel):
    """Requête utilisateur validée."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    prompt: str = Field(
        ...,
        min_length=3,
        max_length=2000,
        description="Question en langage naturel",
        examples=["À quoi correspond la référence 27SRP03 et quelle est sa date limite ?"],
    )
    session_id: str = Field(
        default_factory=lambda: str(uuid4()),
        min_length=1,
        max_length=64,
        description="Identifiant de session (UUID généré si absent)",
    )
    top_k: int = Field(5, ge=1, le=20, description="Nombre de passages injectés dans le contexte")
    mode: Literal["dense", "hybrid", "hybrid_rerank"] = "hybrid_rerank"
    filters: QueryFilters | None = None

    @field_validator("prompt")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Le prompt ne peut pas être vide.")
        return v


class CitationDTO(BaseModel):
    """Passage d'avis BOAMP cité dans la réponse."""

    model_config = ConfigDict(frozen=True)

    rank: int = Field(..., ge=1)
    chunk_id: str
    document_id: str = Field(..., description="Identifiant de l'avis BOAMP")
    score: float = Field(..., description="Score Cross-Encoder (ou RRF / cosinus selon le mode)")
    objet: str
    acheteur: str
    url: str
    content_snippet: str = Field(..., max_length=500)
    # --- Séance 5 : contenu du Source Drawer ---
    content: str = Field("", description="Texte intégral du chunk indexé dans Qdrant")
    section: str = ""
    departements: list[str] = Field(default_factory=list)
    category: str = ""
    date_limite: str | None = None
    score_rerank: float | None = Field(None, description="Score Cross-Encoder (sigmoïde, 0 à 1)")
    score_cosine: float | None = Field(None, description="Similarité cosinus question / chunk (E5)")


class StreamChunkDTO(BaseModel):
    """Paquet JSON envoyé à chaque pulsation SSE."""

    type: Literal["status", "sources", "token", "done", "error"]
    message: str | None = None
    content: str | None = None
    citations: list[CitationDTO] | None = None
    session_id: str | None = None
    total_latency_ms: float | None = None
    ttft_ms: float | None = None
    timings_ms: dict[str, float] | None = None
    usage: dict[str, int] | None = None


class QueryResponse(BaseModel):
    session_id: str
    query: str
    response: str
    citations: list[CitationDTO] = Field(default_factory=list)
    latency_ms: float
    timings_ms: dict[str, float] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class HistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    role: str
    content: str
    latency_ms: float | None = None
    ttft_ms: float | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    model: str | None = None
    citations_data: Any = None
    created_at: datetime


class HistoryResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[HistoryItem]


class HealthCheckResponse(BaseModel):
    status: Literal["healthy", "degraded"]
    version: str = "0.4.0"
    services: dict[str, bool]
    collection_points: int | None = None
    llm: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Percentiles(BaseModel):
    p50: float | None = None
    p95: float | None = None

    @classmethod
    def of(cls, values: list[float]) -> Percentiles:
        if not values:
            return cls()
        s = sorted(values)
        return cls(p50=s[round(0.5 * (len(s) - 1))], p95=s[round(0.95 * (len(s) - 1))])


class MetricsResponse(BaseModel):
    answers: int
    latency_ms: Percentiles
    ttft_ms: Percentiles
    tokens_out_total: int


class ErrorResponse(BaseModel):
    error: str
    detail: Any = None
