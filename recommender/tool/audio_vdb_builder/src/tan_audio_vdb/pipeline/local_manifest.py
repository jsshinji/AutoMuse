"""Create a build manifest from local audio and the main database track catalog.

Each audio file names its track either through its filename
(``<spotify_track_id>.wav``) or through a row in the CSV mapping. Track
metadata always comes from the catalog, never from the customer.
"""

from __future__ import annotations

import csv
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from urllib.parse import urlparse
from uuid import uuid4

from tan_audio_vdb.pipeline.audio_io import SUPPORTED_SUFFIXES, AudioProbe
from tan_audio_vdb.store.main_catalog import CatalogTrack

CSV_FIELDS = ("audio_file", "spotify_track_id")
CATALOG_FIELDS = ("spotify_track_id", "title", "artists", "album", "playlists", "lyrics_vectors")
TRACK_ID = re.compile(r"^[A-Za-z0-9]{22}$")
LIST_SEPARATOR = " | "


def normalize_track_id(value: str) -> str:
    """Accept a Spotify track ID, track URI, or open.spotify.com track URL."""
    value = value.strip()
    if value.startswith("spotify:track:"):
        value = value.removeprefix("spotify:track:")
    elif "://" in value:
        parsed = urlparse(value)
        parts = parsed.path.strip("/").split("/")
        if parts and parts[0].startswith("intl-"):
            parts = parts[1:]
        if (
            parsed.scheme != "https"
            or parsed.netloc.lower() != "open.spotify.com"
            or len(parts) != 2
            or parts[0] != "track"
        ):
            raise ValueError("expected a Spotify track link, not an album or playlist link")
        value = parts[1]
    if not TRACK_ID.fullmatch(value):
        raise ValueError("Spotify track ID must contain exactly 22 letters or digits")
    return value


def discover_local_audio(audio_root: Path) -> list[Path]:
    if not audio_root.is_dir():
        raise ValueError(f"audio directory does not exist: {audio_root}")
    return sorted(
        (
            path
            for path in audio_root.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
        ),
        key=lambda path: (path.name.casefold(), path.name),
    )


def read_mapping(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        if len(set(headers)) != len(headers):
            raise ValueError("CSV has duplicate column names")
        if not {"audio_file", "spotify_track_id"}.issubset(headers):
            raise ValueError("CSV needs audio_file and spotify_track_id columns")
        unknown = set(headers) - set(CSV_FIELDS)
        if unknown:
            raise ValueError("unknown CSV columns: " + ", ".join(sorted(unknown)))
        rows: list[dict[str, str]] = []
        for number, row in enumerate(reader, start=2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"CSV row {number} has the wrong number of columns")
            rows.append({name: (row.get(name) or "").strip() for name in CSV_FIELDS})
    return rows


def _temporary_path(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path.with_name(f".{path.name}.{uuid4().hex}.tmp")


def write_json_atomic(path: Path, payload: object) -> None:
    temporary = _temporary_path(path)
    try:
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _write_csv_atomic(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    # UTF-8 with BOM so that Excel opens Japanese and Chinese text correctly.
    temporary = _temporary_path(path)
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_catalog_csv(path: Path, catalog: Mapping[str, CatalogTrack]) -> None:
    """Write the main database tracks as a lookup list for filling the mapping."""
    tracks = sorted(catalog.values(), key=lambda track: (track.title.casefold(), track.artists))
    _write_csv_atomic(
        path,
        CATALOG_FIELDS,
        [
            {
                "spotify_track_id": track.spotify_track_id,
                "title": track.title,
                "artists": LIST_SEPARATOR.join(track.artists),
                "album": track.album,
                "playlists": LIST_SEPARATOR.join(track.playlists),
                # Marks the release to choose when one song has several track IDs.
                "lyrics_vectors": "yes" if track.spotify_track_id in track.lyrics_track_ids else "",
            }
            for track in tracks
        ],
    )


def initialize_mapping(
    audio_root: Path, mapping: Path, catalog: Mapping[str, CatalogTrack]
) -> tuple[int, int, int]:
    """Keep filled rows intact and append newly discovered files; never drop old rows.

    A file named ``<spotify_track_id>`` of a catalog track needs no row.
    Returns (rows, newly added rows, files named by track ID).
    """
    files = discover_local_audio(audio_root)
    if not files:
        raise ValueError(f"no WAV or MP3 files found directly in {audio_root}")
    rows = read_mapping(mapping) if mapping.exists() else []
    names = [row["audio_file"].casefold() for row in rows]
    if len(set(names)) != len(names) or any(not name for name in names):
        raise ValueError("CSV has an empty or duplicate audio_file; correct it before updating")
    known = set(names)
    added = named_by_id = 0
    for path in files:
        if path.name.casefold() in known:
            continue
        if path.stem in catalog:
            named_by_id += 1
            continue
        rows.append({"audio_file": path.name, "spotify_track_id": ""})
        known.add(path.name.casefold())
        added += 1
    _write_csv_atomic(mapping, CSV_FIELDS, rows)
    return len(rows), added, named_by_id


def probe_local_audio(path: Path) -> AudioProbe:
    """Read the whole clip in bounded chunks to catch decode errors and non-finite samples."""
    import numpy as np
    import soundfile as sf

    with sf.SoundFile(path) as handle:
        frames = len(handle)
        rate = handle.samplerate
        channels = handle.channels
        if frames <= 0 or rate <= 0 or channels <= 0:
            raise ValueError("audio contains no valid frames")
        decoded = 0
        for block in handle.blocks(blocksize=65_536, dtype="float32", always_2d=True):
            if not np.isfinite(block).all():
                raise ValueError("audio contains non-finite samples")
            decoded += len(block)
        if decoded != frames:
            raise ValueError("audio payload is truncated")
        return AudioProbe(frames / rate, rate, channels, None, frames)


@dataclass
class ManifestResult:
    entries: list[dict[str, object]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    tracks_without_audio: list[dict[str, object]] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "fail" if self.errors else "warn" if self.warnings else "pass"

    def report(self) -> dict[str, object]:
        return {
            "status": self.status,
            "valid_track_count": len(self.entries),
            "errors": self.errors,
            "warnings": self.warnings,
            # Lets the customer confirm each file against the catalog title.
            "tracks": [
                {key: entry[key] for key in ("audio_file", "spotify_track_id", "title", "artists")}
                for entry in self.entries
            ],
            "tracks_without_audio_count": len(self.tracks_without_audio),
            "tracks_without_audio": self.tracks_without_audio,
        }


def generate_manifest(
    audio_root: Path,
    mapping: Path,
    catalog: Mapping[str, CatalogTrack],
    *,
    expected_seconds: float = 30.0,
    duration_tolerance: float = 5.0,
) -> ManifestResult:
    if not math.isfinite(expected_seconds) or expected_seconds <= 0:
        raise ValueError("--expected-seconds must be finite and positive")
    if not math.isfinite(duration_tolerance) or duration_tolerance < 0:
        raise ValueError("--duration-tolerance must be finite and non-negative")
    root = audio_root.resolve()
    files = discover_local_audio(root)
    rows = read_mapping(mapping) if mapping.exists() else []
    result = ManifestResult()
    if not files:
        result.errors.append(f"no WAV or MP3 files found directly in {audio_root}")
    # CSV rows first; a file without a row names its track through its filename.
    mapped = {row["audio_file"].casefold() for row in rows}
    sources = [
        (f"CSV row {number} ({row['audio_file'] or 'empty filename'})", row)
        for number, row in enumerate(rows, start=2)
    ]
    for path in files:
        if path.name.casefold() in mapped:
            continue
        if not TRACK_ID.fullmatch(path.stem):
            result.errors.append(
                f"{path.name}: file has no CSV row and is not named by a track ID; "
                "rename it to <spotify_track_id>.wav/.mp3 or run --init-mapping"
            )
            continue
        sources.append((path.name, {"audio_file": path.name, "spotify_track_id": path.stem}))
    seen_files: set[str] = set()
    seen_ids: set[str] = set()
    for label, row in sources:
        name = row["audio_file"]
        if (
            not name
            or Path(name).name != name
            or PureWindowsPath(name).name != name
            or PureWindowsPath(name).drive
            or name in (".", "..")
        ):
            result.errors.append(f"{label}: audio_file must be a filename directly in audio/")
            continue
        key = name.casefold()
        if key in seen_files:
            result.errors.append(f"{label}: duplicate audio_file")
            continue
        seen_files.add(key)
        path = root / name
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            result.errors.append(f"{label}: only WAV and MP3 are supported")
            continue
        if not path.is_file() or not path.resolve().is_relative_to(root):
            result.errors.append(f"{label}: file is missing or outside audio/")
            continue
        try:
            # An empty CSV cell falls back to the filename, as for unlisted files.
            track_id = normalize_track_id(row["spotify_track_id"] or path.stem)
        except ValueError as exc:
            result.errors.append(f"{label}: {exc}")
            continue
        if track_id in seen_ids:
            result.errors.append(f"{label}: duplicate spotify_track_id {track_id}")
            continue
        seen_ids.add(track_id)
        track = catalog.get(track_id)
        if track is None:
            result.errors.append(
                f"{label}: {track_id} is not a track in the main music database; "
                "look the track up in catalog.csv"
            )
            continue
        if track.lyrics_track_ids and track_id not in track.lyrics_track_ids:
            result.warnings.append(
                f"{label}: the lyrics vectors of this song use track ID "
                f"{', '.join(track.lyrics_track_ids)} instead of {track_id}; lyrics and audio "
                "results merge only on the same ID, so use that ID unless this release "
                "is intended"
            )
        try:
            probe = probe_local_audio(path)
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            result.errors.append(f"{label}: cannot decode audio: {exc}")
            continue
        if abs(probe.duration_seconds - expected_seconds) > duration_tolerance:
            result.errors.append(
                f"{label}: duration {probe.duration_seconds:.3f}s is outside "
                f"{expected_seconds:g}+/-{duration_tolerance:g}s"
            )
            continue
        if probe.sample_rate != 48_000:
            result.warnings.append(
                f"{name}: {probe.sample_rate} Hz; the build will resample to 48000 Hz"
            )
        result.entries.append(
            {
                "audio_file": name,
                "spotify_track_id": track_id,
                "spotify_track_uri": f"spotify:track:{track_id}",
                "title": track.title,
                "artists": list(track.artists),
                "album": track.album,
                "playlist": LIST_SEPARATOR.join(track.playlists),
                "duration_seconds": round(probe.duration_seconds, 6),
                "sample_rate": probe.sample_rate,
                "channels": probe.channels,
                "bytes": path.stat().st_size,
            }
        )
    if files and not sources:
        result.errors.append("no audio file is mapped to a track")
    with_audio = {entry["spotify_track_id"] for entry in result.entries}
    result.tracks_without_audio = [
        {
            "spotify_track_id": track.spotify_track_id,
            "title": track.title,
            "artists": list(track.artists),
        }
        for track in sorted(catalog.values(), key=lambda track: track.spotify_track_id)
        if track.spotify_track_id not in with_audio
    ]
    return result


def write_manifest_atomic(path: Path, result: ManifestResult) -> None:
    if result.errors or not result.entries:
        raise ValueError("manifest was not written because validation failed")
    temporary = _temporary_path(path)
    try:
        temporary.write_text(
            "".join(json.dumps(entry, ensure_ascii=False) + "\n" for entry in result.entries),
            encoding="utf-8",
        )
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
