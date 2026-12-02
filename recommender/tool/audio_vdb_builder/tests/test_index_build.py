from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pytest

from tan_audio_vdb.pipeline.index_build import (
    ManifestTrack,
    audio_metadata,
    audio_vector_id,
    load_manifest,
    sha256_file,
)
from tan_audio_vdb.store.ledger import quoted_identifier


def test_manifest_hash_vector_id_and_metadata_are_deterministic() -> None:
    root = Path.cwd() / ".test-tmp" / f"index-build-{uuid.uuid4().hex}"
    root.mkdir(parents=True)
    try:
        audio = root / "clip.wav"
        audio.write_bytes(b"stable clip")
        manifest = root / "manifest.jsonl"
        manifest.write_text(
            json.dumps(
                {
                    "audio_file": audio.name,
                    "spotify_track_id": "track-1",
                    "spotify_track_uri": "spotify:track:track-1",
                    "title": "Title",
                    "artists": ["Artist"],
                    "album": "Album",
                    "playlist": "List",
                    "duration_seconds": 30,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        track = load_manifest(manifest)[0]
        digest = sha256_file(audio)
        vector_id = audio_vector_id(
            collection_name="audio_v1",
            namespace="test",
            spotify_track_id=track.spotify_track_id,
            model_name="model",
            model_version="v1",
            prompt_version="p1",
        )
        assert len(digest) == 64
        assert len(vector_id) == 64
        assert vector_id == audio_vector_id(
            collection_name="audio_v1",
            namespace="test",
            spotify_track_id="track-1",
            model_name="model",
            model_version="v1",
            prompt_version="p1",
        )
        metadata = audio_metadata(
            track,
            clip_sha256=digest,
            collection_name="audio_v1",
            namespace="test",
            provider="clap",
            model_name="model",
            model_version="v1",
            prompt_version="p1",
        )
        assert metadata["spotify_track_id"] == "track-1"
        assert metadata["vector_namespace"] == "test"
        assert metadata["artist"] == "Artist"
    finally:
        shutil.rmtree(root)


def test_vector_id_changes_with_model_identity() -> None:
    common = {
        "collection_name": "audio",
        "namespace": "",
        "spotify_track_id": "track",
        "model_version": "",
        "prompt_version": "v1",
    }
    assert audio_vector_id(model_name="one", **common) != audio_vector_id(
        model_name="two", **common
    )


def test_ledger_schema_identifier_is_strict() -> None:
    assert quoted_identifier("audio_vdb") == '"audio_vdb"'
    with pytest.raises(ValueError):
        quoted_identifier("audio_vdb; DROP SCHEMA public")


def test_audio_metadata_omits_empty_optional_values() -> None:
    track = ManifestTrack("a.wav", "id", "spotify:track:id", "", (), "", "", 30.0)
    metadata = audio_metadata(
        track,
        clip_sha256="a" * 64,
        collection_name="audio",
        namespace="",
        provider="clap",
        model_name="model",
        model_version="",
        prompt_version="v1",
    )
    assert "title" not in metadata
    assert "artist" not in metadata
