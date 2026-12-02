"""Drift guards for the settings editor.

Adding a setting and forgetting its UI metadata or one language's text fails
here instead of showing up as a raw key name in someone's browser. The
``.env.example`` side of the same promise is test_env_example_parity.py.
"""

from __future__ import annotations

import re
import string

import pytest

from app.infra.config_editor import catalog, i18n
from app.infra.config_editor.presets import MODE_SWITCHES, PRESETS
from app.infra.config_editor.validation import RULES


_NAMES = {spec.name for spec in catalog.fields()}


def test_every_field_has_metadata_and_a_known_group() -> None:
    # catalog.fields() raises on a field without Ui metadata.
    for spec in catalog.fields():
        assert spec.ui.group in catalog.GROUP_ORDER, spec.name
    assert {spec.ui.group for spec in catalog.fields()} == set(catalog.GROUP_ORDER)


def test_requires_names_real_fields() -> None:
    for spec in catalog.fields():
        for required in spec.ui.requires:
            assert required in _NAMES, f"{spec.name} requires unknown {required}"


def test_mode_switches_are_run_mode_switches() -> None:
    for name in MODE_SWITCHES:
        spec = catalog.by_name(name)
        assert spec.ui.group == "run_mode" and spec.kind == "bool"


def test_takeover_stays_locked_until_the_privacy_review() -> None:
    """Unlocking is a deliberate code change that must link the review record.
    If this fails, check that the review has actually cleared it."""

    assert catalog.by_name("intervention_observe_takeover").ui.locked == "privacy_review"


def test_secrets_are_marked() -> None:
    secrets = {spec.name for spec in catalog.fields() if spec.is_secret}
    assert secrets == {"spotify_token", "spotify_client_secret"}


def test_retired_keys_are_not_live_fields() -> None:
    assert set(catalog.RETIRED_KEYS).isdisjoint(catalog.by_key())


def test_restart_targets_are_declared_for_every_field() -> None:
    for spec in catalog.fields():
        assert spec.restart, spec.name


def _required_paths() -> list[str]:
    paths = [f"field.{name}.label" for name in sorted(_NAMES)]
    paths += [f"group.{group}" for group in catalog.GROUP_ORDER]
    paths += [f"preset.{name}" for name in PRESETS]
    paths += [f"rule.{rule.id}" for rule in RULES]
    paths += [f"lock.{spec.ui.locked}" for spec in catalog.fields() if spec.ui.locked]
    paths += [f"retired.{reason}" for reason in catalog.RETIRED_KEYS.values()]
    paths += [
        f"process.{process}"
        for process in sorted({p for spec in catalog.fields() for p in spec.restart})
    ]
    return paths


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_every_text_exists_in_every_language(language: str) -> None:
    missing = [path for path in _required_paths() if not i18n.has(language, path)]
    assert missing == [], f"{language} is missing {missing}"


def _flatten(tree: dict, prefix: str = "") -> dict[str, str]:
    result: dict[str, str] = {}
    for key, value in tree.items():
        path = f"{prefix}{key}"
        if isinstance(value, dict):
            result.update(_flatten(value, f"{path}."))
        else:
            result[path] = value
    return result


def _placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_languages_have_the_same_keys_and_placeholders() -> None:
    reference = _flatten(i18n.catalog(i18n.DEFAULT_LANGUAGE))
    for language in i18n.LANGUAGES:
        other = _flatten(i18n.catalog(language))
        assert set(other) == set(reference), language
        for path, text in reference.items():
            assert _placeholders(other[path]) == _placeholders(text), f"{language} {path}"


def test_no_text_for_fields_that_no_longer_exist() -> None:
    for language in i18n.LANGUAGES:
        stale = set(i18n.catalog(language)["field"]) - _NAMES
        assert stale == set(), f"{language} has text for removed fields {stale}"


def test_ui_code_uses_only_existing_ui_keys() -> None:
    from pathlib import Path

    source = (Path(catalog.__file__).parents[3] / "tools" / "settings_ui.py").read_text(
        encoding="utf-8"
    )
    used = set(re.findall(r"""['"](ui\.[a-z_]+)['"]""", source))
    assert used, "pattern no longer matches the UI source"
    missing = sorted(path for path in used if not i18n.has(i18n.DEFAULT_LANGUAGE, path))
    assert missing == []


class TestTranslate:
    def test_default_is_japanese(self) -> None:
        assert i18n.DEFAULT_LANGUAGE == "ja"
        assert i18n.t("xx", "ui.save") == i18n.t("ja", "ui.save")

    def test_missing_key_falls_back_to_the_key(self) -> None:
        assert i18n.t("en", "ui.does_not_exist") == "ui.does_not_exist"

    def test_parameters_named_like_the_path_argument(self) -> None:
        assert "x.env" in i18n.t("en", "ui.backup", path="x.env")

    def test_note_is_optional(self) -> None:
        assert i18n.field_note("en", "redis_url") is None
        assert i18n.field_note("en", "intervention_execute_enabled")
