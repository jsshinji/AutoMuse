"""UI metadata attached to settings fields.

The settings editor (``tools/settings_ui.py``) renders its form from the
settings classes themselves, so this metadata lives on the fields instead of in
a separate file that would drift from them. Only structural facts belong here;
human-readable text is in ``app/infra/config_editor/locales/``.

Usage::

    intervention_execute_enabled: Annotated[bool, Ui("run_mode", risk="high")] = False

pydantic keeps unknown ``Annotated`` metadata on ``FieldInfo.metadata`` and
otherwise ignores it, so this has no effect on parsing or validation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


Tier = Literal["switch", "tuning", "connection", "secret", "internal"]
Risk = Literal["normal", "caution", "high"]
Process = Literal["backend", "tension_bridge", "fusion_probe"]


@dataclass(frozen=True)
class Ui:
    group: str
    # switch: always visible. tuning: folded under "advanced". connection: URLs
    # and timeouts. secret: never echoed back. internal: hidden by default.
    tier: Tier = "tuning"
    # high: a change away from the fail-closed default needs explicit
    # confirmation before saving.
    risk: Risk = "normal"
    # Other switches this one depends on, by field name.
    requires: tuple[str, ...] = ()
    # Processes that must be restarted for a change to take effect. Empty means
    # "whichever process reads the declaring settings class".
    restart: tuple[Process, ...] = ()
    # The value still awaits business sign-off.
    pending_signoff: bool = False
    # Read-only in the UI; the value is the locale key of the reason. Unlocking
    # is a code change, never a UI action.
    locked: str | None = None
