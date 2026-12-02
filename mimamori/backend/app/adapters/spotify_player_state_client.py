from __future__ import annotations

from app.adapters.recommender_spotify_token_client import RecommenderSpotifyTokenClient
from app.adapters.spotify_client import SpotifyClient, SpotifyPlayerState


class SpotifyPlayerStateClient:
    """Read Spotify player state using the token owned by TAN_recommender."""

    def __init__(
        self,
        *,
        token_client: RecommenderSpotifyTokenClient | None = None,
        spotify: SpotifyClient | None = None,
    ) -> None:
        self._tokens = token_client or RecommenderSpotifyTokenClient()
        self._spotify = spotify or SpotifyClient()

    async def get_player_state(self) -> SpotifyPlayerState:
        access_token = await self._tokens.get_access_token()
        # Passing None deliberately preserves SpotifyClient's existing local
        # OAuth/static-token fallback when recommender is temporarily offline.
        return await self._spotify.get_player_state(access_token=access_token)
