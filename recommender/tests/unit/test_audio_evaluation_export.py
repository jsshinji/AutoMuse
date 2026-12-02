from __future__ import annotations

from dataclasses import asdict
import importlib.util
from pathlib import Path

import pytest

from tan_recommender.application.recommendation_v2.audio_evaluation import EvaluationSample
from tan_recommender.infrastructure.vector_store.chroma_store import VectorCollectionConfig


_ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "export_audio_evaluation_samples_script",
    _ROOT / "scripts" / "export_audio_evaluation_samples.py",
)
assert _SPEC and _SPEC.loader
exporter = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(exporter)


def _configs() -> dict[str, VectorCollectionConfig]:
    return {
        "lyrics": VectorCollectionConfig(
            "lyrics", "default", "openai", "lyrics-model", "v1", "lyrics-v1", 2
        ),
        "audio": VectorCollectionConfig(
            "audio", "default", "laion-clap", "audio-model", "v1", "v1", 2
        ),
    }


def test_export_payload_is_accepted_by_evaluator_model() -> None:
    configs = _configs()
    payload = exporter.build_payload(
        rows=[{
            "context_id": "ctx-1",
            "target_effect": "calm_down",
            "lyrics_query_embedding": [0.1, 0.2],
            "audio_query_embedding": [0.3, 0.4],
        }],
        history_rows=[{
            "target_effect": "calm_down",
            "track_id": "spotify:track:a",
            "oriented_gain": 0.25,
        }],
        configs=configs,
        dataset_label="real-queries",
    )

    sample = EvaluationSample.model_validate(payload["samples"][0])
    assert payload["collections"] == {
        name: asdict(config) for name, config in configs.items()
    }
    assert sample.historical_gains == {"spotify:track:a": [0.25]}


def test_export_rejects_corrupt_vector_dimension() -> None:
    with pytest.raises(ValueError, match="lyrics vector"):
        exporter.build_payload(
            rows=[{
                "context_id": "ctx-bad",
                "target_effect": "refresh_up",
                "lyrics_query_embedding": [0.1],
                "audio_query_embedding": [0.3, 0.4],
            }],
            history_rows=[],
            configs=_configs(),
            dataset_label="bad",
        )
