from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# UI/server/src/tan_ui/settings.py -> UI/
_UI_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime settings. Every key can be overridden with a ``UI_`` env var or ``.env``."""

    model_config = SettingsConfigDict(env_prefix="UI_", env_file=".env", extra="ignore")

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

    # What the bus is attached to at startup.
    initial_mode: Literal["live", "replay"] = "live"
    initial_scenario: str | None = None
    default_replay_speed: float = 4.0

    scenarios_dir: Path = _UI_ROOT / "scenarios"
    web_dist_dir: Path = _UI_ROOT / "web" / "dist"


@lru_cache
def get_settings() -> Settings:
    return Settings()
