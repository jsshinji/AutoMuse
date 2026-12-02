from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from dotenv import dotenv_values

from tan_recommender.infrastructure.settings import RecommenderCoreSettings, get_project_root
from tan_recommender.infrastructure.settings_meta import EXTERNAL_ENV_KEYS


_ROOT = get_project_root()


class _OnlyArguments(RecommenderCoreSettings):
    """Validates exactly the given values: no process env, no .env."""

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, **_sources):
        return (init_settings,)


def _generator():
    spec = importlib.util.spec_from_file_location(
        "gen_env_example", _ROOT / "scripts" / "gen_env_example.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _known_env_names() -> set[str]:
    names = {
        env.upper()
        for info in RecommenderCoreSettings.model_fields.values()
        for env in info.validation_alias.choices
    }
    return names | {key.upper() for key in EXTERNAL_ENV_KEYS}


def test_env_example_is_up_to_date() -> None:
    committed = (_ROOT / ".env.example").read_text(encoding="utf-8").replace("\r\n", "\n")

    assert committed == _generator().render(), (
        ".env.example is stale; run: uv run python scripts/gen_env_example.py"
    )


def test_env_example_lists_every_setting_and_sets_none() -> None:
    text = (_ROOT / ".env.example").read_text(encoding="utf-8")

    assert dotenv_values(_ROOT / ".env.example") == {}
    for info in RecommenderCoreSettings.model_fields.values():
        assert f"# {info.validation_alias.choices[0]}=" in text


@pytest.mark.parametrize(
    "path", sorted(_ROOT.glob(".env.*.example")), ids=lambda path: path.name
)
def test_curated_examples_only_use_known_keys(path: Path) -> None:
    unknown = {key for key in dotenv_values(path) if key.upper() not in _known_env_names()}

    assert not unknown, f"{path.name} sets keys the recommender does not read: {sorted(unknown)}"


@pytest.mark.parametrize(
    "path", sorted(_ROOT.glob(".env.*.example")), ids=lambda path: path.name
)
def test_curated_examples_validate(path: Path) -> None:
    values = {key: value for key, value in dotenv_values(path).items() if value is not None}

    _OnlyArguments(**values)
