from __future__ import annotations

import asyncio
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any
import secrets

import httpx
from fastapi.concurrency import run_in_threadpool
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .config import get_settings
from .db_store import MAX_PLAYLISTS_FOR_DB, SpotifyDbStore
from backend.scripts.build_lyrics_chunks import build_lyrics_chunks_in_db
from backend.scripts.sync_chroma_embeddings import preview_chroma, sync_embeddings
from .spotify import (
    build_authorize_url,
    build_pkce_pair,
    exchange_code_for_token,
    refresh_access_token,
    spotify_get,
)

settings = get_settings()
db_store = SpotifyDbStore(settings)
app = FastAPI(title=settings.app_name)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    same_site="lax",
    https_only=False,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
STATIC_DIR = ROOT_DIR / "frontend"

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _session_token(request: Request) -> dict[str, Any] | None:
    token = request.session.get("spotify_token")
    return token if isinstance(token, dict) else None


def _has_spotify_config() -> bool:
    return bool(settings.spotify_client_id and settings.spotify_redirect_uri)


def _normalize_song_query_value(value: Any) -> str:
    return str(value or "").strip()


LRCLIB_BASE_URL = "https://lrclib.net"
# 429 comes from LRCLIB's network edge and 503 (ServerOverloaded) from the API;
# both carry Retry-After, which the docs require clients to honor.
LRCLIB_RETRY_STATUSES = {429, 500, 502, 503, 504}
LRCLIB_MAX_ATTEMPTS = 4
LRCLIB_MAX_RETRY_WAIT_SECONDS = 30.0
# The docs ask batch clients to send requests sequentially, 200-500 ms apart.
LRCLIB_REQUEST_INTERVAL_SECONDS = 0.3


def _lrclib_headers() -> dict[str, str]:
    headers = {"User-Agent": settings.lrclib_user_agent, "Accept": "application/json"}
    if settings.lrclib_app_id:
        headers["Lrclib-App-Id"] = settings.lrclib_app_id
    return headers


def _lrclib_retry_wait(response: httpx.Response | None, attempt: int) -> float:
    retry_after = response.headers.get("Retry-After") if response is not None else None
    try:
        wait = float(retry_after) if retry_after is not None else 0.0
    except ValueError:
        wait = 0.0
    if wait <= 0:
        wait = float(2 ** (attempt - 1))
    return min(wait, LRCLIB_MAX_RETRY_WAIT_SECONDS)


def _lrclib_error_body(response: httpx.Response) -> Any:
    # Edge-level errors (e.g. 429) are not guaranteed to be JSON.
    if "application/json" in response.headers.get("Content-Type", ""):
        try:
            return response.json()
        except ValueError:
            pass
    return response.text


async def _lrclib_get(client: httpx.AsyncClient, path: str, params: dict[str, str]) -> Any:
    response: httpx.Response | None = None
    transport_error: httpx.TransportError | None = None
    for attempt in range(1, LRCLIB_MAX_ATTEMPTS + 1):
        try:
            response = await client.get(path, params=params)
            transport_error = None
        except httpx.TransportError as exc:
            response, transport_error = None, exc
        else:
            if response.status_code < 400:
                return response.json()
            if response.status_code not in LRCLIB_RETRY_STATUSES:
                break
        if attempt < LRCLIB_MAX_ATTEMPTS:
            await asyncio.sleep(_lrclib_retry_wait(response, attempt))

    detail: dict[str, Any] = {"message": "LRCLIB search failed", "attempts": attempt}
    if response is not None:
        detail["lrclib_status"] = response.status_code
        detail["lrclib_body"] = _lrclib_error_body(response)
    else:
        detail["lrclib_error"] = f"{type(transport_error).__name__}: {transport_error}"
    raise HTTPException(status_code=502, detail=detail)


async def _search_lrclib_for_songs(
    songs: list[dict[str, Any]], *, limit: int = 5
) -> list[dict[str, Any]]:
    safe_limit = min(max(limit, 1), 50)
    targets = songs[:safe_limit]
    results: list[dict[str, Any]] = []
    if not targets:
        return results

    async with httpx.AsyncClient(
        base_url=LRCLIB_BASE_URL, timeout=20.0, headers=_lrclib_headers()
    ) as client:
        for index, song in enumerate(targets):
            if index:
                await asyncio.sleep(LRCLIB_REQUEST_INTERVAL_SECONDS)
            track_name = _normalize_song_query_value(song.get("track_name") or song.get("title"))
            artist_name = _normalize_song_query_value(song.get("primary_artist_text"))
            album_name = _normalize_song_query_value(song.get("album_name"))
            params = {"track_name": track_name}
            if artist_name:
                params["artist_name"] = artist_name
            if album_name:
                params["album_name"] = album_name

            response_json = await _lrclib_get(client, "/api/search", params)

            results.append(
                {
                    "song": {
                        "song_id": song.get("song_id"),
                        "title": song.get("title"),
                        "primary_artist_text": song.get("primary_artist_text"),
                        "album_name": song.get("album_name"),
                        "spotify_track_id": song.get("spotify_track_id"),
                    },
                    "request_params": params,
                    "response": response_json,
                }
            )
    return results


async def _ensure_access_token(request: Request) -> str:
    token = _session_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Spotify is not authorized.")

    expires_at = int(token.get("expires_at", 0))
    now = int(time.time())
    if expires_at > now and token.get("access_token"):
        return token["access_token"]

    refresh_token = token.get("refresh_token")
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Spotify token expired and no refresh token.")

    refreshed = await refresh_access_token(settings, refresh_token)
    request.session["spotify_token"] = refreshed
    return refreshed["access_token"]


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/db")
async def db_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "db.html")


@app.get("/vector-db")
async def vector_db_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "vector_db.html")


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/auth/spotify/status")
async def spotify_status(request: Request) -> dict[str, Any]:
    token = _session_token(request)
    return {
        "configured": _has_spotify_config(),
        "authorized": bool(token and token.get("access_token")),
        "expires_at": token.get("expires_at") if token else None,
        "scope": token.get("scope") if token else None,
    }


@app.get("/auth/spotify/login")
async def spotify_login(request: Request) -> RedirectResponse:
    if not _has_spotify_config():
        raise HTTPException(status_code=500, detail="Missing Spotify client config in .env.")
    state = secrets.token_urlsafe(24)
    verifier, challenge = build_pkce_pair()
    request.session["spotify_oauth_state"] = state
    request.session["spotify_pkce_verifier"] = verifier
    authorize_url = build_authorize_url(settings, state=state, code_challenge=challenge)
    return RedirectResponse(authorize_url, status_code=302)


@app.get("/auth/spotify/callback")
async def spotify_callback(request: Request, code: str | None = None, state: str | None = None):
    if not code:
        raise HTTPException(status_code=400, detail="Missing code from Spotify callback.")
    expected_state = request.session.get("spotify_oauth_state")
    verifier = request.session.get("spotify_pkce_verifier")
    if not expected_state or not verifier:
        raise HTTPException(status_code=400, detail="OAuth session not found. Please login again.")
    if state != expected_state:
        raise HTTPException(status_code=400, detail="OAuth state mismatch.")

    token = await exchange_code_for_token(settings, code=code, code_verifier=verifier)
    request.session.pop("spotify_oauth_state", None)
    request.session.pop("spotify_pkce_verifier", None)
    request.session["spotify_token"] = token
    return RedirectResponse(url="/", status_code=302)


@app.post("/auth/spotify/refresh")
async def spotify_refresh(request: Request) -> dict[str, Any]:
    token = _session_token(request)
    if not token or not token.get("refresh_token"):
        raise HTTPException(status_code=401, detail="No refresh token found.")
    refreshed = await refresh_access_token(settings, token["refresh_token"])
    request.session["spotify_token"] = refreshed
    return {
        "authorized": True,
        "expires_at": refreshed["expires_at"],
        "scope": refreshed.get("scope"),
    }


@app.get("/api/spotify/recently-played")
async def spotify_recently_played(request: Request) -> Any:
    access_token = await _ensure_access_token(request)
    return await spotify_get("/me/player/recently-played", access_token, params={"limit": 20})


@app.get("/api/spotify/saved-tracks")
async def spotify_saved_tracks(request: Request) -> Any:
    access_token = await _ensure_access_token(request)
    return await spotify_get("/me/tracks", access_token, params={"limit": 20})


@app.get("/api/spotify/me")
async def spotify_me(request: Request) -> Any:
    access_token = await _ensure_access_token(request)
    profile = await spotify_get("/me", access_token)
    token = _session_token(request) or {}
    scope_raw = token.get("scope")
    scopes = scope_raw.split(" ") if isinstance(scope_raw, str) and scope_raw else []
    return {
        "scope_raw": scope_raw,
        "scopes": scopes,
        "profile": profile,
    }


@app.get("/api/spotify/playlists")
async def spotify_playlists(request: Request) -> Any:
    access_token = await _ensure_access_token(request)
    return await spotify_get("/me/playlists", access_token, params={"limit": 50, "offset": 0})


@app.get("/api/spotify/top-tracks")
async def spotify_top_tracks(request: Request) -> Any:
    access_token = await _ensure_access_token(request)
    return await spotify_get("/me/top/tracks", access_token, params={"limit": 20, "time_range": "medium_term"})


async def _fetch_all_saved_tracks(access_token: str) -> list[dict[str, Any]]:
    saved_items: list[dict[str, Any]] = []
    offset = 0
    limit = 50
    guard = 0
    while guard < 200:
        page = await spotify_get("/me/tracks", access_token, params={"limit": limit, "offset": offset})
        page_items = list((page or {}).get("items") or [])
        saved_items.extend(page_items)
        if not page.get("next") or not page_items:
            break
        offset += limit
        guard += 1
    return saved_items


@app.get("/api/spotify/playlists/{playlist_id}/items")
async def spotify_playlist_items(
    request: Request,
    playlist_id: str,
    market: str = "JP",
    limit: int = 50,
    offset: int = 0,
) -> Any:
    access_token = await _ensure_access_token(request)
    safe_limit = min(max(limit, 1), 100)
    safe_offset = max(offset, 0)
    return await spotify_get(
        f"/playlists/{playlist_id}/items",
        access_token,
        params={"market": market, "limit": safe_limit, "offset": safe_offset},
    )


@app.post("/api/db/write-playlists")
async def db_write_playlists(request: Request) -> dict[str, Any]:
    access_token = await _ensure_access_token(request)
    playlists_payload = await spotify_get("/me/playlists", access_token, params={"limit": 50, "offset": 0})
    playlists = list((playlists_payload or {}).get("items") or [])[:MAX_PLAYLISTS_FOR_DB]

    playlist_items_map: dict[str, list[dict[str, Any]]] = {}
    for playlist in playlists:
        playlist_id = str(playlist.get("id") or "")
        if not playlist_id:
            continue

        items_for_playlist: list[dict[str, Any]] = []
        offset = 0
        limit = 50
        guard = 0
        while guard < 200:
            page = await spotify_get(
                f"/playlists/{playlist_id}/items",
                access_token,
                params={"market": "JP", "limit": limit, "offset": offset},
            )
            page_items = list((page or {}).get("items") or [])
            items_for_playlist.extend(page_items)
            if not page.get("next") or not page_items:
                break
            offset += limit
            guard += 1
        playlist_items_map[playlist_id] = items_for_playlist

    result = await run_in_threadpool(db_store.write_playlists_snapshot, playlists, playlist_items_map)
    return {
        "ok": True,
        "run_id": result.run_id,
        "playlists_requested": result.playlists_requested,
        "playlists_processed": result.playlists_processed,
        "items_processed": result.items_processed,
    }



@app.post("/api/db/write-saved-tracks")
async def db_write_saved_tracks(request: Request) -> dict[str, Any]:
    access_token = await _ensure_access_token(request)
    profile = await spotify_get("/me", access_token)
    saved_items = await _fetch_all_saved_tracks(access_token)
    result = await run_in_threadpool(db_store.write_saved_tracks_snapshot, profile, saved_items)
    return {
        "ok": True,
        "run_id": result.run_id,
        "saved_tracks_requested": result.saved_tracks_requested,
        "saved_tracks_processed": result.saved_tracks_processed,
    }


@app.get("/api/db/preview")
async def db_preview() -> dict[str, Any]:
    preview = await run_in_threadpool(db_store.preview)
    return {"ok": True, "preview": preview}


@app.get("/api/db/lyrics-chunks-preview")
async def db_lyrics_chunks_preview(limit: int = 25) -> dict[str, Any]:
    preview = await run_in_threadpool(db_store.preview_lyrics_chunks, limit)
    return {"ok": True, "preview": preview}


@app.get("/api/db/songs-without-lyrics")
async def db_songs_without_lyrics(limit: int = 50) -> dict[str, Any]:
    songs = await run_in_threadpool(db_store.list_songs_without_lyrics, limit)
    return {"ok": True, "songs": songs}


@app.post("/api/lrclib/search-missing-lyrics")
async def lrclib_search_missing_lyrics(request: Request) -> dict[str, Any]:
    body = await request.json()
    songs = list((body or {}).get("songs") or [])
    if not songs:
        return {"ok": True, "results": []}
    results = await _search_lrclib_for_songs(songs)
    return {"ok": True, "requested_count": min(len(songs), 5), "results": results}


@app.post("/api/db/write-lyrics")
async def db_write_lyrics(limit: int = 5) -> dict[str, Any]:
    safe_limit = min(max(limit, 1), 50)
    songs = await run_in_threadpool(db_store.list_songs_without_lyrics, safe_limit)
    if not songs:
        return {
            "ok": True,
            "requested_count": safe_limit,
            "songs_considered": 0,
            "lyrics_written": 0,
            "lyrics_skipped": 0,
            "results": [],
        }

    results = await _search_lrclib_for_songs(songs, limit=safe_limit)
    write_result = await run_in_threadpool(db_store.write_lyrics_from_lrclib_results, results)
    return {
        "ok": True,
        "requested_count": safe_limit,
        "songs_considered": write_result.songs_considered,
        "lyrics_written": write_result.lyrics_written,
        "lyrics_skipped": write_result.lyrics_skipped,
        "results": results,
    }


@app.post("/api/db/build-lyrics-chunks")
async def db_build_lyrics_chunks() -> dict[str, Any]:
    result = await run_in_threadpool(
        build_lyrics_chunks_in_db,
        settings.pg_dsn,
        batch_size=50,
        max_lyrics=500,
        target_chars=1200,
        max_chars=1600,
        force=False,
    )
    return {
        "ok": True,
        "processed_lyrics": result.processed_lyrics,
        "inserted_chunks": result.inserted_chunks,
        "force": result.force,
        "target_chars": result.target_chars,
        "max_chars": result.max_chars,
    }


@app.post("/api/vector-db/build-embeddings")
async def vector_db_build_embeddings(batch_size: int = 4, max_batches: int = 50) -> dict[str, Any]:
    safe_batch_size = min(max(batch_size, 1), 128)
    safe_max_batches = min(max(max_batches, 1), 100)
    result = await run_in_threadpool(
        sync_embeddings,
        batch_size=safe_batch_size,
        max_batches=safe_max_batches,
    )
    return {
        "ok": True,
        "batch_size": safe_batch_size,
        "max_batches": safe_max_batches,
        "result": asdict(result),
    }


@app.get("/api/vector-db/preview")
async def vector_db_preview(limit: int = 25) -> dict[str, Any]:
    result = await run_in_threadpool(preview_chroma, limit)
    return {"ok": True, "preview": asdict(result)}


@app.get("/api/vector-db/main-db-preview")
async def vector_db_main_db_preview(limit: int = 25) -> dict[str, Any]:
    preview = await run_in_threadpool(db_store.preview_embeddings, limit)
    return {"ok": True, "preview": preview}
