"""A-C-01: contract conformance between Pydantic models, JSON Schemas and examples.

These tests use the JSON Schema drafts and example payloads under
``docs/contracts``. ``jsonschema`` is an optional dependency; tests that need
it are skipped (not failed) when it is not installed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.schemas.request_models import (
    MusicDecisionRequest,
    MusicObservationIngestRequest,
    MusicPlaybackExecuteRequest,
)

_CONTRACTS = Path(__file__).resolve().parents[1] / "docs" / "contracts"
_EXAMPLES = _CONTRACTS / "examples"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# --- JSON Schema validation (requires jsonschema) ---------------------------

# (schema file, example file, should_pass)
_SCHEMA_CASES = [
    ("music_decision_request.schema.json", "music_decision_request.valid.json", True),
    ("music_decision_request.schema.json", "music_decision_request.invalid.json", False),
    ("music_decision_response.schema.json", "music_decision_response.valid.json", True),
    (
        "music_playback_execute_request.schema.json",
        "music_playback_execute_request.valid.json",
        True,
    ),
    (
        "music_playback_execute_response.schema.json",
        "music_playback_execute_response.valid.json",
        True,
    ),
    (
        "music_observation_ingest_request.schema.json",
        "music_observation_ingest_request.valid.json",
        True,
    ),
    (
        "music_observation_ingest_response.schema.json",
        "music_observation_ingest_response.valid.json",
        True,
    ),
    ("music_error_response.schema.json", "music_error_response.valid.json", True),
]


@pytest.mark.parametrize(("schema_file", "example_file", "should_pass"), _SCHEMA_CASES)
def test_examples_match_schema(schema_file: str, example_file: str, should_pass: bool) -> None:
    jsonschema = pytest.importorskip("jsonschema")

    schema_path = _CONTRACTS / schema_file
    example_path = _EXAMPLES / example_file
    if not schema_path.exists() or not example_path.exists():
        pytest.skip(f"missing contract file: {schema_file} / {example_file}")

    schema = _load(schema_path)
    instance = _load(example_path)

    if should_pass:
        jsonschema.validate(instance=instance, schema=schema)
    else:
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(instance=instance, schema=schema)


# --- Pydantic <-> example conformance (no external dependency) --------------

def test_pydantic_parses_valid_decision_request() -> None:
    instance = _load(_EXAMPLES / "music_decision_request.valid.json")
    model = MusicDecisionRequest.model_validate(instance)
    assert model.intent == "music_mood_regulation"
    assert model.event_type == "stress_high"


def test_pydantic_rejects_invalid_decision_request() -> None:
    from pydantic import ValidationError

    instance = _load(_EXAMPLES / "music_decision_request.invalid.json")
    with pytest.raises(ValidationError):
        MusicDecisionRequest.model_validate(instance)


def test_pydantic_parses_valid_playback_request() -> None:
    instance = _load(_EXAMPLES / "music_playback_execute_request.valid.json")
    model = MusicPlaybackExecuteRequest.model_validate(instance)
    assert model.action in {"play", "pause", "switch"}


def test_pydantic_parses_valid_observation_request() -> None:
    instance = _load(_EXAMPLES / "music_observation_ingest_request.valid.json")
    model = MusicObservationIngestRequest.model_validate(instance)
    assert model.observe_at_sec in {30, 120}
