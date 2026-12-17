"""The editor must accept exactly what the backend accepts, and warn about
combinations that start but do not do what they look like they do."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.infra.config_editor.env_file import EnvDocument
from app.infra.config_editor.validation import RULES, high_risk_changes, validate
from app.infra.settings import Settings


_EXAMPLE = Path(__file__).resolve().parents[1] / "backend" / ".env.example"


def _example() -> dict[str, str | None]:
    return EnvDocument.parse(_EXAMPLE.read_text(encoding="utf-8")).values()


def _codes(candidate: dict[str, str | None], original: dict[str, str | None] | None = None):
    report = validate(candidate, original if original is not None else _example())
    return {issue.code for issue in report.issues}


def test_the_example_is_clean() -> None:
    assert validate(_example(), _example()).issues == ()


def test_an_empty_file_is_clean_because_every_default_is_valid() -> None:
    assert validate({}, {}).ok


def test_field_error_is_attributed_to_its_key() -> None:
    report = validate({**_example(), "TENSION_API_TIMEOUT_MS": "0"}, _example())
    assert [(issue.code, issue.keys) for issue in report.errors] == [
        ("field", ("TENSION_API_TIMEOUT_MS",))
    ]


def test_unparseable_value_is_a_field_error() -> None:
    report = validate({**_example(), "PLAYBACK_OBSERVATION_ENABLED": "tru"}, _example())
    assert [issue.keys for issue in report.errors] == [("PLAYBACK_OBSERVATION_ENABLED",)]


def test_cross_field_error_names_the_fields_involved() -> None:
    report = validate({**_example(), "INTERVENTION_EVALUATION_FIRST_SEC": "70"}, _example())
    (issue,) = report.errors
    assert issue.code == "model"
    assert "INTERVENTION_EVALUATION_FIRST_SEC" in issue.keys
    assert "OBSERVATION_EFFECT_START_SEC" in issue.keys


def test_process_environment_does_not_leak_into_validation(monkeypatch) -> None:
    # Would violate the evaluation-window invariant if it were read.
    monkeypatch.setenv("INTERVENTION_EVALUATION_FIRST_SEC", "10")
    monkeypatch.setenv("TENSION_API_TIMEOUT_MS", "0")
    assert validate(_example(), _example()).ok


@pytest.mark.parametrize(
    "overrides",
    [
        {"INTERVENTION_EVALUATION_FIRST_SEC": "70"},
        {"INTERVENTION_CALM_DOWN_LOW": "3", "INTERVENTION_CALM_DOWN_HIGH": "2"},
        {"LOOP_OWNER_LEASE_TTL_SEC": "20"},
        {"INTERVENTION_EXECUTE_ENABLED": "true"},
        {"INTERVENTION_MAX_ATTEMPTS": "0"},
        {"RECOMMENDER_TIMEOUT_MS": "soon"},
        {"INTERVENTION_EVALUATION_FIRST_SEC": "120"},
    ],
)
def test_editor_and_backend_agree(overrides: dict[str, str], tmp_path: Path) -> None:
    """ "The editor accepts it" must mean "the backend starts with it"."""

    text = EnvDocument.parse(_EXAMPLE.read_text(encoding="utf-8")).with_updates(overrides)
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8", newline="")
    try:
        Settings(_env_file=str(path))  # type: ignore[call-arg]
        backend_ok = True
    except ValidationError:
        backend_ok = False
    assert validate(EnvDocument.parse(text).values(), _example()).ok is backend_ok


_ON = "true"


@pytest.mark.parametrize(
    ("rule", "triggering", "fixed"),
    [
        (
            "loop_without_observation",
            {"INTERVENTION_LOOP_ENABLED": _ON},
            {"INTERVENTION_LOOP_ENABLED": _ON, "PLAYBACK_OBSERVATION_ENABLED": _ON},
        ),
        (
            "rerecommend_without_execute",
            {"INTERVENTION_RERECOMMEND_ENABLED": _ON},
            {
                "INTERVENTION_RERECOMMEND_ENABLED": _ON,
                "INTERVENTION_EXECUTE_ENABLED": _ON,
                "INTERVENTION_LOOP_ENABLED": _ON,
                "PLAYBACK_OBSERVATION_ENABLED": _ON,
            },
        ),
        (
            "forward_without_observation",
            {"OBSERVATION_FORWARD_ENABLED": _ON},
            {"OBSERVATION_FORWARD_ENABLED": _ON, "PLAYBACK_OBSERVATION_ENABLED": _ON},
        ),
        ("takeover_enabled", {"INTERVENTION_OBSERVE_TAKEOVER": _ON}, {}),
        (
            "band_changed_without_rule_version",
            {"INTERVENTION_CALM_DOWN_LOW": "1.2"},
            {"INTERVENTION_CALM_DOWN_LOW": "1.2", "INTERVENTION_TARGET_RULE_VERSION": "band-v2"},
        ),
        (
            "bridge_send_mode",
            {"TENSION_BRIDGE_ENABLED": _ON, "TENSION_BRIDGE_DRY_RUN": "false"},
            {"TENSION_BRIDGE_ENABLED": _ON},
        ),
        (
            "tension_url_mismatch",
            {"OBSERVATION_TENSION_BASE_URL": "http://10.0.0.1:18081"},
            {"TENSION_API_BASE_URL": "http://127.0.0.1:18081/"},  # trailing slash only
        ),
    ],
)
def test_each_rule_fires_and_clears(rule: str, triggering: dict, fixed: dict) -> None:
    assert rule in _codes({**_example(), **triggering})
    assert rule not in _codes({**_example(), **fixed})


def test_every_rule_is_covered_by_the_parametrized_test() -> None:
    covered = {
        "loop_without_observation",
        "rerecommend_without_execute",
        "forward_without_observation",
        "takeover_enabled",
        "band_changed_without_rule_version",
        "bridge_send_mode",
        "tension_url_mismatch",
    }
    assert {rule.id for rule in RULES} == covered


def test_rule_version_rule_compares_against_the_loaded_file() -> None:
    # The file already had a changed band; editing something else is not a
    # band change.
    original = {**_example(), "INTERVENTION_CALM_DOWN_LOW": "1.2"}
    candidate = {**original, "APP_NAME": "dev"}
    assert "band_changed_without_rule_version" not in _codes(candidate, original)


class TestHighRiskChanges:
    def test_leaving_the_fail_closed_default_needs_confirmation(self) -> None:
        assert high_risk_changes({"INTERVENTION_EXECUTE_ENABLED": "true"}) == (
            "INTERVENTION_EXECUTE_ENABLED",
        )
        assert high_risk_changes({"TENSION_BRIDGE_DRY_RUN": "false"}) == ("TENSION_BRIDGE_DRY_RUN",)
        assert high_risk_changes({"OBSERVATION_INCLUDE_UNRECOMMENDED": "true"}) == (
            "OBSERVATION_INCLUDE_UNRECOMMENDED",
        )

    def test_returning_to_the_default_does_not(self) -> None:
        assert high_risk_changes({"INTERVENTION_EXECUTE_ENABLED": "false"}) == ()
        assert high_risk_changes({"TENSION_BRIDGE_DRY_RUN": "true"}) == ()

    def test_normal_fields_never_do(self) -> None:
        assert high_risk_changes({"PLAYBACK_OBSERVATION_ENABLED": "true"}) == ()

    def test_locked_fields_are_not_confirmable(self) -> None:
        assert high_risk_changes({"INTERVENTION_OBSERVE_TAKEOVER": "true"}) == ()
