from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# UI/server/src/tan_ui/settings.py -> UI/server/ and UI/
_SERVER_ROOT = Path(__file__).resolve().parents[2]
_UI_ROOT = _SERVER_ROOT.parent


class Settings(BaseSettings):
    """Runtime settings. Every key can be overridden with a ``UI_`` env var or ``.env``."""

    # UI/server/.env wherever the process starts, never another service's .env.
    model_config = SettingsConfigDict(
        env_prefix="UI_", env_file=_SERVER_ROOT / ".env", extra="ignore"
    )

    host: str = "127.0.0.1"
    port: int = 17870

    tension_base_url: str = "http://127.0.0.1:18081"
    mimamori_base_url: str = "http://127.0.0.1:18080"
    mimamori_api_prefix: str = "/poc/music"
    recommender_base_url: str = "http://127.0.0.1:18090"
    # Polls of TAN_tension and the /healthz checks.
    http_timeout_ms: int = 2000
    # Everything else sent to mimamori. Its answers wait on the recommender, the
    # database and the Spotify Web API; without a database an ingest takes ~8 s.
    mimamori_timeout_ms: int = 15000

    # Whose Spotify login and preferences the cockpit uses (mimamori's default).
    driver_id: str = "driver_001"

    tension_poll_sec: float = 1.0
    mimamori_poll_sec: float = 2.0
    health_poll_sec: float = 10.0

    # How much Fusion history the explainer timeline keeps.
    fusion_history_sec: float = 1200.0

    # What the bus is attached to at startup. "attract" switches the attract loop
    # on and starts it at once (script B, 04-demo-mode §2.2).
    initial_mode: Literal["live", "replay", "attract"] = "live"
    initial_scenario: str | None = None
    default_replay_speed: float = 4.0

    # Attract loop (03-screens §5). Off until the operator (or the start script)
    # switches it on.
    attract_enabled: bool = False
    # Live time without a new decision or an active intervention before it starts.
    attract_idle_sec: float = 60.0
    # Comma-separated scenario ids; empty means every valid scenario in scenarios_dir.
    attract_scenarios: str = ""
    # None plays each scenario at its own default_speed.
    attract_speed: float | None = None
    # Leave the loop when TAN_tension reports "valid" for attract_presence_sec.
    attract_auto_exit: bool = True
    attract_presence_sec: float = 5.0

    # Recorder (04-demo-mode §4). Recording always starts off; set this to false
    # where nobody may record at all (an exhibition without a consent process).
    recording_allowed: bool = True
    recording_max_sec: float = 1800.0

    scenarios_dir: Path = _UI_ROOT / "scenarios"
    web_dist_dir: Path = _UI_ROOT / "web" / "dist"

    @property
    def recordings_dir(self) -> Path:
        return self.scenarios_dir / "recorded"

    @property
    def attract_scenario_ids(self) -> list[str]:
        return [s.strip() for s in self.attract_scenarios.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
