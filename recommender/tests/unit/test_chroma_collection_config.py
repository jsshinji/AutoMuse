from __future__ import annotations

from tan_recommender.infrastructure.settings import RecommenderCoreSettings
from tan_recommender.infrastructure.vector_store.chroma_store import (
    audio_collection_config,
    collection_metadata_mismatches,
    expected_collection_metadata,
    lyrics_collection_config,
)


class _OnlyArguments(RecommenderCoreSettings):
    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, **_sources):
        return (init_settings,)


def test_lyrics_config_falls_back_through_collection_names() -> None:
    assert lyrics_collection_config(_OnlyArguments()).collection_name == "track_features_v1"
    assert lyrics_collection_config(
        _OnlyArguments(CHROMA_COLLECTION_NAME=" legacy ")
    ).collection_name == "legacy"
    assert lyrics_collection_config(
        _OnlyArguments(CHROMA_COLLECTION="new", CHROMA_COLLECTION_NAME="legacy")
    ).collection_name == "new"


def test_lyrics_config_uses_the_effective_embedding_model() -> None:
    config = lyrics_collection_config(_OnlyArguments(OPENAI_EMBEDDING_MODEL="fallback-model"))

    assert config.embedding_model == "fallback-model"


def test_audio_config_reads_the_audio_fields() -> None:
    config = audio_collection_config(_OnlyArguments(
        AUDIO_COLLECTION="audio_v1", AUDIO_EMBEDDING_DIMENSIONS="512", CHROMA_NAMESPACE="ns",
    ))

    assert (config.collection_name, config.embedding_dimensions, config.namespace) == (
        "audio_v1", 512, "ns"
    )
    assert config.embedding_model == "laion/larger_clap_general"


def test_expected_metadata_matches_what_the_store_writes() -> None:
    config = lyrics_collection_config(_OnlyArguments(
        EMBEDDING_MODEL=" m ", EMBEDDING_DIMENSIONS="8", EMBEDDING_MODEL_VERSION="v1",
    ))

    assert expected_collection_metadata(config) == {
        "hnsw:space": "cosine",
        "embedding_provider": "openai_compatible",
        "embedding_model": "m",
        "embedding_model_version": "v1",
        "prompt_version": "lyrics-v1",
        "embedding_dimensions": 8,
    }


def test_mismatches_list_each_differing_key() -> None:
    config = lyrics_collection_config(_OnlyArguments(EMBEDDING_MODEL="m", EMBEDDING_DIMENSIONS="8"))
    metadata = {**expected_collection_metadata(config), "embedding_dimensions": 16}

    assert collection_metadata_mismatches(metadata, config) == [
        "embedding_dimensions=16 (expected 8)"
    ]
    assert collection_metadata_mismatches(expected_collection_metadata(config), config) == []
    assert len(collection_metadata_mismatches(None, config)) == 6
