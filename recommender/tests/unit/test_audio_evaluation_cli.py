from __future__ import annotations

from dataclasses import asdict
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tan_recommender.application.recommendation_v2.audio_evaluation import EvaluationSample
from tan_recommender.infrastructure.vector_store.chroma_store import VectorCollectionConfig, VectorMatch


_ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "evaluate_audio_retrieval_script", _ROOT / "scripts" / "evaluate_audio_retrieval.py",
)
assert _SPEC and _SPEC.loader
cli = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cli)


def query_fixture(monkeypatch):
    settings = SimpleNamespace(
        vector_collection_strict_validation=True, chroma_host="localhost",
        chroma_collection="lyrics", chroma_collection_name=None, chroma_namespace="test",
        embedding_provider="openai", effective_embedding_model="lyrics-model",
        embedding_model_version="v1", embedding_prompt_version="lyrics-v1", embedding_dimensions=2,
        audio_chroma_collection="audio", audio_embedding_provider="laion-clap",
        audio_embedding_model="audio-model", audio_embedding_model_version="v1",
        audio_embedding_prompt_version="v1", audio_embedding_dimensions=2,
    )
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    payload = {"collections": {
        "lyrics": asdict(VectorCollectionConfig(
            "lyrics", "test", "openai", "lyrics-model", "v1", "lyrics-v1", 2,
        )),
        "audio": asdict(VectorCollectionConfig(
            "audio", "test", "laion-clap", "audio-model", "v1", "v1", 2,
        )),
    }}
    sample = EvaluationSample(
        context_id="ctx", target_effect="refresh_up",
        lyrics_embedding=[.1, .2], audio_embedding=[.3, .4],
    )
    return settings, payload, sample


@pytest.mark.asyncio
async def test_vector_queries_use_read_only_stores_and_production_recall_limit(monkeypatch):
    _, payload, sample = query_fixture(monkeypatch)
    calls = []

    class Store:
        available = True

        def __init__(self, *, config, read_only):
            assert read_only is True
            self.config = config

        async def query_similar(self, *, embedding, n_results):
            calls.append((self.config.collection_name, embedding, n_results))
            return [VectorMatch("spotify:track:a", .8, .2, {}, None)]

    monkeypatch.setattr(cli, "ChromaTrackVectorStore", Store)
    await cli.query_samples(payload, [sample], limit=10)
    assert calls == [("lyrics", [.1, .2], 600), ("audio", [.3, .4], 600)]
    assert len(sample.lyrics_hits) == len(sample.audio_hits) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("problem", ["model", "dimension", "strict"])
async def test_invalid_vector_input_fails_before_connecting(monkeypatch, problem):
    settings, payload, sample = query_fixture(monkeypatch)
    if problem == "model":
        payload["collections"]["audio"]["embedding_model"] = "wrong"
    elif problem == "dimension":
        sample.audio_embedding = [.1]
    else:
        settings.vector_collection_strict_validation = False

    def forbidden(**kwargs):
        pytest.fail("must validate before connecting")

    monkeypatch.setattr(cli, "ChromaTrackVectorStore", forbidden)
    with pytest.raises(ValueError):
        await cli.query_samples(payload, [sample], limit=10)


@pytest.mark.asyncio
async def test_unavailable_collection_fails_evaluation(monkeypatch):
    _, payload, sample = query_fixture(monkeypatch)
    monkeypatch.setattr(cli, "ChromaTrackVectorStore", lambda **kwargs: SimpleNamespace(
        available=False, init_error="missing",
    ))
    with pytest.raises(RuntimeError, match="collection unavailable"):
        await cli.query_samples(payload, [sample], limit=10)


def test_cli_replay_runs_without_model_or_database_dependencies(monkeypatch, tmp_path):
    output = tmp_path / "report.json"
    monkeypatch.setattr(cli.sys, "argv", [
        "evaluate", "--input", str(_ROOT / "docs/evaluation/audio-retrieval-example.json"),
        "--output", str(output), "--limit", "2",
    ])
    monkeypatch.setattr(cli, "get_settings", lambda: pytest.fail("replay requires no settings"))
    cli.main()
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["source"] == "saved_hits"
    assert report["dataset_label"] == "synthetic-tool-check-only"
    assert report["comparisons"][0]["hybrid"][0]["track_id"] == "spotify:track:b"


def test_cli_refuses_to_overwrite_input(monkeypatch, tmp_path):
    path = tmp_path / "input.json"
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(cli.sys, "argv", ["evaluate", "--input", str(path), "--output", str(path)])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2
    assert path.read_text(encoding="utf-8") == "{}"
