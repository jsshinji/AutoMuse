from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError

from app.schemas.tension_models import TensionDriverState


_CONTRACT_ROOT = (
    Path(__file__).resolve().parents[1] / "docs" / "contracts" / "tension" / "v1"
)
_SCHEMA_PATH = _CONTRACT_ROOT / "tension_driver_state_v1.schema.json"
_EXAMPLES = _CONTRACT_ROOT / "examples"
_EXAMPLE_PATHS = sorted(_EXAMPLES.glob("tension_driver_state_v1.*.json"))


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _valid_payload() -> dict:
    return _load(_EXAMPLES / "tension_driver_state_v1.valid.json")


def test_vendored_schema_is_valid_draft_2020_12() -> None:
    Draft202012Validator.check_schema(_load(_SCHEMA_PATH))


@pytest.mark.parametrize("example_path", _EXAMPLE_PATHS, ids=lambda path: path.stem)
def test_frozen_examples_match_json_schema(example_path: Path) -> None:
    validator = Draft202012Validator(
        _load(_SCHEMA_PATH),
        format_checker=FormatChecker(),
    )
    errors = list(validator.iter_errors(_load(example_path)))
    assert errors == []


@pytest.mark.parametrize("example_path", _EXAMPLE_PATHS, ids=lambda path: path.stem)
def test_frozen_examples_match_pydantic_model(example_path: Path) -> None:
    state = TensionDriverState.model_validate(_load(example_path))
    assert state.schema_version == "1.0"
    assert state.source == "TAN_tension"


@pytest.mark.parametrize("invalid_level", [0, 6, 3.0, "3"])
def test_pydantic_rejects_invalid_or_non_integer_fusion_levels(
    invalid_level: object,
) -> None:
    payload = _valid_payload()
    payload["measurement"]["fusion"]["level"] = invalid_level

    with pytest.raises(ValidationError):
        TensionDriverState.model_validate(payload)


def test_pydantic_rejects_unknown_schema_version() -> None:
    payload = _valid_payload()
    payload["schema_version"] = "2.0"

    with pytest.raises(ValidationError):
        TensionDriverState.model_validate(payload)


def test_pydantic_rejects_extra_fields() -> None:
    payload = _valid_payload()
    payload["unexpected"] = True

    with pytest.raises(ValidationError):
        TensionDriverState.model_validate(payload)


def test_pydantic_rejects_boolean_for_integer_source_fields() -> None:
    payload = _valid_payload()
    payload["quality"]["au"]["success"] = True

    with pytest.raises(ValidationError):
        TensionDriverState.model_validate(payload)


def test_pydantic_rejects_non_z_timestamp() -> None:
    payload = _valid_payload()
    payload["freshness"]["server_time_utc"] = "2026-07-25T18:30:17+09:00"

    with pytest.raises(ValidationError):
        TensionDriverState.model_validate(payload)


def test_pydantic_rejects_valid_fusion_with_invalid_rri() -> None:
    payload = copy.deepcopy(_valid_payload())
    payload["quality"]["rri"]["valid"] = False
    payload["measurement"]["rri"]["value"] = None
    payload["measurement"]["rri"]["level"] = None

    with pytest.raises(ValidationError):
        TensionDriverState.model_validate(payload)
