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
from app.schemas.response_models import (
    Decision,
    MusicDecisionResponse,
    MusicStrategy,
    PlaybackAction,
    Recommendation,
    ToolCallTrace,
    Trace,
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


# --- Real model dumps against the JSON Schema (requires jsonschema) ---------
#
# The example files are hand-written, so they cannot catch drift between the
# schema and the Pydantic model. These cases build real responses and validate
# what the API would actually serialise (``model_dump(mode="json")``, which is
# what FastAPI emits for ``response_model=MusicDecisionResponse``). A field
# added to the model but not the schema fails here, because every object in the
# schema sets ``additionalProperties: false``.


def _decision_response_every_optional_filled() -> MusicDecisionResponse:
    return MusicDecisionResponse(
        context_id="ctx-contract-full",
        decision=Decision(
            target_effect="calm_down",
            reason=["stress score is elevated"],
            confidence=0.84,
        ),
        music_strategy=MusicStrategy(
            tempo_bpm_range=(60, 85),
            energy_level="low",
            valence="positive",
            genre_bias=["jazz"],
            avoid=["hard_metal"],
        ),
        recommendations=[
            Recommendation(
                track_id="spotify:track:001",
                title="Evening Drive",
                artist="artist_a",
                album="Night Roads",
                image_url="https://i.scdn.co/image/example-cover-001",
                external_url="https://open.spotify.com/track/001",
                why="low tempo and familiar style",
            )
        ],
        playback_action=PlaybackAction(
            action="play",
            autoplay=True,
            device_id="device_01",
            track_id="spotify:track:001",
        ),
        degraded=True,
        trace=Trace(
            rule_hits=["stress_high"],
            tool_calls=[ToolCallTrace(name="recommender.rerank", status="ok", latency_ms=220)],
        ),
    )


def _decision_response_optionals_left_unset() -> MusicDecisionResponse:
    """Optional fields at their defaults: they serialise as ``null``, not absent."""
    return MusicDecisionResponse(
        context_id="ctx-contract-min",
        decision=Decision(target_effect="refresh_up", reason=["fallback"], confidence=0.5),
        music_strategy=MusicStrategy(
            tempo_bpm_range=(90, 120), energy_level="medium", valence="neutral"
        ),
        recommendations=[
            Recommendation(
                track_id="spotify:track:002",
                title="Morning Lane",
                artist="artist_b",
                why="upbeat",
            )
        ],
        playback_action=PlaybackAction(action="none", autoplay=False),
        trace=Trace(tool_calls=[ToolCallTrace(name="recommender.rerank", status="error")]),
    )


@pytest.mark.parametrize(
    "build",
    [
        _decision_response_every_optional_filled,
        _decision_response_optionals_left_unset,
        lambda: _decision_response_optionals_left_unset().model_copy(update={"trace": None}),
    ],
    ids=["every_optional_filled", "optionals_left_unset", "trace_null"],
)
def test_decision_response_model_dump_matches_schema(build) -> None:
    jsonschema = pytest.importorskip("jsonschema")

    schema = _load(_CONTRACTS / "music_decision_response.schema.json")
    instance = build().model_dump(mode="json")

    jsonschema.validate(instance=instance, schema=schema)


def test_decision_response_full_dump_sets_every_field() -> None:
    """Guard the builder above: if the model grows a field, fill it there too."""

    def unset(model, path: str) -> list[str]:
        missing = [f"{path}.{name}" for name in type(model).model_fields
                   if getattr(model, name) is None]
        for name in type(model).model_fields:
            value = getattr(model, name)
            values = value if isinstance(value, list) else [value]
            for item in values:
                if hasattr(type(item), "model_fields"):
                    missing += unset(item, f"{path}.{name}")
        return missing

    assert unset(_decision_response_every_optional_filled(), "response") == []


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
