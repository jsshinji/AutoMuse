from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from tan_recommender.infrastructure.adapters.spotify_client import SpotifyClient
from tan_recommender.infrastructure.repositories.interaction_repository import InteractionRepository
from tan_recommender.infrastructure.repositories.track_catalog_repository import TrackCatalogRepository
from tan_recommender.schemas.sync_models import SpotifySyncRequest, SpotifySyncResponse


logger = logging.getLogger(__name__)


EVENT_WEIGHTS = {
    "recent_play": 1.0,
    "saved": 5.0,
    "playlist_add": 3.0,
    "top_track": 4.0,
}


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _event_time_from_track(track: dict[str, Any], *keys: str) -> datetime:
    for key in keys:
        parsed = _parse_time(track.get(key))
        if parsed is not None:
            return parsed
    return _utc_now()


class SpotifyUserDataSyncService:
    def __init__(self) -> None:
        self._spotify = SpotifyClient()
        self._catalog = TrackCatalogRepository()
        self._interactions = InteractionRepository()

    def _event(
        self,
        *,
        driver_id: str,
        track: dict[str, Any],
        event_type: str,
        event_source: str = "spotify",
        event_at: datetime | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        track_id = str(track.get("track_id") or "").strip()
        if not track_id:
            return None

        event_at = event_at or _utc_now()
        metadata = metadata or {}
        stable_marker = (
            metadata.get("played_at")
            or metadata.get("saved_at")
            or metadata.get("playlist_added_at")
            or metadata.get("rank")
            or "snapshot"
        )
        event_key_parts = [
            event_source,
            driver_id,
            event_type,
            track_id,
            str(metadata.get("playlist_id") or ""),
            str(stable_marker),
        ]
        return {
            "event_key": ":".join(event_key_parts),
            "driver_id": driver_id,
            "track_id": track_id,
            "event_type": event_type,
            "event_weight": EVENT_WEIGHTS[event_type],
            "event_source": event_source,
            "event_at": event_at,
            "metadata": metadata,
        }

    async def sync(self, payload: SpotifySyncRequest) -> SpotifySyncResponse:
        tracks: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []

        try:
            if "recently_played" in payload.sources:
                recent_tracks = await self._spotify.get_recently_played_tracks(
                    payload.limit,
                    driver_id=payload.driver_id,
                )
                tracks.extend(recent_tracks)
                for track in recent_tracks:
                    event = self._event(
                        driver_id=payload.driver_id,
                        track=track,
                        event_type="recent_play",
                        event_at=_event_time_from_track(track, "played_at"),
                        metadata={"played_at": track.get("played_at")},
                    )
                    if event:
                        events.append(event)

            if "saved_tracks" in payload.sources:
                saved_tracks = await self._spotify.get_saved_tracks(
                    payload.limit,
                    driver_id=payload.driver_id,
                )
                tracks.extend(saved_tracks)
                for track in saved_tracks:
                    event = self._event(
                        driver_id=payload.driver_id,
                        track=track,
                        event_type="saved",
                        event_at=_event_time_from_track(track, "saved_at"),
                        metadata={"saved_at": track.get("saved_at")},
                    )
                    if event:
                        events.append(event)

            if "playlists" in payload.sources:
                playlists = await self._spotify.get_current_user_playlists(
                    payload.limit,
                    driver_id=payload.driver_id,
                )
                for playlist in playlists:
                    playlist_id = str(playlist.get("playlist_id") or "")
                    if not playlist_id:
                        continue
                    playlist_tracks = await self._spotify.get_playlist_tracks(
                        playlist_id=playlist_id,
                        limit=payload.limit,
                        driver_id=payload.driver_id,
                    )
                    tracks.extend(playlist_tracks)
                    for track in playlist_tracks:
                        event = self._event(
                            driver_id=payload.driver_id,
                            track=track,
                            event_type="playlist_add",
                            event_at=_event_time_from_track(track, "playlist_added_at"),
                            metadata={
                                "playlist_id": playlist_id,
                                "playlist_name": playlist.get("name"),
                                "playlist_added_at": track.get("playlist_added_at"),
                            },
                        )
                        if event:
                            events.append(event)

            if "top_tracks" in payload.sources:
                top_tracks = await self._spotify.get_top_tracks(
                    payload.limit,
                    driver_id=payload.driver_id,
                )
                tracks.extend(top_tracks)
                for track in top_tracks:
                    rank = int(track.get("top_rank") or 0)
                    event = self._event(
                        driver_id=payload.driver_id,
                        track=track,
                        event_type="top_track",
                        event_at=_utc_now(),
                        metadata={"rank": rank},
                    )
                    if event:
                        events.append(event)
        except Exception as exc:
            logger.warning("Spotify sync fetch failed for driver=%s: %s", payload.driver_id, exc)
            return SpotifySyncResponse(
                driver_id=payload.driver_id,
                sources=payload.sources,
                status="failed",
                message=str(exc),
            )

        upserted_tracks = await self._catalog.upsert_tracks(tracks)
        inserted_events = await self._interactions.insert_events(events)
        await self._interactions.rebuild_user_track_scores(driver_id=payload.driver_id)

        status = "ok" if inserted_events or upserted_tracks else "partial"
        return SpotifySyncResponse(
            driver_id=payload.driver_id,
            sources=payload.sources,
            upserted_tracks=upserted_tracks,
            inserted_events=inserted_events,
            status=status,
            message=None if status == "ok" else "No new Spotify interactions were stored.",
        )
