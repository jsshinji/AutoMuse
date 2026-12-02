"""Three layers of checks on a candidate ``.env``.

1. Field: pydantic types and bounds.
2. Cross-field: the settings classes' own model validators.
3. Run-time warnings: combinations that start fine but do not do what they
   look like they do (docs/guides/intervention_operation_guide_jp.md,
   "依存関係の実際の実装"). These are data in :data:`RULES`, each with a test.

Layers 1 and 2 construct the real settings classes, so "the editor accepts it"
means "the backend starts with it".
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import ValidationError

from app.infra.config_editor import catalog


Severity = Literal["error", "warning"]


@dataclass(frozen=True)
class Issue:
    severity: Severity
    # "field" / "model" for layers 1-2, else a RULES id (also its locale key).
    code: str
    keys: tuple[str, ...]
    # pydantic's own message for layers 1-2; left untranslated on purpose so it
    # cannot go stale when the validator's wording changes.
    detail: str | None = None


@dataclass(frozen=True)
class Report:
    issues: tuple[Issue, ...] = field(default_factory=tuple)

    @property
    def errors(self) -> tuple[Issue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "error")

    @property
    def warnings(self) -> tuple[Issue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "warning")

    @property
    def ok(self) -> bool:
        return not self.errors


Values = Mapping[str, Any]  # field name -> typed value


@dataclass(frozen=True)
class Rule:
    id: str
    keys: tuple[str, ...]
    applies: Callable[[Values, Values], bool]  # (candidate, original)


def _url(value: Any) -> str:
    return str(value or "").rstrip("/")


_BANDS = (
    "intervention_calm_down_low",
    "intervention_calm_down_high",
    "intervention_refresh_up_low",
    "intervention_refresh_up_high",
)

RULES: tuple[Rule, ...] = (
    Rule(
        "loop_without_observation",
        ("INTERVENTION_LOOP_ENABLED", "PLAYBACK_OBSERVATION_ENABLED"),
        lambda new, _: new["intervention_loop_enabled"] and not new["playback_observation_enabled"],
    ),
    Rule(
        "rerecommend_without_execute",
        ("INTERVENTION_RERECOMMEND_ENABLED", "INTERVENTION_EXECUTE_ENABLED"),
        lambda new, _: (
            new["intervention_rerecommend_enabled"] and not new["intervention_execute_enabled"]
        ),
    ),
    Rule(
        "forward_without_observation",
        ("OBSERVATION_FORWARD_ENABLED", "PLAYBACK_OBSERVATION_ENABLED"),
        lambda new, _: (
            new["observation_forward_enabled"] and not new["playback_observation_enabled"]
        ),
    ),
    Rule(
        "takeover_enabled",
        ("INTERVENTION_OBSERVE_TAKEOVER",),
        lambda new, _: bool(new["intervention_observe_takeover"]),
    ),
    Rule(
        "band_changed_without_rule_version",
        (*(name.upper() for name in _BANDS), "INTERVENTION_TARGET_RULE_VERSION"),
        lambda new, old: (
            any(new[name] != old[name] for name in _BANDS)
            and new["intervention_target_rule_version"] == old["intervention_target_rule_version"]
        ),
    ),
    Rule(
        "bridge_send_mode",
        ("TENSION_BRIDGE_ENABLED", "TENSION_BRIDGE_DRY_RUN"),
        lambda new, _: new["tension_bridge_enabled"] and not new["tension_bridge_dry_run"],
    ),
    Rule(
        "tension_url_mismatch",
        ("OBSERVATION_TENSION_BASE_URL", "TENSION_API_BASE_URL"),
        lambda new, _: (
            _url(new["observation_tension_base_url"]) != _url(new["tension_api_base_url"])
        ),
    ),
)


def typed_values(raw: Mapping[str, str | None]) -> dict[str, Any]:
    """Field name -> value for the rules. A value that does not parse counts
    as its default here; layer 1 reports it separately."""

    result: dict[str, Any] = {}
    for spec in catalog.fields():
        try:
            result[spec.name] = spec.coerce(raw.get(spec.key))
        except ValidationError:
            result[spec.name] = spec.default
    return result


def _construct(owner: type, raw: Mapping[str, str | None]) -> list[Issue]:
    specs = [spec for spec in catalog.fields() if spec.owner is owner]
    names = {spec.name for spec in specs}
    # Every field is passed explicitly: init arguments outrank environment
    # variables, and a field left out would be filled from this process's
    # environment, validating something other than the file.
    kwargs: dict[str, Any] = {}
    for spec in specs:
        value = raw.get(spec.key)
        kwargs[spec.name] = spec.default if value is None else value
    try:
        owner(_env_file=None, **kwargs)
    except ValidationError as exc:
        issues: list[Issue] = []
        for error in exc.errors(include_url=False):
            location = error.get("loc") or ()
            message = str(error.get("msg", ""))
            if location and location[0] in names:
                issues.append(Issue("error", "field", (str(location[0]).upper(),), message))
            else:
                mentioned = tuple(name.upper() for name in sorted(names) if name in message)
                issues.append(Issue("error", "model", mentioned, message))
        return issues
    return []


def validate(candidate: Mapping[str, str | None], original: Mapping[str, str | None]) -> Report:
    """Check ``candidate`` (upper-case key -> raw value) against every layer.

    ``original`` is the file as loaded; rules about what changed compare
    against it.
    """

    issues: list[Issue] = []
    for owner in catalog.SETTINGS_CLASSES:
        issues.extend(_construct(owner, candidate))

    new, old = typed_values(candidate), typed_values(original)
    for rule in RULES:
        if rule.applies(new, old):
            issues.append(Issue("warning", rule.id, rule.keys))
    return Report(tuple(issues))


def high_risk_changes(changes: Mapping[str, str]) -> tuple[str, ...]:
    """Changed high-risk keys whose new value leaves the fail-closed default.

    Turning a high-risk switch back to its default never needs confirmation,
    and neither does a save that leaves an already-risky value alone.
    """

    risky: list[str] = []
    for key, raw in changes.items():
        spec = catalog.by_key().get(key)
        if spec is None or spec.ui.risk != "high" or spec.is_locked:
            continue
        try:
            value = spec.coerce(raw)
        except ValidationError:
            continue  # layer 1 blocks the save anyway
        if value != spec.default:
            risky.append(key)
    return tuple(risky)
