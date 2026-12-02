"""Effect score aggregation. Pure functions, no IO.

Phase 3 of the self-improving reranker
(``mimamori/docs/design/self-improving-reranker/`` in this monorepo). Turns a window of
observed playback outcomes into one score per candidate track.

The pipeline, and why each step exists:

1. **Residualise.** Recommendations are triggered at stress peaks, so the driver
   is likely to settle regardless of what plays. Left alone, every track earns a
   +1 and the ranking learns "was played at a peak" rather than "works".
   Subtracting the average gain of other playbacks that started from the same
   Fusion band removes that bias.
2. **Grade and score.** The four-grade rule from the design document, applied to
   the residual rather than the raw gain, so the grades themselves are debiased.
3. **Decay.** Exponential by age, with the window as a hard ceiling. A hard
   window alone is frequently empty at low usage.
4. **Shrink.** Means are shrunk toward zero, so one bad playback is not fatal and
   a much-played track is not pushed to an extreme by count alone.
5. **Fall back across layers.** Track evidence is extremely sparse; artist and
   genre carry the generalisation.
6. **Add an exploration bonus.** Without it a negatively scored track can never
   be reconsidered and unheard tracks never surface, so the loop self-locks.

Everything is computed here rather than in SQL. At PoC volume that costs
nothing, and it buys testability, re-parameterisation and a trace that can be
checked by hand -- all of which Phase 3's acceptance criteria ask for. If the
event count ever grows past what one process should hold, steps 1 and 3 are the
parts to push into SQL.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal


# Grades whose score is fixed by observation and needs no residualisation.
TERMINAL_SCORES: dict[str, float] = {
    "early_skip": -2.0,
    "late_skip": -1.0,
}
# Outcomes that carry no learning signal. Never treated as neutral.
NON_SCORING_GRADES = frozenset({"unknown", "discarded"})
# Grades that are recomputed here from residualised gain.
PHYSIOLOGICAL_GRADES = frozenset({"good", "neutral", "bad"})

Layer = Literal["track", "artist", "genre"]
LAYERS: tuple[Layer, ...] = ("track", "artist", "genre")

UNKNOWN_ARTIST = "_unknown"


def artist_key(artist: str | None) -> str:
    """Primary artist, normalised.

    Mirrors the key the existing personalisation reranker uses, so the two
    signals bucket artists identically.
    """

    if not artist:
        return UNKNOWN_ARTIST
    return artist.split(",")[0].strip().lower() or UNKNOWN_ARTIST


@dataclass(frozen=True, slots=True)
class EffectEvent:
    """One observed playback, as stored in ``music_track_effect_event``."""

    track_id: str
    driver_id: str
    provisional_grade: str
    occurred_at_utc: datetime
    target_effect: str | None = None
    baseline_band: int | None = None
    oriented_gain: float | None = None


@dataclass(frozen=True, slots=True)
class TrackAttributes:
    artist: str | None = None
    genres: tuple[str, ...] = ()

    @property
    def artist_key(self) -> str:
        return artist_key(self.artist)


@dataclass(frozen=True, slots=True)
class EffectScoringParams:
    window_days: int = 30
    half_life_days: float = 10.0
    shrinkage_k: float = 3.0
    grade_threshold: float = 0.5
    residualize_min_n: float = 20.0
    layer_prior_track: float = 1.0
    layer_prior_artist: float = 0.6
    layer_prior_genre: float = 0.3
    layer_credibility_k: float = 4.0
    personal_k: float = 5.0
    explore_c: float = 1.0

    def prior(self, layer: Layer) -> float:
        return {
            "track": self.layer_prior_track,
            "artist": self.layer_prior_artist,
            "genre": self.layer_prior_genre,
        }[layer]


@dataclass(frozen=True, slots=True)
class BandStat:
    n: int
    mean_gain: float


@dataclass(frozen=True, slots=True)
class ScoredEvent:
    event: EffectEvent
    residual: float | None
    grade: str
    base_score: float
    weight: float
    residualized: bool


@dataclass(slots=True)
class Aggregate:
    """Decay-weighted evidence for one (layer key, scope)."""

    n: float = 0.0
    total: float = 0.0

    def add(self, weight: float, score: float) -> None:
        self.n += weight
        self.total += weight * score

    def mean(self, shrinkage_k: float) -> float:
        if self.n <= 0:
            return 0.0
        return self.total / (self.n + shrinkage_k)


@dataclass(slots=True)
class EffectStatistics:
    """Everything derived from a window of events, ready to score candidates."""

    params: EffectScoringParams
    band_stats: dict[tuple[str | None, int], BandStat] = field(default_factory=dict)
    # layer -> key -> Aggregate
    global_layers: dict[str, dict[str, Aggregate]] = field(default_factory=dict)
    # layer -> driver_id -> key -> Aggregate
    personal_layers: dict[str, dict[str, dict[str, Aggregate]]] = field(
        default_factory=dict
    )
    total_weight: float = 0.0
    scored_events: list[ScoredEvent] = field(default_factory=list)
    skipped_events: int = 0


@dataclass(frozen=True, slots=True)
class LayerScore:
    layer: Layer
    n_global: float
    n_personal: float
    mean_global: float
    mean_personal: float
    blended: float
    confidence: float
    beta: float


@dataclass(frozen=True, slots=True)
class EffectScore:
    track_id: str
    effect_mean: float
    explore_bonus: float
    n_track_effective: float
    layers: tuple[LayerScore, ...] = ()

    def as_trace(self) -> dict[str, Any]:
        return {
            "effect_mean": round(self.effect_mean, 6),
            "explore_bonus": round(self.explore_bonus, 6),
            "n_track_effective": round(self.n_track_effective, 6),
            "layers": [
                {
                    "layer": layer.layer,
                    "n_global": round(layer.n_global, 6),
                    "n_personal": round(layer.n_personal, 6),
                    "mean_global": round(layer.mean_global, 6),
                    "mean_personal": round(layer.mean_personal, 6),
                    "blended": round(layer.blended, 6),
                    "confidence": round(layer.confidence, 6),
                    "beta": round(layer.beta, 6),
                }
                for layer in self.layers
            ],
        }


# ---------------------------------------------------------------------------
# Step 1: baseline band statistics
# ---------------------------------------------------------------------------


def compute_band_stats(events: list[EffectEvent]) -> dict[tuple[str | None, int], BandStat]:
    """Mean oriented gain per ``(target_effect, baseline_band)``.

    This is the regression-to-the-mean reference. Computed across all drivers,
    because the bias is a property of the trigger condition rather than of a
    person.

    Not leave-one-out: with the ``residualize_min_n`` gate an event contributes
    at most a few percent of its own reference, and one shared value per band is
    far easier to verify by hand.
    """

    buckets: dict[tuple[str | None, int], list[float]] = defaultdict(list)
    for event in events:
        if event.oriented_gain is None or event.baseline_band is None:
            continue
        if event.provisional_grade not in PHYSIOLOGICAL_GRADES:
            continue
        buckets[(event.target_effect, event.baseline_band)].append(event.oriented_gain)

    return {
        key: BandStat(n=len(gains), mean_gain=sum(gains) / len(gains))
        for key, gains in buckets.items()
        if gains
    }


def residualize(
    event: EffectEvent,
    band_stats: dict[tuple[str | None, int], BandStat],
    params: EffectScoringParams,
) -> tuple[float | None, bool]:
    """Returns ``(residual, was_residualized)``."""

    if event.oriented_gain is None:
        return None, False
    if event.baseline_band is None:
        return event.oriented_gain, False

    stat = band_stats.get((event.target_effect, event.baseline_band))
    if stat is None or stat.n < params.residualize_min_n:
        # Cold start: no trustworthy reference yet, so use the raw gain.
        return event.oriented_gain, False
    return event.oriented_gain - stat.mean_gain, True


# ---------------------------------------------------------------------------
# Step 2: grade and score
# ---------------------------------------------------------------------------


def grade_from_residual(residual: float, params: EffectScoringParams) -> str:
    if residual >= params.grade_threshold:
        return "good"
    if residual <= -params.grade_threshold:
        return "bad"
    return "neutral"


GRADE_SCORES: dict[str, float] = {"good": 1.0, "neutral": 0.0, "bad": -1.0}


def score_event(
    event: EffectEvent,
    band_stats: dict[tuple[str | None, int], BandStat],
    params: EffectScoringParams,
    *,
    now: datetime,
) -> ScoredEvent | None:
    """One event to a weighted score, or None when it carries no signal."""

    if event.provisional_grade in NON_SCORING_GRADES:
        return None

    # Age is carried as a weight, not as a filter. An event outside the window
    # weighs zero and contributes nothing to the aggregates, but it is still
    # graded -- otherwise the replay's grade distribution would silently depend
    # on the window it happened to be run with.
    weight = decay_weight(event.occurred_at_utc, now=now, params=params)

    terminal = TERMINAL_SCORES.get(event.provisional_grade)
    if terminal is not None:
        return ScoredEvent(
            event=event,
            residual=None,
            grade=event.provisional_grade,
            base_score=terminal,
            weight=weight,
            residualized=False,
        )

    if event.provisional_grade not in PHYSIOLOGICAL_GRADES:
        # An unrecognised grade must not be silently scored as neutral.
        return None

    residual, was_residualized = residualize(event, band_stats, params)
    if residual is None:
        return None

    grade = grade_from_residual(residual, params)
    return ScoredEvent(
        event=event,
        residual=residual,
        grade=grade,
        base_score=GRADE_SCORES[grade],
        weight=weight,
        residualized=was_residualized,
    )


# ---------------------------------------------------------------------------
# Step 3: decay
# ---------------------------------------------------------------------------


def decay_weight(
    occurred_at: datetime,
    *,
    now: datetime,
    params: EffectScoringParams,
) -> float:
    age_days = (now - occurred_at).total_seconds() / 86400.0
    if age_days < 0:
        # Clock skew between the two services; treat as current rather than
        # letting it earn more than full weight.
        age_days = 0.0
    if age_days > params.window_days:
        return 0.0
    return math.exp(-age_days * math.log(2) / params.half_life_days)


# ---------------------------------------------------------------------------
# Steps 4-5: layer aggregation
# ---------------------------------------------------------------------------


def build_statistics(
    events: list[EffectEvent],
    attributes: dict[str, TrackAttributes],
    params: EffectScoringParams,
    *,
    now: datetime,
) -> EffectStatistics:
    stats = EffectStatistics(params=params, band_stats=compute_band_stats(events))
    stats.global_layers = {layer: defaultdict(Aggregate) for layer in LAYERS}
    stats.personal_layers = {
        layer: defaultdict(lambda: defaultdict(Aggregate)) for layer in LAYERS
    }

    for event in events:
        scored = score_event(event, stats.band_stats, params, now=now)
        if scored is None:
            stats.skipped_events += 1
            continue

        stats.scored_events.append(scored)
        stats.total_weight += scored.weight

        attrs = attributes.get(event.track_id, TrackAttributes())
        keys: dict[Layer, list[str]] = {
            "track": [event.track_id],
            "artist": [attrs.artist_key],
            "genre": list(attrs.genres),
        }
        for layer, layer_keys in keys.items():
            for key in layer_keys:
                stats.global_layers[layer][key].add(scored.weight, scored.base_score)
                stats.personal_layers[layer][event.driver_id][key].add(
                    scored.weight, scored.base_score
                )

    return stats


def _combine(aggregates: list[Aggregate]) -> Aggregate:
    """Average several keys into one pseudo-key.

    Used for the genre layer: a track carries several genres, and summing them
    would let a many-genre track accumulate more apparent evidence than a
    single-genre one.
    """

    if not aggregates:
        return Aggregate()
    combined = Aggregate()
    combined.n = sum(a.n for a in aggregates) / len(aggregates)
    combined.total = sum(a.total for a in aggregates) / len(aggregates)
    return combined


def _layer_aggregates(
    stats: EffectStatistics,
    layer: Layer,
    track_id: str,
    attrs: TrackAttributes,
    driver_id: str | None,
) -> tuple[Aggregate, Aggregate]:
    if layer == "track":
        keys = [track_id]
    elif layer == "artist":
        keys = [attrs.artist_key]
    else:
        keys = list(attrs.genres)

    global_layer = stats.global_layers.get(layer, {})
    personal_layer = stats.personal_layers.get(layer, {}).get(driver_id or "", {})

    if layer == "genre":
        return (
            _combine([global_layer[k] for k in keys if k in global_layer]),
            _combine([personal_layer[k] for k in keys if k in personal_layer]),
        )
    key = keys[0]
    return (
        global_layer.get(key, Aggregate()),
        personal_layer.get(key, Aggregate()),
    )


def score_candidate(
    track_id: str,
    stats: EffectStatistics,
    attributes: dict[str, TrackAttributes],
    *,
    driver_id: str | None,
) -> EffectScore:
    params = stats.params
    attrs = attributes.get(track_id, TrackAttributes())

    layers: list[LayerScore] = []
    numerator = 0.0
    denominator = 0.0
    n_track = 0.0

    for layer in LAYERS:
        global_agg, personal_agg = _layer_aggregates(
            stats, layer, track_id, attrs, driver_id
        )
        if layer == "track":
            n_track = global_agg.n

        mean_global = global_agg.mean(params.shrinkage_k)
        mean_personal = personal_agg.mean(params.shrinkage_k)

        # Personal evidence takes over gradually; until then the global prior
        # carries the estimate. With few subjects, pure personalisation is far
        # too sparse to rank on.
        beta = (
            personal_agg.n / (personal_agg.n + params.personal_k)
            if params.personal_k > 0 or personal_agg.n > 0
            else 0.0
        )
        blended = beta * mean_personal + (1 - beta) * mean_global

        confidence = (
            global_agg.n / (global_agg.n + params.layer_credibility_k)
            if global_agg.n > 0
            else 0.0
        )
        contribution = confidence * params.prior(layer)
        numerator += contribution * blended
        denominator += contribution

        layers.append(
            LayerScore(
                layer=layer,
                n_global=global_agg.n,
                n_personal=personal_agg.n,
                mean_global=mean_global,
                mean_personal=mean_personal,
                blended=blended,
                confidence=confidence,
                beta=beta,
            )
        )

    # All three layers empty: no evidence, which is the correct starting state
    # for every track in the catalogue.
    effect_mean = numerator / denominator if denominator > 0 else 0.0

    return EffectScore(
        track_id=track_id,
        effect_mean=effect_mean,
        explore_bonus=explore_bonus(
            n_track_effective=n_track,
            total_weight=stats.total_weight,
            params=params,
        ),
        n_track_effective=n_track,
        layers=tuple(layers),
    )


# ---------------------------------------------------------------------------
# Step 6: exploration
# ---------------------------------------------------------------------------


def explore_bonus(
    *,
    n_track_effective: float,
    total_weight: float,
    params: EffectScoringParams,
) -> float:
    """Uncertainty bonus, largest for tracks with the least evidence.

    This is what stops the feedback loop from self-locking: a track that scored
    badly once decays back toward being worth retrying, and never-played tracks
    stay reachable.
    """

    return params.explore_c * math.sqrt(
        math.log(1 + max(0.0, total_weight)) / (1 + max(0.0, n_track_effective))
    )


def score_candidates(
    track_ids: list[str],
    stats: EffectStatistics,
    attributes: dict[str, TrackAttributes],
    *,
    driver_id: str | None,
) -> dict[str, EffectScore]:
    return {
        track_id: score_candidate(
            track_id, stats, attributes, driver_id=driver_id
        )
        for track_id in track_ids
    }


# ---------------------------------------------------------------------------
# Replay support
# ---------------------------------------------------------------------------


def grade_distribution(stats: EffectStatistics) -> dict[str, int]:
    """Final grade counts, for comparing parameter sets over the same history."""

    counts: dict[str, int] = defaultdict(int)
    for scored in stats.scored_events:
        counts[scored.grade] += 1
    counts["skipped"] = stats.skipped_events
    return dict(sorted(counts.items()))


def grade_shift(
    events: list[EffectEvent],
    stats: EffectStatistics,
) -> dict[str, int]:
    """How many physiological grades residualisation moved, and in which
    direction.

    The headline number for whether debiasing is doing anything: if nothing
    moves, the regression-to-the-mean correction is not earning its complexity.
    """

    by_key = {
        (s.event.track_id, s.event.occurred_at_utc, s.event.driver_id): s
        for s in stats.scored_events
    }
    counts: dict[str, int] = defaultdict(int)
    for event in events:
        if event.provisional_grade not in PHYSIOLOGICAL_GRADES:
            continue
        scored = by_key.get((event.track_id, event.occurred_at_utc, event.driver_id))
        if scored is None:
            continue
        if scored.grade == event.provisional_grade:
            counts["unchanged"] += 1
        else:
            counts[f"{event.provisional_grade}->{scored.grade}"] += 1
    return dict(sorted(counts.items()))
