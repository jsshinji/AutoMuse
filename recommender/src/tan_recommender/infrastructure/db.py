from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from tan_recommender.infrastructure.settings import get_settings


_engine: AsyncEngine | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        # hide_parameters keeps bind values (Spotify tokens, driver data) out of
        # exception text, which the repositories log on failure.
        _engine = create_async_engine(
            settings.database_url,
            pool_pre_ping=True,
            hide_parameters=True,
        )
    return _engine

