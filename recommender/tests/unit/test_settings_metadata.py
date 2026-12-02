from __future__ import annotations

import pytest
from pydantic import ValidationError

from tan_recommender.infrastructure.settings import (
    OPENAI_COMPATIBLE_PROVIDERS,
    RecommenderCoreSettings,
)
from tan_recommender.infrastructure.settings_meta import (
    EXTERNAL_ENV_KEYS,
    GROUP_KEYS,
    GROUPS,
    RISKS,
    UI_META_KEY,
    WIDGETS,
    ui,
)


_FIELDS = RecommenderCoreSettings.model_fields


def _meta(name: str) -> dict:
    extra = _FIELDS[name].json_schema_extra
    assert isinstance(extra, dict), f"{name} has no json_schema_extra"
    return extra[UI_META_KEY]


def _env_names(name: str) -> list[str]:
    return list(_FIELDS[name].validation_alias.choices)


@pytest.mark.parametrize("name", sorted(_FIELDS))
def test_every_field_carries_valid_ui_metadata(name: str) -> None:
    meta = _meta(name)

    assert meta["group"] in GROUP_KEYS
    assert meta["widget"] in WIDGETS
    assert meta["risk"] in RISKS
    assert meta["label"].strip()


@pytest.mark.parametrize("name", sorted(_FIELDS))
def test_every_field_is_described(name: str) -> None:
    assert _meta(name).get("help", "").strip(), f"{name} has no help text"


class _OnlyArguments(RecommenderCoreSettings):
    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, **_sources):
        return (init_settings,)


@pytest.mark.parametrize(
    "name", sorted(name for name in _FIELDS if _meta(name).get("examples"))
)
def test_examples_are_valid_values_with_a_note(name: str) -> None:
    for value, note in _meta(name)["examples"]:
        assert note.strip()
        settings = _OnlyArguments(**{_env_names(name)[0]: str(value)})
        assert str(getattr(settings, name)) == str(value) or getattr(settings, name) == value


@pytest.mark.parametrize("name", sorted(_FIELDS))
def test_cross_references_name_existing_fields(name: str) -> None:
    meta = _meta(name)

    for key in ("depends_on", "fallback"):
        target = meta.get(key)
        if target is not None:
            assert target in _FIELDS, f"{name}.{key} -> unknown field {target}"
            assert target != name


@pytest.mark.parametrize("name", sorted(_FIELDS))
def test_secret_widgets_are_flagged_secret(name: str) -> None:
    meta = _meta(name)

    if meta["widget"] in {"secret", "dsn"}:
        assert meta["secret"] is True


@pytest.mark.parametrize("name", sorted(_FIELDS))
def test_select_widgets_list_their_options(name: str) -> None:
    meta = _meta(name)

    if meta["widget"] == "select":
        assert meta.get("options")
        assert _FIELDS[name].default in meta["options"]


def test_every_field_is_addressable_by_env_name() -> None:
    for name in _FIELDS:
        assert _env_names(name), f"{name} has no validation_alias"


def test_env_names_are_unique_across_fields() -> None:
    seen: dict[str, str] = {}
    for name in _FIELDS:
        for env_name in _env_names(name):
            assert env_name not in seen, f"{env_name} used by {seen.get(env_name)} and {name}"
            seen[env_name] = name


def test_every_group_is_used() -> None:
    used = {_meta(name)["group"] for name in _FIELDS}

    assert used == GROUP_KEYS
    assert len(GROUPS) == len(GROUP_KEYS)


def test_external_keys_do_not_shadow_settings_fields() -> None:
    env_names = {env_name for name in _FIELDS for env_name in _env_names(name)}

    assert not env_names & set(EXTERNAL_ENV_KEYS)


def test_ui_rejects_unknown_group_and_widget() -> None:
    with pytest.raises(ValueError, match="group"):
        ui(group="nope", label="x", widget="text")
    with pytest.raises(ValueError, match="widget"):
        ui(group="llm", label="x", widget="nope")  # type: ignore[arg-type]


def test_ui_metadata_is_not_part_of_the_env_contract() -> None:
    settings = RecommenderCoreSettings(_env_file=None, AUDIO_RETRIEVAL_ENABLED="true")

    assert settings.audio_retrieval_enabled is True


@pytest.mark.parametrize(
    "env_name",
    ["AUDIO_RETRIEVAL_AB_TREATMENT_RATIO", "RECOMMENDER_EFFECT_AB_TREATMENT_RATIO"],
)
@pytest.mark.parametrize("value", ["-0.1", "1.5"])
def test_ab_treatment_ratios_are_bounded(env_name: str, value: str) -> None:
    with pytest.raises(ValidationError):
        RecommenderCoreSettings(_env_file=None, **{env_name: value})


def test_lrclib_base_url_is_a_settings_field() -> None:
    settings = RecommenderCoreSettings(_env_file=None, LRCLIB_BASE_URL="http://lrclib.test/api")

    assert settings.lrclib_base_url == "http://lrclib.test/api"


def test_provider_options_match_what_the_factory_accepts() -> None:
    from tan_recommender.infrastructure.ai.factory import _OPENAI_COMPATIBLE_PROVIDERS

    assert set(OPENAI_COMPATIBLE_PROVIDERS) == _OPENAI_COMPATIBLE_PROVIDERS
