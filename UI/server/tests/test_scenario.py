from __future__ import annotations

from pathlib import Path

import pytest
from conftest import header, tiny_rows, write_rows

from tan_ui.scenario import ScenarioError, find_scenario, list_scenarios, load_scenario
from tan_ui.settings import Settings


def test_loads_valid_scenario(scenarios_dir: Path) -> None:
    scenario = load_scenario(scenarios_dir / "tiny.jsonl")
    assert scenario.header.id == "tiny"
    assert [e.t_ms for e in scenario.entries] == [0, 1000, 4000, 8000]


def test_rejects_time_going_backwards(tmp_path: Path) -> None:
    rows = tiny_rows()
    rows[2]["t_ms"] = 5000
    with pytest.raises(ScenarioError, match="backwards"):
        load_scenario(write_rows(tmp_path / "tiny.jsonl", rows))


def test_rejects_entry_after_duration(tmp_path: Path) -> None:
    rows = [header(duration_ms=500), *tiny_rows()[1:]]
    with pytest.raises(ScenarioError, match="exceeds duration_ms"):
        load_scenario(write_rows(tmp_path / "tiny.jsonl", rows))


@pytest.mark.parametrize("event_type", ["source.changed", "state.sync", "clock.tick", "nope"])
def test_rejects_event_types_the_service_owns(tmp_path: Path, event_type: str) -> None:
    rows = [header(), {"kind": "event", "t_ms": 0, "type": event_type, "data": {}}]
    with pytest.raises(ScenarioError, match="invalid entry"):
        load_scenario(write_rows(tmp_path / "tiny.jsonl", rows))


def test_header_id_must_match_file_name(tmp_path: Path) -> None:
    with pytest.raises(ScenarioError, match="must match file name"):
        load_scenario(write_rows(tmp_path / "other.jsonl", tiny_rows()))


def test_find_rejects_path_like_ids(scenarios_dir: Path) -> None:
    with pytest.raises(ScenarioError, match="invalid scenario id"):
        find_scenario(scenarios_dir, "../tiny")


def test_list_reports_broken_files_without_failing(scenarios_dir: Path) -> None:
    (scenarios_dir / "broken.jsonl").write_text("{not json\n", "utf-8")
    summaries = {s.id: s for s in list_scenarios(scenarios_dir)}
    assert summaries["tiny"].error is None
    assert summaries["broken"].error is not None


def test_committed_scenarios_are_valid() -> None:
    directory = Settings().scenarios_dir
    summaries = list_scenarios(directory)
    assert summaries, f"no scenarios in {directory}"
    assert all(s.error is None for s in summaries), [s.error for s in summaries if s.error]
    # Hand-written scenarios must say so; the screens label them.
    for s in summaries:
        if s.id.startswith("composed_"):
            assert s.origin == "composed"
