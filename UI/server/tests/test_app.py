from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from tan_ui.app import create_app, format_sse
from tan_ui.bus import EventBus
from tan_ui.settings import Settings


def make_client(scenarios_dir: Path, tmp_path: Path) -> TestClient:
    settings = Settings(
        scenarios_dir=scenarios_dir,
        web_dist_dir=tmp_path / "no-dist",
        initial_mode="replay",
        initial_scenario="tiny",
        # Nothing listens here; live mode is not started in these tests anyway.
        tension_base_url="http://127.0.0.1:9",
        mimamori_base_url="http://127.0.0.1:9",
    )
    return TestClient(create_app(settings, start_health=False))


def test_state_and_scenarios(scenarios_dir: Path, tmp_path: Path) -> None:
    with make_client(scenarios_dir, tmp_path) as client:
        state = client.get("/ui/state").json()
        assert state["source"]["mode"] == "replay"
        assert state["source"]["scenario"] == "tiny"
        scenarios = client.get("/ui/scenarios").json()
        assert [s["id"] for s in scenarios] == ["tiny"]


def test_unknown_scenario_keeps_current_source(scenarios_dir: Path, tmp_path: Path) -> None:
    with make_client(scenarios_dir, tmp_path) as client:
        response = client.post("/ui/actions/source", json={"mode": "replay", "scenario": "nope"})
        assert response.status_code == 404
        assert client.get("/ui/state").json()["source"]["scenario"] == "tiny"


def test_replay_requires_a_scenario(scenarios_dir: Path, tmp_path: Path) -> None:
    with make_client(scenarios_dir, tmp_path) as client:
        response = client.post("/ui/actions/source", json={"mode": "replay"})
        assert response.status_code == 422


def test_replay_controls(scenarios_dir: Path, tmp_path: Path) -> None:
    with make_client(scenarios_dir, tmp_path) as client:
        paused = client.post("/ui/actions/replay", json={"command": "pause"}).json()
        assert paused["source"]["paused"] is True
        faster = client.post("/ui/actions/replay", json={"command": "speed", "speed": 8}).json()
        assert faster["source"]["speed"] == 8
        restarted = client.post("/ui/actions/replay", json={"command": "restart"}).json()
        assert restarted["source"]["scenario"] == "tiny"


def test_replay_controls_rejected_in_live_mode(scenarios_dir: Path, tmp_path: Path) -> None:
    with make_client(scenarios_dir, tmp_path) as client:
        client.post("/ui/actions/source", json={"mode": "live"})
        response = client.post("/ui/actions/replay", json={"command": "pause"})
        assert response.status_code == 409


def test_unbuilt_web_app_gives_a_hint(scenarios_dir: Path, tmp_path: Path) -> None:
    with make_client(scenarios_dir, tmp_path) as client:
        response = client.get("/cockpit")
        assert response.status_code == 404
        assert "npm run build" in response.json()["detail"]


def test_built_web_app_falls_back_to_index(scenarios_dir: Path, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>index</html>", "utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", "utf-8")
    settings = Settings(scenarios_dir=scenarios_dir, web_dist_dir=dist, initial_mode="replay",
                        initial_scenario="tiny")
    with TestClient(create_app(settings, start_health=False)) as client:
        assert client.get("/explainer").text == "<html>index</html>"
        assert client.get("/assets/app.js").text == "console.log(1)"
        assert client.get("/ui/unknown").status_code == 404


def test_sse_format() -> None:
    bus = EventBus()
    env = bus.publish("demo.stage", {"stage": "sensing"}, ts="2026-12-01T00:00:00.000Z")
    text = format_sse(env)
    assert text.startswith("data: ") and text.endswith("\n\n")
    assert json.loads(text[len("data: "):])["data"]["stage"] == "sensing"
