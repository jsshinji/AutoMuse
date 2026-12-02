"""B-U-05: SemanticRetriever helpers, dedup/sort, and metadata enrichment (FR-10)."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from tan_recommender.application.recommendation_v2.models import RetrievalContext
from tan_recommender.application.recommendation_v2.retrieval import (
    SemanticRetriever,
    _genres,
    _line_value,
    _normalize_track_id,
    _pick,
)
from builders import make_vector_match


# --- pure helpers -----------------------------------------------------------

def test_pick_returns_first_non_empty() -> None:
    meta = {"a": "", "b": "  ", "c": "value"}
    assert _pick(meta, "a", "b", "c") == "value"
    assert _pick(meta, "missing") is None


def test_line_value_extracts_prefixed_line() -> None:
    doc = "title: Evening Drive\nartist: artist_a"
    assert _line_value(doc, "title:") == "Evening Drive"
    assert _line_value(doc, "album:") is None
    assert _line_value(None, "title:") is None


def test_normalize_track_id_prefers_metadata_uri() -> None:
    hit = make_vector_match(track_id="raw", metadata={"spotify_track_id": "abc123"})
    assert _normalize_track_id(hit) == "spotify:track:abc123"


def test_normalize_track_id_keeps_existing_uri() -> None:
    hit = make_vector_match(track_id="x", metadata={"track_id": "spotify:track:zzz"})
    assert _normalize_track_id(hit) == "spotify:track:zzz"


def test_normalize_track_id_falls_back_to_hit_uri() -> None:
    hit = make_vector_match(track_id="spotify:track:hit", metadata={})
    assert _normalize_track_id(hit) == "spotify:track:hit"


def test_normalize_track_id_returns_none_when_unresolvable() -> None:
    hit = make_vector_match(track_id="plain_id", metadata={})
    assert _normalize_track_id(hit) is None


# --- retrieve() with mocked dependencies ------------------------------------

def _retriever() -> SemanticRetriever:
    r = SemanticRetriever()
    r._vector_store = AsyncMock()
    r._audio_enabled = False
    r._audio_vector_store = None
    r._main_catalog = AsyncMock()
    r._main_catalog.get_tracks_by_ids = AsyncMock(return_value={})
    r._spotify = AsyncMock()
    r._spotify.get_tracks_by_ids = AsyncMock(return_value={})
    return r


def _ctx() -> RetrievalContext:
    return RetrievalContext(raw_context_text="c", retrieval_query_text="q", query_embedding=[0.1])


@pytest.mark.asyncio
async def test_retrieve_returns_empty_without_embedding() -> None:
    r = _retriever()
    ctx = RetrievalContext(raw_context_text="c", retrieval_query_text="q", query_embedding=None)
    assert await r.retrieve(context=ctx, limit=3) == []


@pytest.mark.asyncio
async def test_retrieve_empty_when_no_vector_hits() -> None:
    r = _retriever()
    r._vector_store.query_similar = AsyncMock(return_value=[])
    assert await r.retrieve(context=_ctx(), limit=3) == []


@pytest.mark.asyncio
async def test_retrieve_dedupes_keeping_higher_score() -> None:
    r = _retriever()
    full_meta = {"title": "T", "artist": "A"}
    r._vector_store.query_similar = AsyncMock(
        return_value=[
            make_vector_match(track_id="spotify:track:1", distance=0.5, metadata=full_meta),
            make_vector_match(track_id="spotify:track:1", distance=0.1, metadata=full_meta),
        ]
    )
    result = await r.retrieve(context=_ctx(), limit=3)
    assert len(result) == 1
    # distance 0.1 -> similarity 0.9 wins over distance 0.5 -> 0.5
    assert result[0].score == pytest.approx(0.9)


@pytest.mark.asyncio
async def test_retrieve_sorts_and_limits() -> None:
    r = _retriever()
    full_meta = {"title": "T", "artist": "A"}
    r._vector_store.query_similar = AsyncMock(
        return_value=[
            make_vector_match(track_id="spotify:track:1", distance=0.6, metadata=full_meta),
            make_vector_match(track_id="spotify:track:2", distance=0.1, metadata=full_meta),
            make_vector_match(track_id="spotify:track:3", distance=0.3, metadata=full_meta),
        ]
    )
    result = await r.retrieve(context=_ctx(), limit=2)
    assert [c.track_id for c in result] == ["spotify:track:2", "spotify:track:3"]


@pytest.mark.asyncio
async def test_retrieve_fuses_lyrics_and_audio_scores() -> None:
    r = _retriever()
    r._audio_enabled = True
    r._audio_vector_store = AsyncMock()
    r._lyrics_weight = 0.5
    r._audio_weight = 0.5
    metadata = {"title": "T", "artist": "A"}
    r._vector_store.query_similar = AsyncMock(
        return_value=[
            make_vector_match(track_id="spotify:track:1", distance=0.2, metadata=metadata),
            make_vector_match(track_id="spotify:track:2", distance=0.6, metadata=metadata),
        ]
    )
    r._audio_vector_store.query_similar = AsyncMock(
        return_value=[
            make_vector_match(track_id="spotify:track:1", distance=0.8, metadata=metadata),
            make_vector_match(track_id="spotify:track:3", distance=0.1, metadata=metadata),
        ]
    )
    context = RetrievalContext(
        raw_context_text="c",
        retrieval_query_text="q",
        query_embedding=[0.1],
        audio_query_text="energetic music",
        audio_query_embedding=[0.2],
    )

    result = await r.retrieve(context=context, limit=3)

    assert [item.track_id for item in result] == [
        "spotify:track:1",
        "spotify:track:3",
        "spotify:track:2",
    ]
    assert result[0].score == pytest.approx(0.5)
    assert result[0].score_detail["lyrics_similarity"] == pytest.approx(0.8)
    assert result[0].score_detail["audio_similarity"] == pytest.approx(0.2)
    assert result[0].why == "weighted lyrics/audio semantic fusion"
    assert context.audio_retrieval_used is True
    assert result[1].score_detail["lyrics_hit"] == 0.0
    assert result[2].score_detail["audio_hit"] == 0.0


@pytest.mark.asyncio
async def test_retrieve_uses_full_lyrics_score_when_audio_query_fails() -> None:
    r = _retriever()
    r._audio_enabled = True
    r._audio_vector_store = AsyncMock()
    r._lyrics_weight = 0.5
    r._audio_weight = 0.5
    metadata = {"title": "T", "artist": "A"}
    r._vector_store.query_similar = AsyncMock(
        return_value=[
            make_vector_match(track_id="spotify:track:1", distance=0.2, metadata=metadata)
        ]
    )
    r._audio_vector_store.query_similar = AsyncMock(side_effect=RuntimeError("offline"))
    context = RetrievalContext(
        raw_context_text="c",
        retrieval_query_text="q",
        query_embedding=[0.1],
        audio_query_text="calm music",
        audio_query_embedding=[0.2],
    )

    result = await r.retrieve(context=context, limit=3)

    assert result[0].score == pytest.approx(0.8)
    assert result[0].score_detail["fusion_weight_lyrics"] == 1.0
    assert result[0].score_detail["fusion_weight_audio"] == 0.0
    assert result[0].why == "lyrics semantic match"
    assert context.audio_retrieval_used is False


@pytest.mark.asyncio
@pytest.mark.parametrize("lyrics_embedding", [None, [0.1]])
async def test_zero_audio_weight_never_queries_or_falls_back_to_audio(lyrics_embedding) -> None:
    r = _retriever()
    r._audio_enabled = True
    r._audio_weight = 0.0
    r._audio_vector_store = AsyncMock()
    r._vector_store.query_similar = AsyncMock(return_value=[])
    ctx = RetrievalContext(
        raw_context_text="c", retrieval_query_text="q", query_embedding=lyrics_embedding,
        audio_query_embedding=[0.2], audio_retrieval_used=True,
    )
    assert await r.retrieve(context=ctx, limit=3) == []
    r._audio_vector_store.query_similar.assert_not_awaited()
    assert ctx.audio_retrieval_used is False


def test_tied_scores_have_stable_track_order() -> None:
    hits = [make_vector_match(track_id=f"spotify:track:{i}", distance=0.5) for i in [3, 1, 2]]
    result = SemanticRetriever.rank_hits(
        lyrics_hits=hits, audio_hits=[], lyrics_weight=1.0, audio_weight=0.0,
    )
    assert [c.track_id for c in result] == [f"spotify:track:{i}" for i in [1, 2, 3]]


@pytest.mark.asyncio
async def test_retrieve_ignores_a_branch_with_only_zero_similarity() -> None:
    r = _retriever()
    r._audio_enabled = True
    r._audio_vector_store = AsyncMock()
    r._lyrics_weight = 0.5
    r._audio_weight = 0.5
    metadata = {"title": "T", "artist": "A"}
    r._vector_store.query_similar = AsyncMock(
        return_value=[
            make_vector_match(track_id="spotify:track:1", distance=1.5, metadata=metadata)
        ]
    )
    r._audio_vector_store.query_similar = AsyncMock(
        return_value=[
            make_vector_match(track_id="spotify:track:2", distance=0.2, metadata=metadata)
        ]
    )
    context = RetrievalContext(
        raw_context_text="c",
        retrieval_query_text="q",
        query_embedding=[0.1],
        audio_query_text="calm music",
        audio_query_embedding=[0.2],
    )

    result = await r.retrieve(context=context, limit=2)

    assert result[0].track_id == "spotify:track:2"
    assert result[0].score == pytest.approx(0.8)
    assert result[0].score_detail["fusion_weight_audio"] == 1.0


@pytest.mark.asyncio
async def test_enrichment_fills_unknown_from_main_db() -> None:
    r = _retriever()
    # Hit with no title/artist metadata -> becomes "Unknown ..." then enriched.
    r._vector_store.query_similar = AsyncMock(
        return_value=[make_vector_match(track_id="spotify:track:9", distance=0.1, metadata={})]
    )
    r._main_catalog.get_tracks_by_ids = AsyncMock(
        return_value={"spotify:track:9": {"title": "Resolved", "artist": "Resolved Artist"}}
    )
    result = await r.retrieve(context=_ctx(), limit=3)
    assert result[0].title == "Resolved"
    assert result[0].artist == "Resolved Artist"
    # Spotify fallback not needed because main DB resolved it.
    r._spotify.get_tracks_by_ids.assert_awaited_once_with([], driver_id=None)


# --- C3/C6: style tags ------------------------------------------------------

def test_genres_come_from_the_embedded_document_when_metadata_lacks_them() -> None:
    # The feature builder writes genres into the embedded text but not into the
    # Chroma metadata, so an index that already exists only has the document.
    document = "title: Evening Drive\nartist: artist_a\ngenres: Shoegaze, Ambient\n"
    assert _genres({}, document) == ("shoegaze", "ambient")


def test_genres_prefer_metadata_when_a_future_index_carries_them() -> None:
    document = "genres: from_document"
    assert _genres({"genres": ["Dream Pop", "shoegaze"]}, document) == (
        "dream pop",
        "shoegaze",
    )


def test_genres_accept_a_comma_joined_metadata_string() -> None:
    assert _genres({"genre": "Jazz, lofi"}, None) == ("jazz", "lofi")


def test_genres_are_deduplicated_and_lowercased() -> None:
    assert _genres({"genres": ["Jazz", "jazz", " JAZZ "]}, None) == ("jazz",)


def test_genres_are_empty_when_nothing_carries_them() -> None:
    # Empty means "no style information", and every consumer treats it that
    # way rather than as a style of its own.
    assert _genres({}, "title: Evening Drive") == ()
    assert _genres({}, None) == ()


@pytest.mark.asyncio
async def test_retrieved_candidates_carry_their_style_tags() -> None:
    retriever = _retriever()
    retriever._vector_store.query_similar = AsyncMock(
        return_value=[
            make_vector_match(
                track_id="spotify:track:001",
                metadata={"track_id": "spotify:track:001", "artist": "artist_a"},
                document="genres: shoegaze, ambient",
            )
        ]
    )
    results = await retriever.retrieve(context=_ctx(), limit=3)
    assert results[0].genres == ("shoegaze", "ambient")
