"""``.env.example`` must stay in step with ``Settings``.

Adding a field to ``Settings`` and forgetting the example file is silent: the
code keeps working on defaults, and the omission only surfaces when someone
deploys from the example and cannot find the switch they were told to set. That
happened with the whole ``INTERVENTION_*`` block, which is why this exists.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.infra.settings import Settings
from app.integrations.tension_config import TensionBridgeSettings


# The example file serves both settings classes: the backend reads Settings,
# and the standalone tension bridge process reads TensionBridgeSettings.
_SETTINGS_CLASSES = (Settings, TensionBridgeSettings)


def _all_fields() -> dict[str, type]:
    """Field name -> the class that declares it."""

    fields: dict[str, type] = {}
    for cls in _SETTINGS_CLASSES:
        for name in cls.model_fields:
            fields.setdefault(name, cls)
    return fields


_ENV_EXAMPLE = Path(__file__).resolve().parents[1] / "backend" / ".env.example"

# Keys whose example value intentionally differs from the code default.
# Each needs a reason, so an accidental divergence cannot hide in here.
_ALLOWED_DIVERGENCE: set[str] = set()


def _env_pairs() -> dict[str, str]:
    text = _ENV_EXAMPLE.read_text(encoding="utf-8")
    return dict(re.findall(r"^([A-Z][A-Z0-9_]*)=(.*)$", text, re.M))


def _normalise(value: object) -> str:
    """Compare by meaning, not by spelling.

    ``5`` and ``5.0`` are the same float, and an unset optional string is
    written as an empty value rather than the word ``None``.
    """

    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value).strip()
    try:
        return repr(float(text))
    except ValueError:
        # pydantic's URL types round-trip with a trailing slash the example
        # file does not write, and Path renders with the host separator, so a
        # relative path would compare unequal on Windows alone.
        return text.replace("\\", "/").rstrip("/")


def test_every_setting_appears_in_env_example() -> None:
    env = _env_pairs()
    missing = sorted(
        name.upper() for name in _all_fields() if name.upper() not in env
    )
    assert missing == [], (
        "these Settings fields have no entry in backend/.env.example: " f"{missing}"
    )


def test_env_example_has_no_unknown_keys() -> None:
    """A stale key is as misleading as a missing one -- it looks configurable."""

    known = {name.upper() for name in _all_fields()}
    unknown = sorted(key for key in _env_pairs() if key not in known)
    assert unknown == [], f"backend/.env.example sets keys Settings does not read: {unknown}"


@pytest.mark.parametrize("name", sorted(_all_fields()))
def test_env_example_value_matches_the_default(name: str) -> None:
    key = name.upper()
    if key in _ALLOWED_DIVERGENCE:
        pytest.skip(f"{key} diverges on purpose; see _ALLOWED_DIVERGENCE")

    env = _env_pairs()
    if key not in env:
        pytest.skip("covered by test_every_setting_appears_in_env_example")

    owner = _all_fields()[name]
    default = getattr(owner(_env_file=None), name)  # type: ignore[call-arg]
    assert _normalise(env[key]) == _normalise(default), (
        f"{key} in .env.example is {env[key]!r} but the Settings default is {default!r}"
    )


def test_the_two_dangerous_switches_are_off_in_the_example() -> None:
    """Copying the example must never turn on biometric collection or the loop.

    INTERVENTION_OBSERVE_TAKEOVER in particular is gated on a privacy review.
    """

    env = _env_pairs()
    assert env["PLAYBACK_OBSERVATION_ENABLED"] == "false"
    assert env["INTERVENTION_LOOP_ENABLED"] == "false"
    assert env["INTERVENTION_OBSERVE_TAKEOVER"] == "false"
    assert env["OBSERVATION_INCLUDE_UNRECOMMENDED"] == "false"


def test_the_example_satisfies_the_evaluation_window_invariant() -> None:
    env = _env_pairs()
    first = float(env["INTERVENTION_EVALUATION_FIRST_SEC"])
    window = float(env["INTERVENTION_EVALUATION_WINDOW_SEC"])
    effect_start = float(env["OBSERVATION_EFFECT_START_SEC"])

    assert first - window >= effect_start


@pytest.mark.parametrize("cls", _SETTINGS_CLASSES, ids=lambda c: c.__name__)
def test_the_example_is_a_configuration_that_actually_loads(cls: type) -> None:
    """The strongest form of the check: copying the example and starting the
    service must work, not merely look right. Settings validates the evaluation
    window at construction, so a bad example fails here."""

    cls(_env_file=str(_ENV_EXAMPLE))  # type: ignore[call-arg]
