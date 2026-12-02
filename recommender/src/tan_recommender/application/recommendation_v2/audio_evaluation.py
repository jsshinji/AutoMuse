"""Offline retrieval comparison. No model calls, persistence, or reranking."""

from __future__ import annotations

from dataclasses import asdict
from statistics import mean, pstdev

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from tan_recommender.application.recommendation_v2.models import RetrievedCandidate
from tan_recommender.application.recommendation_v2.retrieval import SemanticRetriever
from tan_recommender.infrastructure.vector_store.chroma_store import VectorMatch


class RecallHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track_id: str = Field(min_length=1)
    similarity: FiniteFloat = Field(ge=0, le=1)
    metadata: dict = Field(default_factory=dict)
    document: str | None = None

    def vector_match(self) -> VectorMatch:
        return VectorMatch(
            track_id=self.track_id, similarity=self.similarity,
            distance=1.0 - self.similarity, metadata=self.metadata, document=self.document,
        )


class EvaluationSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context_id: str = Field(min_length=1)
    target_effect: str = Field(min_length=1)
    lyrics_hits: list[RecallHit] = Field(default_factory=list)
    audio_hits: list[RecallHit] = Field(default_factory=list)
    lyrics_embedding: list[FiniteFloat] | None = None
    audio_embedding: list[FiniteFloat] | None = None
    # Only observations for this sample's target_effect, keyed by Spotify URI.
    # These are descriptive historical associations, not counterfactual outcomes.
    historical_gains: dict[str, list[FiniteFloat]] = Field(default_factory=dict)


def dispersion(values: list[float]) -> dict:
    return {
        "count": len(values),
        "mean": mean(values) if values else None,
        "stddev_population": pstdev(values) if values else None,
        "min": min(values) if values else None,
        "max": max(values) if values else None,
    }


def _history(candidates: list[RetrievedCandidate], gains: dict[str, list[float]]) -> dict:
    observed = [gains[c.track_id] for c in candidates if gains.get(c.track_id)]
    return {
        "tracks_with_history": len(observed),
        "returned_tracks": len(candidates),
        "observations": sum(len(values) for values in observed),
        "mean_of_track_mean_gain": mean([mean(values) for values in observed])
        if observed else None,
    }


def compare_sample(sample: EvaluationSample, *, limit: int, audio_weight: float) -> dict:
    lyrics = [hit.vector_match() for hit in sample.lyrics_hits]
    audio = [hit.vector_match() for hit in sample.audio_hits]
    lyrics_by_track = SemanticRetriever._best_hits_by_track(lyrics)
    audio_by_track = SemanticRetriever._best_hits_by_track(audio)
    baseline = SemanticRetriever.rank_hits(
        lyrics_hits=lyrics, audio_hits=[], lyrics_weight=1.0, audio_weight=0.0,
    )[:limit]
    hybrid = SemanticRetriever.rank_hits(
        lyrics_hits=lyrics, audio_hits=audio,
        lyrics_weight=1.0 - audio_weight, audio_weight=audio_weight,
    )[:limit]
    baseline_rank = {item.track_id: rank for rank, item in enumerate(baseline, 1)}
    hybrid_rank = {item.track_id: rank for rank, item in enumerate(hybrid, 1)}
    common = baseline_rank.keys() & hybrid_rank.keys()
    union = baseline_rank.keys() | hybrid_rank.keys()
    comparable = bool(
        any(hit.similarity > 0 for hit in lyrics_by_track.values())
        and any(hit.similarity > 0 for hit in audio_by_track.values())
    )
    return {
        "context_id": sample.context_id,
        "target_effect": sample.target_effect,
        "comparable": comparable,
        "diagnostic": None if comparable else "missing_positive_signal_in_one_or_both_branches",
        "baseline": [asdict(item) for item in baseline],
        "hybrid": [asdict(item) for item in hybrid],
        "top_k_complete": len(baseline) == limit and len(hybrid) == limit,
        "overlap_at_k": len(common) / limit,
        "jaccard": len(common) / len(union) if union else None,
        "entered": [item.track_id for item in hybrid if item.track_id not in baseline_rank],
        "exited": [item.track_id for item in baseline if item.track_id not in hybrid_rank],
        # Positive delta means the track moved upwards.
        "rank_changes": [
            {"track_id": track, "baseline_rank": baseline_rank[track],
             "hybrid_rank": hybrid_rank[track], "delta": baseline_rank[track] - hybrid_rank[track]}
            for track in sorted(common)
        ],
        "lyrics_dispersion": dispersion([h.similarity for h in lyrics_by_track.values()]),
        "audio_dispersion": dispersion([h.similarity for h in audio_by_track.values()]),
        "recall_coverage": {
            "lyrics_tracks": len(lyrics_by_track), "audio_tracks": len(audio_by_track),
            "shared_tracks": len(lyrics_by_track.keys() & audio_by_track.keys()),
            "lyrics_only_tracks": len(lyrics_by_track.keys() - audio_by_track.keys()),
            "audio_only_tracks": len(audio_by_track.keys() - lyrics_by_track.keys()),
            "hybrid_lyrics_only_returned": sum(
                item.score_detail["lyrics_hit"] == 1 and item.score_detail["audio_hit"] == 0
                for item in hybrid
            ),
        },
        "historical_gain": {
            "baseline": _history(baseline, sample.historical_gains),
            "hybrid": _history(hybrid, sample.historical_gains),
        },
    }


def evaluate(samples: list[EvaluationSample], *, limit: int = 10, audio_weight: float = 0.5) -> dict:
    if limit < 1 or not 0 <= audio_weight <= 1:
        raise ValueError("limit must be positive and audio_weight must be in [0, 1]")
    if not samples:
        raise ValueError("at least one evaluation sample is required")
    keys = [(s.context_id, s.target_effect) for s in samples]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate (context_id, target_effect) evaluation samples")
    comparisons = [compare_sample(sample, limit=limit, audio_weight=audio_weight) for sample in samples]
    groups = []
    for effect in sorted({s.target_effect for s in samples}):
        rows = [r for r in comparisons if r["target_effect"] == effect]
        usable = [r for r in rows if r["comparable"] and r["top_k_complete"]]
        groups.append({
            "target_effect": effect, "samples": len(rows),
            "comparable_complete_samples": len(usable),
            "mean_overlap_at_k": mean([r["overlap_at_k"] for r in usable]) if usable else None,
        })
    return {
        "report_version": 1, "limit": limit,
        "fusion_weight_lyrics": 1.0 - audio_weight, "fusion_weight_audio": audio_weight,
        "scope": "retrieval_before_reranking_and_constraints",
        "notes": [
            "Recall coverage describes the query hit sets, not full collection coverage.",
            "Historical gains are observed associations; missing history is never scored as zero.",
            "No online effect, latency, or rollout pass/fail conclusion is inferred.",
        ],
        "by_effect": groups, "comparisons": comparisons,
    }
