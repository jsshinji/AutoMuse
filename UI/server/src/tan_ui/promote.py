"""Turning a raw recording into a scenario for the library (04-demo-mode §4).

A recording starts whenever the operator pressed the button and runs on until
they stopped it. Promotion cuts the interesting window out of it, starts the cut
with the state as it was at that moment (so it replays on its own), shifts the
times to start at zero, and drops album art URLs (they need the network and the
right to show them). The review itself stays a human job: ``review_notes`` lists
what someone has to look at before the file goes into the library.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from tan_ui.events import iso, parse_iso
from tan_ui.scenario import FORMAT, EventEntry, MarkerEntry, Scenario

# Types whose latest value is the state; replayed at t=0 when cut off.
STATE_TYPES = ("tension.snapshot", "decision.created", "playback.state", "intervention.updated")


def cut(
    recording: Scenario,
    *,
    scenario_id: str,
    title: str,
    start_ms: int = 0,
    end_ms: int | None = None,
    default_speed: float = 4.0,
    keep_images: bool = False,
    notes: str | None = None,
) -> list[dict[str, Any]]:
    """The rows of the new scenario file: header first, then entries."""
    end = recording.header.duration_ms if end_ms is None else end_ms
    if not 0 <= start_ms < end <= recording.header.duration_ms:
        raise ValueError(
            f"window {start_ms}..{end} ms must lie inside 0..{recording.header.duration_ms} ms"
        )

    latest: dict[str, dict[str, Any]] = {}
    transitions: list[dict[str, Any]] = []
    marker: MarkerEntry | None = None
    body: list[dict[str, Any]] = []

    for entry in recording.entries:
        if entry.t_ms < start_ms:
            if isinstance(entry, MarkerEntry):
                marker = entry
            elif entry.type in STATE_TYPES:
                if entry.type == "intervention.updated" and _new_intervention(latest, entry):
                    transitions = []
                latest[entry.type] = entry.data
            elif entry.type == "intervention.transition":
                transitions.append(entry.data)
            continue
        if entry.t_ms > end:
            break
        body.append(_shift(entry, start_ms, keep_images))

    seed: list[dict[str, Any]] = []
    if marker is not None and not (body and body[0]["kind"] == "marker" and body[0]["t_ms"] == 0):
        seed.append({"kind": "marker", "t_ms": 0, "stage": marker.stage, "caption": marker.caption})
    for type_ in STATE_TYPES:
        if type_ in latest:
            seed.append(_event(0, type_, latest[type_], keep_images))
    seed.extend(_event(0, "intervention.transition", row, keep_images) for row in transitions)

    header = {
        "kind": "header",
        "format": FORMAT,
        "id": scenario_id,
        "title": title,
        "origin": "recorded",
        "recorded_at": iso(
            parse_iso(recording.header.recorded_at) + timedelta(milliseconds=start_ms)
        ),
        "duration_ms": end - start_ms,
        "default_speed": default_speed,
        "notes": notes or f"cut from {recording.header.id} at {start_ms}..{end} ms",
    }
    return [header, *seed, *body]


def review_notes(rows: list[dict[str, Any]]) -> list[str]:
    """What a reviewer must check by eye before the scenario is used."""
    tracks: dict[str, str] = {}
    stages: list[str] = []
    decisions = 0
    ending: str | None = None
    for row in rows[1:]:
        if row["kind"] == "marker":
            stages.append(row["stage"])
            continue
        data = row["data"]
        if row["type"] == "decision.created":
            decisions += 1
            for track in data.get("recommendations") or []:
                tracks.setdefault(track.get("track_id", "?"), _track_label(track))
        elif row["type"] == "playback.state" and data.get("track_id"):
            tracks.setdefault(data["track_id"], _track_label(data))
        elif row["type"] == "intervention.updated" and data.get("state"):
            ending = data["state"]
    seconds, speed = rows[0]["duration_ms"] / 1000, rows[0]["default_speed"]
    lines = [
        f"duration: {seconds:.0f} s, at x{speed}: {seconds / speed:.0f} s",
        f"stages: {' > '.join(dict.fromkeys(stages)) or '(no marker)'}",
        f"decisions: {decisions}; last intervention state: {ending or '(none)'}",
        "tracks shown on screen (check they may be shown in public):",
        *(f"  - {label}" for label in tracks.values()),
    ]
    if not tracks:
        lines.append("  (none)")
    return lines


def _new_intervention(latest: dict[str, dict[str, Any]], entry: EventEntry) -> bool:
    previous = latest.get("intervention.updated", {}).get("intervention_id")
    current = entry.data.get("intervention_id")
    return bool(current) and current != previous


def _shift(entry: MarkerEntry | EventEntry, start_ms: int, keep_images: bool) -> dict[str, Any]:
    t_ms = entry.t_ms - start_ms
    if isinstance(entry, MarkerEntry):
        return {"kind": "marker", "t_ms": t_ms, "stage": entry.stage, "caption": entry.caption}
    return _event(t_ms, entry.type, entry.data, keep_images)


def _event(t_ms: int, type_: str, data: dict[str, Any], keep_images: bool) -> dict[str, Any]:
    if not keep_images and "image_url" in data:
        data = {**data, "image_url": None}
    return {"kind": "event", "t_ms": t_ms, "type": type_, "data": data}


def _track_label(track: dict[str, Any]) -> str:
    return f"{track.get('title') or '?'} / {track.get('artist') or '?'}"
