#!/usr/bin/env python3
"""Smoke the M5 audio embedding and Chroma retrieval path without an LLM call."""

from __future__ import annotations

import argparse
import asyncio
import json

import chromadb

from tan_recommender.application.recommendation_v2.audio_query_adapter import (
    AUDIO_EFFECT_QUERIES,
)
from tan_recommender.application.recommendation_v2.models import RetrievalContext
from tan_recommender.application.recommendation_v2.retrieval import SemanticRetriever
from tan_recommender.infrastructure.ai.factory import (
    create_audio_embedding_model,
    create_embedding_model,
)
from tan_recommender.infrastructure.settings import RecommenderCoreSettings, get_settings


def _indexed_lyrics_seed(settings: RecommenderCoreSettings) -> tuple[list[float], str]:
    client = chromadb.HttpClient(
        host=(settings.chroma_host or "").strip(),
        port=int(settings.chroma_port or 8000),
    )
    collection_name = (
        settings.chroma_collection or settings.chroma_collection_name or ""
    ).strip()
    collection = client.get_collection(collection_name)
    rows = collection.get(limit=1, include=["embeddings", "metadatas"])
    embeddings = rows.get("embeddings")
    metadatas = rows.get("metadatas") or []
    if embeddings is None or len(embeddings) != 1:
        raise RuntimeError("lyrics collection does not contain an embedding seed")
    metadata = metadatas[0] if metadatas else {}
    track_id = str(metadata.get("spotify_track_id") or "unknown")
    return [float(value) for value in embeddings[0]], track_id


async def run(
    target_effect: str,
    limit: int,
    lyrics_query: str | None,
    use_indexed_lyrics_vector: bool,
) -> None:
    settings = get_settings()
    if not settings.audio_retrieval_enabled:
        raise RuntimeError("set AUDIO_RETRIEVAL_ENABLED=true before running this smoke test")

    query_text = AUDIO_EFFECT_QUERIES[target_effect]
    audio_embedder = create_audio_embedding_model(settings)
    lyrics_seed_track_id = None
    if use_indexed_lyrics_vector:
        lyrics_embedding, lyrics_seed_track_id = _indexed_lyrics_seed(settings)
        audio_embedding = await audio_embedder.embed(query_text)
        lyrics_query = "<indexed lyrics vector smoke seed>"
    elif lyrics_query:
        lyrics_embedding, audio_embedding = await asyncio.gather(
            create_embedding_model(settings).embed(lyrics_query),
            audio_embedder.embed(query_text),
        )
    else:
        lyrics_embedding = None
        audio_embedding = await audio_embedder.embed(query_text)
    retriever = SemanticRetriever()
    # This smoke verifies vector recall only; avoid optional DB/Spotify enrichment.
    retriever._metadata_enrichment_limit = 0
    results = await retriever.retrieve(
        context=RetrievalContext(
            raw_context_text=f"target_effect={target_effect}",
            retrieval_query_text=lyrics_query or "",
            query_embedding=lyrics_embedding,
            audio_query_text=query_text,
            audio_query_embedding=audio_embedding,
        ),
        limit=limit,
    )
    print(
        json.dumps(
            {
                "target_effect": target_effect,
                "audio_query": query_text,
                "lyrics_query": lyrics_query,
                "lyrics_seed_track_id": lyrics_seed_track_id,
                "audio_embedding_dimensions": len(audio_embedding),
                "lyrics_embedding_dimensions": (
                    len(lyrics_embedding) if lyrics_embedding else None
                ),
                "results": [
                    {
                        "track_id": item.track_id,
                        "title": item.title,
                        "artist": item.artist,
                        "score": item.score,
                        "score_detail": item.score_detail,
                        "why": item.why,
                    }
                    for item in results
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--target-effect",
        choices=sorted(AUDIO_EFFECT_QUERIES),
        default="refresh_up",
    )
    parser.add_argument("--limit", type=int, default=5)
    lyrics_source = parser.add_mutually_exclusive_group()
    lyrics_source.add_argument(
        "--lyrics-query",
        help="also query the lyric collection and exercise weighted fusion",
    )
    lyrics_source.add_argument(
        "--use-indexed-lyrics-vector",
        action="store_true",
        help="use one indexed lyric vector as a deterministic, offline query seed",
    )
    args = parser.parse_args()
    asyncio.run(
        run(
            args.target_effect,
            args.limit,
            args.lyrics_query,
            args.use_indexed_lyrics_vector,
        )
    )


if __name__ == "__main__":
    main()
