from __future__ import annotations

import base64
import logging
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

import httpx

from tan_recommender.infrastructure.repositories.spotify_token_repository import (
    SpotifyTokenRepository,
    SpotifyTokenSnapshot,
)
from tan_recommender.infrastructure.settings import get_settings
from tan_recommender.schemas.spotify_auth_models import SpotifyPlayerTokenResponse


logger = logging.getLogger(__name__)

# Hosts a post-login redirect may always target, besides the host of
# SPOTIFY_REDIRECT_URI (the address this service is reached at).
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


class SpotifyOAuthConfigError(RuntimeError):
    pass


class InvalidReturnUrlError(ValueError):
    pass


def validate_return_url(return_url: str | None, *, redirect_uri: str) -> str | None:
    """Accept only http(s) URLs on loopback or on this service's own host.

    The callback redirects the browser to ``return_url``; an unchecked value
    would turn the login flow into an open redirect.
    """

    if return_url is None or not return_url.strip():
        return None
    parts = urlsplit(return_url.strip())
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        raise InvalidReturnUrlError("return_url must be an absolute http(s) URL")
    allowed = set(_LOOPBACK_HOSTS)
    own_host = (urlsplit(redirect_uri).hostname or "").lower()
    if own_host:
        allowed.add(own_host)
    if host not in allowed:
        raise InvalidReturnUrlError(f"return_url host is not allowed: {host}")
    return return_url.strip()


@dataclass
class OAuthState:
    driver_id: str
    return_url: str | None
    created_at: float = 0.0


class InMemoryOAuthStateStore:
    """One-shot OAuth states, dropped after ``ttl_seconds``.

    Size is capped so that repeated /login calls cannot grow memory without
    bound; the oldest pending states are evicted first.
    """

    def __init__(
        self,
        *,
        ttl_seconds: float = 600.0,
        max_entries: int = 1000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._states: dict[str, OAuthState] = {}
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._clock = clock

    def _purge_expired(self, now: float) -> None:
        expired = [
            key
            for key, value in self._states.items()
            if now - value.created_at > self._ttl_seconds
        ]
        for key in expired:
            del self._states[key]

    def create(self, *, driver_id: str, return_url: str | None) -> str:
        now = self._clock()
        self._purge_expired(now)
        while len(self._states) >= self._max_entries:
            # dicts keep insertion order, so the first key is the oldest state.
            del self._states[next(iter(self._states))]
        state = secrets.token_urlsafe(24)
        self._states[state] = OAuthState(
            driver_id=driver_id,
            return_url=return_url,
            created_at=now,
        )
        return state

    def consume(self, state: str | None) -> OAuthState | None:
        if not state:
            return None
        oauth_state = self._states.pop(state, None)
        if oauth_state is None:
            return None
        if self._clock() - oauth_state.created_at > self._ttl_seconds:
            return None
        return oauth_state


oauth_state_store = InMemoryOAuthStateStore()


class SpotifyOAuthService:
    def __init__(self) -> None:
        self._settings = get_settings()
        self._tokens = SpotifyTokenRepository()

    def _ensure_configured(self) -> None:
        if not self._settings.spotify_client_id or not self._settings.spotify_client_secret:
            raise SpotifyOAuthConfigError("SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET are required")

    def _authorization_header(self) -> str:
        auth_pair = f"{self._settings.spotify_client_id}:{self._settings.spotify_client_secret}"
        basic_auth = base64.b64encode(auth_pair.encode("utf-8")).decode("ascii")
        return f"Basic {basic_auth}"

    def build_authorization_url(
        self,
        *,
        driver_id: str,
        return_url: str | None,
    ) -> str:
        return_url = validate_return_url(
            return_url,
            redirect_uri=self._settings.spotify_redirect_uri,
        )
        self._ensure_configured()
        state = oauth_state_store.create(driver_id=driver_id, return_url=return_url)
        params = {
            "client_id": self._settings.spotify_client_id,
            "response_type": "code",
            "redirect_uri": self._settings.spotify_redirect_uri,
            "scope": self._settings.spotify_scope,
            "state": state,
            "show_dialog": "true",
        }
        return f"{self._settings.spotify_accounts_base_url}/authorize?{urlencode(params)}"

    async def exchange_code(
        self,
        *,
        code: str,
        oauth_state: OAuthState,
    ) -> SpotifyTokenSnapshot:
        self._ensure_configured()
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.post(
                f"{self._settings.spotify_accounts_base_url}/api/token",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self._settings.spotify_redirect_uri,
                },
                headers={
                    "Authorization": self._authorization_header(),
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
            response.raise_for_status()
        return await self._tokens.save_token_response(
            driver_id=oauth_state.driver_id,
            token_response=response.json(),
        )

    async def refresh_if_needed(self, driver_id: str) -> SpotifyTokenSnapshot | None:
        snapshot = await self._tokens.get_snapshot(driver_id)
        if snapshot is None:
            return None
        if not snapshot.is_expired:
            return snapshot
        if not snapshot.refresh_token:
            return None

        # A failed refresh means "no OAuth token right now": callers fall back
        # to SPOTIFY_TOKEN or report unavailable instead of failing with 500.
        try:
            self._ensure_configured()
            async with httpx.AsyncClient(timeout=8.0) as client:
                response = await client.post(
                    f"{self._settings.spotify_accounts_base_url}/api/token",
                    data={
                        "grant_type": "refresh_token",
                        "refresh_token": snapshot.refresh_token,
                    },
                    headers={
                        "Authorization": self._authorization_header(),
                        "Content-Type": "application/x-www-form-urlencoded",
                    },
                )
                response.raise_for_status()
            token_response = response.json()
        except SpotifyOAuthConfigError as exc:
            logger.warning("spotify token refresh skipped driver_id=%s: %s", driver_id, exc)
            return None
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "spotify token refresh failed driver_id=%s status=%s",
                driver_id,
                exc.response.status_code,
            )
            return None
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning(
                "spotify token refresh failed driver_id=%s error=%s",
                driver_id,
                type(exc).__name__,
            )
            return None
        return await self._tokens.save_token_response(
            driver_id=driver_id,
            token_response=token_response,
        )

    async def get_player_token(self, driver_id: str) -> SpotifyPlayerTokenResponse:
        snapshot = await self.refresh_if_needed(driver_id)
        if snapshot is not None and not snapshot.is_expired:
            return SpotifyPlayerTokenResponse(
                available=True,
                access_token=snapshot.access_token,
                token_type=snapshot.token_type,
                scope=snapshot.scope,
                expires_in=snapshot.expires_in,
                source="oauth",
            )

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
