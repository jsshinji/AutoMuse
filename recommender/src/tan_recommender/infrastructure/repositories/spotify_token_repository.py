from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from tan_recommender.infrastructure.db import get_engine


logger = logging.getLogger(__name__)
_memory_tokens: dict[str, "SpotifyTokenSnapshot"] = {}


@dataclass
class SpotifyTokenSnapshot:
    driver_id: str
    access_token: str
    token_type: str
    scope: str | None
    expires_at: datetime | None
    refresh_token: str | None = None

    @property
    def expires_in(self) -> int | None:
        if self.expires_at is None:
            return None
        return max(0, int((self.expires_at - datetime.now(timezone.utc)).total_seconds()))

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= (
            datetime.now(timezone.utc) + timedelta(seconds=30)
        )


def _expires_at_from_response(token_response: dict[str, Any]) -> datetime | None:
    expires_in = token_response.get("expires_in")
    if isinstance(expires_in, int):
        return datetime.now(timezone.utc) + timedelta(seconds=expires_in)
    return None


class SpotifyTokenRepository:
    async def save_token_response(
        self,
        *,
        driver_id: str,
        token_response: dict[str, Any],
    ) -> SpotifyTokenSnapshot:
        previous = await self.get_snapshot(driver_id)
        refresh_token = token_response.get("refresh_token")
        if not isinstance(refresh_token, str) and previous is not None:
            refresh_token = previous.refresh_token

        snapshot = SpotifyTokenSnapshot(
            driver_id=driver_id,
            access_token=str(token_response["access_token"]),
            token_type=str(token_response.get("token_type") or "Bearer"),
            scope=str(token_response.get("scope")) if token_response.get("scope") else None,
            expires_at=_expires_at_from_response(token_response),
            refresh_token=refresh_token if isinstance(refresh_token, str) else None,
        )
        await self.save_snapshot(snapshot)
        return snapshot

    async def save_snapshot(self, snapshot: SpotifyTokenSnapshot) -> None:
        sql = text(
            """
            INSERT INTO music_spotify_token (
                driver_id,
                access_token,
                token_type,
                scope,
                expires_at,
                refresh_token,
                updated_at
            )
            VALUES (
                :driver_id,
                :access_token,
                :token_type,
                :scope,
                :expires_at,
                :refresh_token,
                NOW()
            )
            ON CONFLICT (driver_id) DO UPDATE SET
                access_token = EXCLUDED.access_token,
                token_type = EXCLUDED.token_type,
                scope = EXCLUDED.scope,
                expires_at = EXCLUDED.expires_at,
                refresh_token = COALESCE(EXCLUDED.refresh_token, music_spotify_token.refresh_token),
                updated_at = NOW()
            """
        )
        try:
            async with get_engine().begin() as conn:
                await conn.execute(
                    sql,
                    {
                        "driver_id": snapshot.driver_id,
                        "access_token": snapshot.access_token,
                        "token_type": snapshot.token_type,
                        "scope": snapshot.scope,
                        "expires_at": snapshot.expires_at,
                        "refresh_token": snapshot.refresh_token,
                    },
                )
        except SQLAlchemyError as exc:
            # Fallback mode for deployments that do not provision recommender token tables.
            _memory_tokens[snapshot.driver_id] = snapshot
            logger.warning(
                "saved Spotify token in memory for driver=%s due to database error: %s",
                snapshot.driver_id,
                exc,
            )

    async def get_snapshot(self, driver_id: str) -> SpotifyTokenSnapshot | None:
        if not driver_id:
            return None

        sql = text(
            """
            SELECT driver_id, access_token, token_type, scope, expires_at, refresh_token
            FROM music_spotify_token
            WHERE driver_id = :driver_id
            LIMIT 1
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"driver_id": driver_id})
                row = result.first()
        except SQLAlchemyError as exc:  # pragma: no cover - best effort storage
            logger.warning(
                "failed to load Spotify token for driver=%s due to database error: %s",
                driver_id,
                exc,
            )
            return _memory_tokens.get(driver_id)

        if row is None:
            return _memory_tokens.get(driver_id)
        expires_at = row.expires_at
        if isinstance(expires_at, datetime) and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return SpotifyTokenSnapshot(
            driver_id=str(row.driver_id),
            access_token=str(row.access_token),
            token_type=str(row.token_type or "Bearer"),
            scope=str(row.scope) if row.scope else None,
            expires_at=expires_at,
            refresh_token=str(row.refresh_token) if row.refresh_token else None,
        )

    async def get_access_token(self, driver_id: str) -> str | None:
        snapshot = await self.get_snapshot(driver_id)
        if snapshot is None or snapshot.is_expired:
            return None
        return snapshot.access_token
