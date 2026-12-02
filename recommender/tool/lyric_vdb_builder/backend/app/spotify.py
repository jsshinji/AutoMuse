from __future__ import annotations

import base64
import hashlib
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException

from .config import Settings

SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_API_BASE = "https://api.spotify.com/v1"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def build_pkce_pair() -> tuple[str, str]:
    verifier = _b64url(secrets.token_bytes(48))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def build_authorize_url(settings: Settings, state: str, code_challenge: str) -> str:
    query = urlencode(
        {
            "client_id": settings.spotify_client_id,
            "response_type": "code",
            "redirect_uri": settings.spotify_redirect_uri,
            "scope": settings.spotify_scopes,
            "state": state,
            "code_challenge_method": "S256",
            "code_challenge": code_challenge,
        }
    )
    return f"{SPOTIFY_AUTH_URL}?{query}"


async def exchange_code_for_token(
    settings: Settings, *, code: str, code_verifier: str
) -> dict[str, Any]:
    payload: dict[str, str] = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.spotify_redirect_uri,
        "client_id": settings.spotify_client_id,
        "code_verifier": code_verifier,
    }
    if settings.spotify_client_secret:
        payload["client_secret"] = settings.spotify_client_secret

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(SPOTIFY_TOKEN_URL, data=payload)
    if response.status_code >= 400:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Spotify token exchange failed",
                "spotify_status": response.status_code,
                "spotify_body": response.json() if response.content else {},
            },
        )
    token = response.json()
    token["expires_at"] = int(time.time()) + int(token.get("expires_in", 3600)) - 30
    return token


async def refresh_access_token(settings: Settings, refresh_token: str) -> dict[str, Any]:
    payload: dict[str, str] = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": settings.spotify_client_id,
    }
    if settings.spotify_client_secret:
        payload["client_secret"] = settings.spotify_client_secret

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(SPOTIFY_TOKEN_URL, data=payload)
    if response.status_code >= 400:
        raise HTTPException(
            status_code=401,
            detail={
                "message": "Spotify token refresh failed",
                "spotify_status": response.status_code,
                "spotify_body": response.json() if response.content else {},
            },
        )
    token = response.json()
    token["expires_at"] = int(time.time()) + int(token.get("expires_in", 3600)) - 30
    if "refresh_token" not in token:
        token["refresh_token"] = refresh_token
    return token


async def spotify_get(path: str, access_token: str, *, params: dict[str, Any] | None = None) -> Any:
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(f"{SPOTIFY_API_BASE}{path}", headers=headers, params=params)
    if response.status_code >= 400:
        raise HTTPException(
            status_code=response.status_code,
            detail={
                "message": "Spotify API request failed",
                "spotify_status": response.status_code,
                "spotify_body": response.json() if response.content else {},
            },
        )
    return response.json()
