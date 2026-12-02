from __future__ import annotations

from app.adapters.spotify_client import SpotifyClient
from app.infra.settings import get_settings
from app.schemas.player_models import (
    SpotifyPlayerTokenResponse,
    SpotifyTrackResolveRequest,
    SpotifyTrackResolveResponse,
)


class SpotifyPlayerService:
    def __init__(self) -> None:
        self._settings = get_settings()
        self._spotify = SpotifyClient()

    async def resolve_track(
        self, payload: SpotifyTrackResolveRequest
    ) -> SpotifyTrackResolveResponse:
        tracks = await self._spotify.resolve_track(
            title=payload.title,
            artist=payload.artist,
            album=payload.album,
            market=payload.market,
            limit=payload.limit,
        )
        selected = tracks[0] if tracks else None
        if selected is None:
            return SpotifyTrackResolveResponse(
                result="not_found",
                query=payload,
                tracks=[],
                message="no matching Spotify track found",
            )

        return SpotifyTrackResolveResponse(
            result="mocked" if selected.source == "mock" else "matched",
            query=payload,
            selected=selected,
            tracks=tracks,
            message=(
                "using mock track metadata because no Spotify access token is configured"
                if selected.source == "mock"
                else "matched Spotify track"
            ),
        )

    def get_web_playback_token(self) -> SpotifyPlayerTokenResponse:
        """The local fallback when TAN_recommender has no token: SPOTIFY_TOKEN."""

        if self._settings.spotify_token:
            return SpotifyPlayerTokenResponse(
                available=True,
                access_token=self._settings.spotify_token,
                token_type="Bearer",
                scope=None,
                expires_in=None,
                source="static_env",
            )

        return SpotifyPlayerTokenResponse(available=False, source="none")
