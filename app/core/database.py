"""Connexion asynchrone PostgreSQL : SQLAlchemy 2.0 + asyncpg (pool de connexions)."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_api_settings

_url = get_api_settings().async_database_url
_pool = {} if _url.startswith("sqlite") else {"pool_size": 10, "max_overflow": 20}
engine = create_async_engine(_url, pool_pre_ping=True, **_pool)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def init_db() -> None:
    """Crée les tables au démarrage (en production : migrations Alembic)."""
    from app.models import chat  # noqa: F401  (enregistre les modèles)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if conn.dialect.name == "postgresql":  # colonnes ajoutées après la 1re version de la table
            for col, typ in (("ttft_ms", "DOUBLE PRECISION"), ("model", "VARCHAR(80)")):
                await conn.exec_driver_sql(f"ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS {col} {typ}")


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Dépendance FastAPI : une session par requête, rendue au pool à la fin."""
    async with AsyncSessionLocal() as session:
        yield session
