from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.integrations.tension_config import (
    TensionBridgeSettings,
    TensionConfigError,
    TensionDriverContextConfig,
    load_tension_driver_context,
)


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLE_CONFIG = (
    _PROJECT_ROOT / "backend" / "config" / "tension_driver_context.example.json"
)


def _example_payload() -> dict:
    return json.loads(_EXAMPLE_CONFIG.read_text(encoding="utf-8"))


def test_example_driver_context_loads_and_is_fail_closed() -> None:
    context = load_tension_driver_context(_EXAMPLE_CONFIG)

    assert context.driver_id == "driver_001"
    assert context.fusion_to_stress == {}
    assert context.decision_policy.execution_mode == "recommend_only"
    assert context.decision_policy.autoplay_allowed is False

    with pytest.raises(TensionConfigError):
        context.validate_send_ready()


def test_complete_monotonic_mapping_can_be_send_ready() -> None:
    payload = _example_payload()
    payload["fusion_to_stress"] = {
        "1": 0.0,
        "2": 0.25,
        "3": 0.5,
        "4": 0.75,
        "5": 1.0,
    }
    payload["trigger_policy"]["enter_fusion_level"] = 4
    payload["trigger_policy"]["exit_fusion_level"] = 2

    context = TensionDriverContextConfig.model_validate(payload)
    context.validate_send_ready()

    assert context.fusion_to_stress[4] == 0.75


def test_send_ready_rejects_entry_level_below_decision_stress_threshold() -> None:
    payload = _example_payload()
    payload["fusion_to_stress"] = {
        "1": 0.0,
        "2": 0.1,
        "3": 0.2,
        "4": 0.5,
        "5": 1.0,
    }
    payload["trigger_policy"]["enter_fusion_level"] = 4
    payload["trigger_policy"]["exit_fusion_level"] = 2
    context = TensionDriverContextConfig.model_validate(payload)

    with pytest.raises(TensionConfigError, match="0.6 or greater"):
        context.validate_send_ready()


def test_partial_mapping_is_rejected_at_load_time() -> None:
    payload = _example_payload()
    payload["fusion_to_stress"] = {"1": 0.2}

    with pytest.raises(ValueError, match="exactly levels 1 through 5"):
        TensionDriverContextConfig.model_validate(payload)


def test_non_monotonic_mapping_is_rejected() -> None:
    payload = _example_payload()
    payload["fusion_to_stress"] = {
        "1": 0.2,
        "2": 0.4,
        "3": 0.3,
        "4": 0.8,
        "5": 1.0,
    }

    with pytest.raises(ValueError, match="monotonically"):
        TensionDriverContextConfig.model_validate(payload)


def test_invalid_hysteresis_is_rejected() -> None:
    payload = _example_payload()
    payload["trigger_policy"]["enter_fusion_level"] = 3
    payload["trigger_policy"]["exit_fusion_level"] = 3

    with pytest.raises(ValueError, match="lower than"):
        TensionDriverContextConfig.model_validate(payload)


def test_missing_context_file_raises_controlled_error(tmp_path: Path) -> None:
    with pytest.raises(TensionConfigError, match="not found"):
        load_tension_driver_context(tmp_path / "missing.json")


def test_bridge_settings_have_safe_defaults() -> None:
    settings = TensionBridgeSettings(_env_file=None)

    assert settings.tension_bridge_enabled is False
    assert settings.tension_bridge_dry_run is True
    assert settings.tension_max_acceptable_age_sec == 15
    assert str(settings.tension_api_base_url).rstrip("/") == "http://127.0.0.1:18081"


def test_bridge_settings_read_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TENSION_API_TIMEOUT_MS", "3500")
    monkeypatch.setenv("TENSION_POLL_INTERVAL_SEC", "2.5")

    settings = TensionBridgeSettings(_env_file=None)

    assert settings.tension_api_timeout_ms == 3500
    assert settings.tension_poll_interval_sec == 2.5
