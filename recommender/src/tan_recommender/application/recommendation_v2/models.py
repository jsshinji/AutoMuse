from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class RetrievalContext:
    raw_context_text: str
    retrieval_query_text: str
    query_embedding: list[float] | None
    audio_query_text: str | None = None
    audio_query_embedding: list[float] | None = None
    # Set by retrieval, independent of experiment assignment. True when the
    # audio query returned at least one usable track hit (including score zero).
    audio_retrieval_used: bool = False


@dataclass(slots=True)
class RetrievedCandidate:
    track_id: str
    title: str
    artist: str
    album: str | None
    image_url: str | None
    external_url: str | None
    score: float
    score_detail: dict[str, float]
    why: str
    # Style tags for this track, lowercased. The vector index does not carry
    # genres in its metadata, but the embedded document does -- the feature
    # builder writes a "genres: a, b, c" line -- so they are recovered from
    # there. Empty whenever that line is missing, and every consumer has to
    # treat empty as "no style information", never as "no style".
    genres: tuple[str, ...] = ()
