"""Pure helpers for deterministic audio-index construction."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Short audio-description captions in the style CLAP was trained on. The build
# uses the first caption of each group as a smoke query against the new index.
EFFECT_ANCHORS = {
    "calm_down": [
        "calm, relaxing, low-energy music with a slow tempo and gentle dynamics",
        "soft and peaceful music with a mellow mood and minimal percussion",
        "soothing, quiet music with warm instruments and an unhurried rhythm",
        "gentle acoustic music for resting, breathing slowly, and releasing tension",
    ],
    "refresh_up": [
        "energetic, upbeat, high-energy music with a fast tempo and strong rhythm",
        "lively and motivating music with bright instruments and driving percussion",
        "exciting, vigorous music for waking up, moving, and feeling alert",
        "fast, punchy music with an intense beat and an enthusiastic mood",
    ],
}


@dataclass(frozen=True, slots=True)
class ManifestTrack:
    audio_file: str
    spotify_track_id: str
    spotify_track_uri: str
    title: str
    artists: tuple[str, ...]
    album: str
    playlist: str
    duration_seconds: float


def load_manifest(path: Path) -> list[ManifestTrack]:
    tracks: list[ManifestTrack] = []
    seen_ids: set[str] = set()
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            audio_file = str(row.get("audio_file") or "").strip()
            track_id = str(row.get("spotify_track_id") or "").strip()
            if not audio_file or not track_id:
                raise ValueError(f"missing audio_file or spotify_track_id at {path}:{line_number}")
            if track_id in seen_ids:
                raise ValueError(f"duplicate spotify_track_id at {path}:{line_number}: {track_id}")
            seen_ids.add(track_id)
            tracks.append(
                ManifestTrack(
                    audio_file=audio_file,
                    spotify_track_id=track_id,
                    spotify_track_uri=str(
                        row.get("spotify_track_uri") or f"spotify:track:{track_id}"
                    ),
                    title=str(row.get("title") or ""),
                    artists=tuple(str(item) for item in row.get("artists") or []),
                    album=str(row.get("album") or ""),
                    playlist=str(row.get("playlist") or ""),
                    duration_seconds=float(row.get("duration_seconds") or 0.0),
                )
            )
    if not tracks:
        raise ValueError(f"manifest is empty: {path}")
    return tracks


def sha256_file(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def audio_vector_id(
    *,
    collection_name: str,
    namespace: str,
    spotify_track_id: str,
    model_name: str,
    model_version: str,
    prompt_version: str,
) -> str:
    raw = "|".join(
        [
            "chroma-audio",
            collection_name,
            namespace,
            spotify_track_id,
            model_name,
            model_version,
            prompt_version,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def audio_document(track: ManifestTrack) -> str:
    artist = ", ".join(track.artists)
    if track.title and artist:
        return f"Audio embedding for {track.title} by {artist}."
    if track.title:
        return f"Audio embedding for {track.title}."
    return f"Audio embedding for Spotify track {track.spotify_track_id}."


def audio_metadata(
    track: ManifestTrack,
    *,
    clip_sha256: str,
    collection_name: str,
    namespace: str,
    provider: str,
    model_name: str,
    model_version: str,
    prompt_version: str,
) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "spotify_track_id": track.spotify_track_id,
        "spotify_track_uri": track.spotify_track_uri,
        "audio_file": track.audio_file,
        "clip_sha256": clip_sha256,
        "duration_seconds": track.duration_seconds,
        "embedding_provider": provider,
        "embedding_model": model_name,
        "embedding_model_version": model_version,
        "prompt_version": prompt_version,
        "vector_namespace": namespace,
        "collection_name": collection_name,
    }
    optional = {
        "title": track.title,
        "artist": ", ".join(track.artists),
        "album": track.album,
        "playlist": track.playlist,
    }
    metadata.update({key: value for key, value in optional.items() if value})
    return metadata
