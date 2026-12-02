"""The run modes of docs/guides/intervention_operation_guide_jp.md section 1.

A preset sets only the four switches of the dependency chain. It never touches
tuning values, ``OBSERVATION_FORWARD_ENABLED`` (an independent switch) or a
locked field.
"""

from __future__ import annotations

from collections.abc import Mapping


MODE_SWITCHES: tuple[str, ...] = (
    "playback_observation_enabled",
    "intervention_loop_enabled",
    "intervention_execute_enabled",
    "intervention_rerecommend_enabled",
)

PRESETS: dict[str, tuple[bool, bool, bool, bool]] = {
    "default_demo": (False, False, False, False),
    "observation_only": (True, False, False, False),
    "phase_a_shadow": (True, True, False, False),
    "phase_b_execute": (True, True, True, False),
    "phase_c_rerecommend": (True, True, True, True),
}

# Presets that issue real playback commands.
EXECUTING_PRESETS: frozenset[str] = frozenset({"phase_b_execute", "phase_c_rerecommend"})


def preset_switches(name: str) -> dict[str, bool]:
    return dict(zip(MODE_SWITCHES, PRESETS[name], strict=True))


def detect_mode(switches: Mapping[str, bool]) -> str | None:
    """The preset these switch values match, or ``None`` for a combination
    that is in no row of the table -- and so will not behave as intended."""

    current = tuple(bool(switches.get(name, False)) for name in MODE_SWITCHES)
    for name, values in PRESETS.items():
        if values == current:
            return name
    return None
