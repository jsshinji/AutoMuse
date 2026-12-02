"""Audio inventory: pair recordings with playback logs and emit a Spotify manifest.

The recorder (``tools/TAN_audio_loopback``) names each split file
``<session>_<NN>.wav`` with a one-based ``NN`` per recording session, and the
player (``tools/TAN_spotify_previewer``) writes one ``play-*.jsonl`` per playback
session. Nothing links the two except order and wall-clock time. This module
makes that relationship explicit before any embedding work starts:

1. group audio files into recording sessions by the stem before ``_NN``;
2. pair every playback log with the latest recording session that started no
   later than it (several logs may share one recording that was left running);
3. map ``_NN`` to the ``NN``-th ``track_start`` of the paired logs, in order.

Step 3 is only trustworthy when a session produced exactly one file per
started track. Any session-level mismatch therefore rejects the whole session
rather than guessing: a shifted mapping attaches vectors to the wrong
``spotify_track_id``, which upstream can only observe as poor retrieval.
"""

from __future__ import annotations

import json
import re
import wave
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

from tan_audio_vdb.pipeline.audio_io import SUPPORTED_SUFFIXES, AudioProbe

NUMBERED_STEM = re.compile(r"^(?P<session>.+)_(?P<number>\d+)$")
RECORDING_STAMP = re.compile(r"(?P<stamp>\d{8}_\d{6})$")
PLAY_LOG_STAMP = re.compile(r"(?P<stamp>\d{8}-\d{6})")
# Session times are naive local wall-clock on purpose: both tools name files with
# the local time of the same machine, so that is the only comparable clock.
UNKNOWN_TIME = datetime.min  # noqa: DTZ901
# A recording that starts this soon after a playback log is taken to be that
# log's recording, started late, rather than an unrelated session.
LATE_RECORDING_WINDOW = timedelta(minutes=2)


@dataclass(frozen=True)
class InventoryEntry:
    audio_file: str
    bytes: int
    duration_seconds: float
    sample_rate: int
    channels: int
    sample_width_bits: int | None
    spotify_track_id: str
    spotify_track_uri: str
    title: str
    artists: list[str]
    album: str
    playlist: str
    source_log: str
    source_index: int
    recording_session: str


@dataclass(frozen=True)
class InventoryResult:
    status: str
    summary: dict[str, Any]
    entries: list[InventoryEntry]
    warnings: list[str]
    errors: list[str]

    def report_payload(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "summary": self.summary,
            "warnings": self.warnings,
            "errors": self.errors,
            "entries": [asdict(entry) for entry in self.entries],
        }


@dataclass
class RecordingSession:
    key: str
    started_at: datetime | None
    files: dict[int, Path] = field(default_factory=dict)


@dataclass(frozen=True)
class PlaySession:
    path: Path
    started_at: datetime | None
    track_starts: list[dict[str, Any]]


def discover_audio_files(audio_root: Path) -> list[Path]:
    """Return supported audio files in deterministic numeric-aware order."""

    files = [
        path
        for path in audio_root.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
    ]

    def sort_key(path: Path) -> tuple[str, int, str]:
        match = NUMBERED_STEM.match(path.stem)
        if match:
            return match.group("session"), int(match.group("number")), path.name
        return path.stem, -1, path.name

    return sorted(files, key=sort_key)


def probe_audio(path: Path) -> AudioProbe:
    """Read audio metadata and verify that the file can be opened."""

    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as handle:
            frames = handle.getnframes()
            sample_rate = handle.getframerate()
            channels = handle.getnchannels()
            sample_width_bits = handle.getsampwidth() * 8
            if frames <= 0 or sample_rate <= 0 or channels <= 0:
                raise ValueError("invalid WAV header")
            # Read the final frame so a header claiming more data is rejected.
            handle.setpos(max(0, frames - 1))
            if not handle.readframes(1):
                raise ValueError("WAV payload is truncated")
        return AudioProbe(
            duration_seconds=frames / sample_rate,
            sample_rate=sample_rate,
            channels=channels,
            sample_width_bits=sample_width_bits,
            frames=frames,
        )

    try:
        import soundfile  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "MP3 probing requires the audio extra: pip install -e '.[audio]'"
        ) from exc

    info = soundfile.info(str(path))
    if info.frames <= 0 or info.samplerate <= 0 or info.channels <= 0:
        raise ValueError("invalid audio metadata")
    return AudioProbe(
        duration_seconds=info.frames / info.samplerate,
        sample_rate=info.samplerate,
        channels=info.channels,
        sample_width_bits=None,
        frames=info.frames,
    )


def group_recordings(
    files: Iterable[Path],
) -> tuple[dict[str, RecordingSession], list[str], list[str]]:
    """Group ``<session>_<NN>`` files by session; return (sessions, warnings, errors)."""

    sessions: dict[str, RecordingSession] = {}
    warnings: list[str] = []
    errors: list[str] = []
    for path in files:
        match = NUMBERED_STEM.match(path.stem)
        if not match:
            errors.append(f"cannot derive one-based index from filename: {path.name}")
            continue
        key = match.group("session")
        number = int(match.group("number"))
        session = sessions.get(key)
        if session is None:
            session = RecordingSession(key=key, started_at=_recording_started_at(key))
            sessions[key] = session
        existing = session.files.get(number)
        if existing is None:
            session.files[number] = path
            continue
        # The recorder's ``--format both`` keeps a wav and an mp3 of every split.
        keep, drop = (path, existing) if path.suffix.lower() == ".wav" else (existing, path)
        session.files[number] = keep
        warnings.append(f"{drop.name} duplicates {keep.name}; using {keep.name}")
    return sessions, warnings, errors


def _recording_started_at(key: str) -> datetime | None:
    match = RECORDING_STAMP.search(key)
    if not match:
        return None
    try:
        return datetime.strptime(match.group("stamp"), "%Y%m%d_%H%M%S")  # noqa: DTZ007
    except ValueError:
        return None


def load_play_session(play_log: Path) -> PlaySession:
    """Load ``track_start`` events in file order and the session's local start time."""

    track_starts: list[dict[str, Any]] = []
    seen_indexes: set[int] = set()
    first_ts: str | None = None
    session_ts: str | None = None
    with play_log.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON at {play_log}:{line_number}: {exc}") from exc
            ts = event.get("ts")
            if first_ts is None and isinstance(ts, str):
                first_ts = ts
            if event.get("event") == "session_start" and isinstance(ts, str):
                session_ts = session_ts or ts
            if event.get("event") != "track_start":
                continue
            index = event.get("index")
            if not isinstance(index, int) or index < 0:
                raise ValueError(f"invalid track index at {play_log}:{line_number}")
            if index in seen_indexes:
                raise ValueError(f"duplicate track_start index {index} in {play_log}")
            seen_indexes.add(index)
            track_starts.append(event)
    return PlaySession(
        path=play_log,
        started_at=_play_started_at(play_log, session_ts or first_ts),
        track_starts=track_starts,
    )


def _play_started_at(play_log: Path, fallback_ts: str | None) -> datetime | None:
    # Both tools stamp names with local wall-clock time on the same machine, so
    # names compare directly. Event timestamps carry an offset; their first 19
    # characters are that same local wall-clock time.
    match = PLAY_LOG_STAMP.search(play_log.stem)
    candidates = []
    if match:
        candidates.append((match.group("stamp"), "%Y%m%d-%H%M%S"))
    if fallback_ts:
        candidates.append((fallback_ts[:19], "%Y-%m-%dT%H:%M:%S"))
    for value, fmt in candidates:
        try:
            return datetime.strptime(value, fmt)  # noqa: DTZ007
        except ValueError:
            continue
    return None


def pair_sessions(
    recordings: Mapping[str, RecordingSession],
    plays: Sequence[PlaySession],
    explicit: Mapping[str, str] | None = None,
) -> tuple[dict[str, list[PlaySession]], list[str]]:
    """Assign every playback log to one recording session; return (pairs, errors).

    ``explicit`` maps a play-log file name to a recording session key and wins
    over the time rule. Plays must already exclude logs without ``track_start``.
    """

    explicit = dict(explicit or {})
    errors: list[str] = []
    pairs: dict[str, list[PlaySession]] = {}
    by_name = {play.path.name: play for play in plays}
    for log_name, key in explicit.items():
        if log_name not in by_name:
            errors.append(f"--pair names an unknown or empty play log: {log_name}")
        if key not in recordings:
            errors.append(f"--pair names an unknown recording session: {key}")

    timed = [rec for rec in recordings.values() if rec.started_at is not None]
    legacy_single = len(recordings) == 1 and len(plays) == 1
    for play in plays:
        key = explicit.get(play.path.name)
        if key is not None:
            if key in recordings:
                pairs.setdefault(key, []).append(play)
            continue
        if play.started_at is not None and timed:
            late = sorted(
                rec.key
                for rec in timed
                if play.started_at < rec.started_at <= play.started_at + LATE_RECORDING_WINDOW
            )
            earlier = [rec for rec in timed if rec.started_at <= play.started_at]
            if late:
                # The recorder started after playback, so the first track is cut.
                # Do not fall back to an earlier recording: that would splice
                # this log onto a session it was never recorded into.
                errors.append(
                    f"recording {', '.join(late)} started after {play.path.name}; "
                    "the first track is likely cut. Re-record, or pass "
                    "--pair LOG=RECORDING_SESSION after checking the audio"
                )
            elif earlier:
                chosen = max(earlier, key=lambda rec: (rec.started_at, rec.key))
                pairs.setdefault(chosen.key, []).append(play)
            else:
                errors.append(
                    f"no recording session started before {play.path.name}; "
                    "re-record, or pass --pair LOG=RECORDING_SESSION"
                )
            continue
        if legacy_single:
            # One recording and one log whose times cannot be compared: the
            # original single-session workflow, where order is the only link.
            pairs.setdefault(next(iter(recordings)), []).append(play)
            continue
        errors.append(f"cannot pair {play.path.name} by time; pass --pair LOG=RECORDING_SESSION")

    for key in recordings:
        if key not in pairs:
            errors.append(f"recording session {key} has no play log; its files are unmapped")
    for key, logs in pairs.items():
        logs.sort(key=lambda play: (play.started_at or UNKNOWN_TIME, play.path.name))
    return pairs, errors


def _relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _map_session(
    recording: RecordingSession,
    logs: Sequence[PlaySession],
    audio_root: Path,
    *,
    expected_seconds: float,
    duration_tolerance: float,
) -> tuple[list[InventoryEntry], dict[str, Any], list[str]]:
    """Map one recording session; return (entries, session summary, errors)."""

    tracks = [(play, event) for play in logs for event in play.track_starts]
    session_errors: list[str] = []
    file_errors: list[str] = []
    label = recording.key

    for number, path in sorted(recording.files.items()):
        if number > len(tracks):
            session_errors.append(
                f"no track_start event for {path.name} "
                f"(session {label} has {len(tracks)} started tracks)"
            )
    for position, (play, event) in enumerate(tracks, start=1):
        if position not in recording.files:
            session_errors.append(
                f"no audio file #{position:02d} in session {label} for "
                f"{event.get('name') or event.get('track_id')} ({play.path.name})"
            )

    track_ids = [str(event.get("track_id") or "").strip() for _, event in tracks]
    missing_ids = [pos for pos, track_id in enumerate(track_ids, start=1) if not track_id]
    if missing_ids:
        session_errors.append(
            f"missing spotify_track_id in session {label} at track(s) "
            + ", ".join(f"#{pos:02d}" for pos in missing_ids)
        )
    duplicates = sorted({tid for tid in track_ids if tid and track_ids.count(tid) > 1})
    if duplicates:
        session_errors.append(
            f"duplicate spotify_track_id values in session {label}: {', '.join(duplicates)}"
        )

    entries: list[InventoryEntry] = []
    if not session_errors:
        for position, (play, event) in enumerate(tracks, start=1):
            path = recording.files[position]
            try:
                probe = probe_audio(path)
            except (EOFError, OSError, RuntimeError, ValueError, wave.Error) as exc:
                file_errors.append(f"cannot decode {path.name}: {exc}")
                continue
            if abs(probe.duration_seconds - expected_seconds) > duration_tolerance:
                file_errors.append(
                    f"duration outside {expected_seconds:g}±{duration_tolerance:g}s: "
                    f"{path.name}={probe.duration_seconds:.3f}s"
                )
                continue
            track_id = track_ids[position - 1]
            entries.append(
                InventoryEntry(
                    audio_file=path.name,
                    bytes=path.stat().st_size,
                    duration_seconds=round(probe.duration_seconds, 6),
                    sample_rate=probe.sample_rate,
                    channels=probe.channels,
                    sample_width_bits=probe.sample_width_bits,
                    spotify_track_id=track_id,
                    spotify_track_uri=str(event.get("track_uri") or f"spotify:track:{track_id}"),
                    title=str(event.get("name") or ""),
                    artists=[str(item) for item in event.get("artists") or []],
                    album=str(event.get("album") or ""),
                    playlist=str(event.get("playlist") or ""),
                    source_log=_relative(play.path, audio_root),
                    source_index=int(event["index"]),
                    recording_session=recording.key,
                )
            )

    summary = {
        "recording_session": recording.key,
        "play_logs": [_relative(play.path, audio_root) for play in logs],
        "audio_files": len(recording.files),
        "started_tracks": len(tracks),
        "mapped": len(entries),
        "accepted": not session_errors,
    }
    if session_errors:
        session_errors.append(f"session {label} rejected: none of its files enter the manifest")
    return entries, summary, session_errors + file_errors


def inventory_audio(
    audio_root: Path,
    play_logs: Path | Sequence[Path],
    *,
    pairs: Mapping[str, str] | None = None,
    expected_seconds: float = 30.0,
    duration_tolerance: float = 5.0,
    expected_sample_rate: int = 48_000,
    minimum_tracks: int = 100,
) -> InventoryResult:
    audio_root = audio_root.resolve()
    log_paths = [play_logs] if isinstance(play_logs, Path) else list(play_logs)
    files = discover_audio_files(audio_root)
    recordings, warnings, errors = group_recordings(files)

    plays: list[PlaySession] = []
    for path in log_paths:
        play = load_play_session(path.resolve())
        if play.track_starts:
            plays.append(play)
        else:
            warnings.append(f"{path.name} has no track_start events; ignored")

    paired, pairing_errors = pair_sessions(recordings, plays, pairs)
    errors.extend(pairing_errors)

    def session_order(key: str) -> tuple[datetime, str]:
        logs = paired[key]
        return (logs[0].started_at or UNKNOWN_TIME, key)

    by_track: dict[str, InventoryEntry] = {}
    sessions: list[dict[str, Any]] = []
    mapped_files = 0
    for key in sorted(paired, key=session_order):
        entries, session_summary, session_errors = _map_session(
            recordings[key],
            paired[key],
            audio_root,
            expected_seconds=expected_seconds,
            duration_tolerance=duration_tolerance,
        )
        sessions.append(session_summary)
        errors.extend(session_errors)
        mapped_files += len(entries)
        for entry in entries:
            previous = by_track.get(entry.spotify_track_id)
            if previous is not None:
                warnings.append(
                    f"{entry.spotify_track_id} ({entry.title}) recorded in "
                    f"{previous.recording_session} and {entry.recording_session}; "
                    f"using {entry.audio_file}"
                )
            by_track[entry.spotify_track_id] = entry

    entries = list(by_track.values())
    if len(entries) < minimum_tracks:
        warnings.append(
            f"only {len(entries)} tracks mapped; repository Definition of Done requires "
            f"at least {minimum_tracks}"
        )

    sample_rates = sorted({entry.sample_rate for entry in entries})
    channels = sorted({entry.channels for entry in entries})
    if sample_rates and sample_rates != [expected_sample_rate]:
        warnings.append(
            f"sample rates are {sample_rates}; audio model target is {expected_sample_rate} Hz"
        )
    if len(channels) > 1:
        warnings.append(f"mixed channel counts found: {channels}")

    durations = [entry.duration_seconds for entry in entries]
    summary = {
        "audio_root": str(audio_root),
        "play_logs": [_relative(path.resolve(), audio_root) for path in log_paths],
        "audio_file_count": len(files),
        "mapped_file_count": mapped_files,
        "mapped_track_count": len(entries),
        "unique_spotify_track_count": len(entries),
        "mapping_rate": round(mapped_files / len(files), 6) if files else 0.0,
        "sessions": sessions,
        "total_bytes": sum(entry.bytes for entry in entries),
        "duration_seconds": {
            "minimum": min(durations) if durations else None,
            "median": median(durations) if durations else None,
            "maximum": max(durations) if durations else None,
            "total": round(sum(durations), 6),
        },
        "sample_rates": sample_rates,
        "channels": channels,
        "sample_width_bits": sorted(
            {entry.sample_width_bits for entry in entries if entry.sample_width_bits is not None}
        ),
    }
    status = "fail" if errors else "warn" if warnings else "pass"
    return InventoryResult(status, summary, entries, warnings, errors)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_manifest(path: Path, entries: Iterable[InventoryEntry]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for entry in entries:
            handle.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")
