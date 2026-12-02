from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest


class FakeClock:
    """Monotonic clock that only moves when the code under test sleeps."""

    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds
        await asyncio.sleep(0)


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock()


def header(**overrides: Any) -> dict[str, Any]:
    base = {
        "kind": "header",
        "format": "tan-ui-scenario/v1",
        "id": "tiny",
        "title": "Tiny",
        "origin": "composed",
        "recorded_at": "2026-12-01T00:00:00Z",
        "duration_ms": 10_000,
        "default_speed": 2.0,
    }
    base.update(overrides)
    return base


def tiny_rows() -> list[dict[str, Any]]:
    return [
        header(),
        {"kind": "marker", "t_ms": 0, "stage": "sensing", "caption": "c0"},
        {
            "kind": "event",
            "t_ms": 1000,
            "type": "tension.snapshot",
            "data": {"measurement_status": "valid", "fusion_level": 4},
        },
        {"kind": "event", "t_ms": 4000, "type": "decision.created", "data": {"context_id": "x"}},
        {
            "kind": "event",
            "t_ms": 8000,
            "type": "tension.snapshot",
            "data": {"measurement_status": "valid", "fusion_level": 2},
        },
    ]


def write_rows(path: Path, rows: list[dict[str, Any]]) -> Path:
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", "utf-8")
    return path


@pytest.fixture
def scenarios_dir(tmp_path: Path) -> Path:
    write_rows(tmp_path / "tiny.jsonl", tiny_rows())
    return tmp_path
