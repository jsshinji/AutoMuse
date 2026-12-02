"""Scenario files: JSON Lines, a header and then time-ordered markers and events.

Format: UI/docs/04-demo-mode.md §3.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, TypeAdapter, ValidationError, field_validator

from tan_ui.events import SCENARIO_EVENT_TYPES, Stage, parse_iso

FORMAT = "tan-ui-scenario/v1"
ID_PATTERN = r"^[a-z0-9][a-z0-9_\-]{0,79}$"


class ScenarioError(ValueError):
    pass


class ScenarioHeader(BaseModel):
    kind: Literal["header"]
    format: Literal["tan-ui-scenario/v1"]
    id: str = Field(pattern=ID_PATTERN)
    title: str
    origin: Literal["recorded", "composed"]
    recorded_at: str
    duration_ms: int = Field(ge=0)
    default_speed: float = Field(default=4.0, gt=0, le=64)
    notes: str | None = None
    # track_id -> local audio file, for playback without Spotify.
    audio: dict[str, str] = Field(default_factory=dict)

    @field_validator("recorded_at")
    @classmethod
    def _iso(cls, value: str) -> str:
        parse_iso(value)
        return value


class MarkerEntry(BaseModel):
    kind: Literal["marker"]
    t_ms: int = Field(ge=0)
    stage: Stage
    caption: str | None = None


class EventEntry(BaseModel):
    kind: Literal["event"]
    t_ms: int = Field(ge=0)
    type: str
    data: dict[str, Any] = Field(default_factory=dict)

    @field_validator("type")
    @classmethod
    def _allowed(cls, value: str) -> str:
        if value not in SCENARIO_EVENT_TYPES:
            raise ValueError(f"event type {value!r} is not allowed in a scenario")
        return value


Entry = Annotated[MarkerEntry | EventEntry, Field(discriminator="kind")]
_ENTRY = TypeAdapter(Entry)


class Scenario(BaseModel):
    header: ScenarioHeader
    entries: list[MarkerEntry | EventEntry]


class ScenarioSummary(BaseModel):
    id: str
    title: str | None = None
    origin: str | None = None
    duration_ms: int | None = None
    default_speed: float | None = None
    file: str
    error: str | None = None


def parse_scenario(text: str, *, name: str = "<scenario>") -> Scenario:
    lines = [(no, line) for no, line in enumerate(text.splitlines(), start=1) if line.strip()]
    if not lines:
        raise ScenarioError(f"{name}: empty file")

    def load(no: int, line: str) -> Any:
        try:
            return json.loads(line)
        except json.JSONDecodeError as exc:
            raise ScenarioError(f"{name}:{no}: invalid JSON: {exc.msg}") from exc

    first_no, first = lines[0]
    try:
        header = ScenarioHeader.model_validate(load(first_no, first))
    except ValidationError as exc:
        raise ScenarioError(f"{name}:{first_no}: invalid header: {exc}") from exc

    entries: list[MarkerEntry | EventEntry] = []
    last_t = 0
    for no, line in lines[1:]:
        try:
            entry = _ENTRY.validate_python(load(no, line))
        except ValidationError as exc:
            raise ScenarioError(f"{name}:{no}: invalid entry: {exc}") from exc
        if entry.t_ms < last_t:
            raise ScenarioError(f"{name}:{no}: t_ms goes backwards ({entry.t_ms} < {last_t})")
        if entry.t_ms > header.duration_ms:
            raise ScenarioError(f"{name}:{no}: t_ms {entry.t_ms} exceeds duration_ms")
        last_t = entry.t_ms
        entries.append(entry)

    return Scenario(header=header, entries=entries)


def load_scenario(path: Path) -> Scenario:
    scenario = parse_scenario(path.read_text(encoding="utf-8"), name=path.name)
    if scenario.header.id != path.stem:
        raise ScenarioError(f"{path.name}: header id {scenario.header.id!r} must match file name")
    return scenario


def list_scenarios(directory: Path) -> list[ScenarioSummary]:
    if not directory.is_dir():
        return []
    summaries: list[ScenarioSummary] = []
    for path in sorted(directory.glob("*.jsonl")):
        try:
            header = load_scenario(path).header
        except (ScenarioError, OSError) as exc:
            summaries.append(ScenarioSummary(id=path.stem, file=path.name, error=str(exc)))
            continue
        summaries.append(
            ScenarioSummary(
                id=header.id,
                title=header.title,
                origin=header.origin,
                duration_ms=header.duration_ms,
                default_speed=header.default_speed,
                file=path.name,
            )
        )
    return summaries


def find_scenario(directory: Path, scenario_id: str) -> Scenario:
    if not _valid_id(scenario_id):
        raise ScenarioError(f"invalid scenario id {scenario_id!r}")
    path = directory / f"{scenario_id}.jsonl"
    if not path.is_file():
        raise ScenarioError(f"scenario {scenario_id!r} not found")
    return load_scenario(path)


def _valid_id(value: str) -> bool:
    import re

    return re.fullmatch(ID_PATTERN, value) is not None
