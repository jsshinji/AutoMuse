"""PersonalizationReranker: gating, heuristic blend, hard artist exclusion,
plus the Phase 4 effect and exploration terms."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from tan_recommender.application.recommendation_v2.effect_score_service import (
    EffectScoreBundle,
)
from tan_recommender.application.recommendation_v2.effect_scoring import (
    EffectScore,
    EffectScoringParams,
    LayerScore,
    TrackAttributes,
    build_statistics,
)
from tan_recommender.application.recommendation_v2.reranker import PersonalizationReranker
from tan_recommender.schemas.recommender_service_models import InterventionContext
from tan_recommender.infrastructure.repositories.interaction_repository import (
    ArtistAffinity,
    DriverPersonalizationSignals,
)
from builders import make_retrieved_candidate


_NOW = datetime(2026, 8, 3, 12, 0, tzinfo=UTC)


@dataclass
class _FakeSettings:
    recommender_reranker_enabled: bool = True
    recommender_reranker_min_feedback_events: int = 5
    recommender_reranker_weight_semantic: float = 0.7
    recommender_reranker_weight_track: float = 0.2
    recommender_reranker_weight_artist: float = 0.1
    recommender_reranker_track_signal_scale: float = 8.0
    recommender_reranker_artist_signal_scale: float = 12.0
    recommender_artist_exclude_threshold: float = -6.0
    recommender_artist_exclude_min_events: int = 2
    # Phase 4: effect reranking, off by default so the existing behaviour is
    # exactly what these tests describe.
    recommender_effect_rerank_enabled: bool = False
    recommender_effect_weight: float = 0.35
    recommender_effect_scale: float = 1.0
    recommender_explore_weight: float = 0.15
    recommender_effect_ab_enabled: bool = False
    recommender_effect_ab_treatment_ratio: float = 0.5
    # Phase C: every one of these is inert without an intervention_context.
    recommender_intervention_repeat_penalty_weight: float = 0.35
    recommender_intervention_genre_penalty_ratio: float = 0.5
    recommender_intervention_conservative_distance: float = 1.5
    recommender_intervention_conservative_explore_factor: float = 0.0


class _FakeEffectScoreService:
    """Returns pre-built effect scores without touching a database."""

    def __init__(
        self,
        scores: dict[str, EffectScore] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.scores = scores or {}
        self.error = error
        self.calls: list[dict] = []

    async def score(self, *, track_ids: list[str], driver_id: str | None):
        self.calls.append({"track_ids": track_ids, "driver_id": driver_id})
        if self.error is not None:
            raise self.error
        stats = build_statistics([], {}, EffectScoringParams(), now=_NOW)
        return EffectScoreBundle(
            scores={k: v for k, v in self.scores.items() if k in track_ids},
            statistics=stats,
            events=[],
        )


def _effect_score(
    track_id: str,
    *,
    effect_mean: float = 0.0,
    explore_bonus: float = 0.0,
    n_track: float = 0.0,
    layer: str = "track",
    confidence: float = 1.0,
) -> EffectScore:
    layers = tuple(
        LayerScore(
            layer=name,  # type: ignore[arg-type]
            n_global=n_track if name == layer else 0.0,
            n_personal=0.0,
            mean_global=effect_mean if name == layer else 0.0,
            mean_personal=0.0,
            blended=effect_mean if name == layer else 0.0,
            confidence=confidence if name == layer else 0.0,
            beta=0.0,
        )
        for name in ("track", "artist", "genre")
    )
    return EffectScore(
        track_id=track_id,
        effect_mean=effect_mean,
        explore_bonus=explore_bonus,
        n_track_effective=n_track,
        layers=layers,
    )


def _reranker(
    *,
    settings: _FakeSettings | None = None,
    feedback_count: int = 10,
    signals: DriverPersonalizationSignals | None = None,
    effect_service: _FakeEffectScoreService | None = None,
    track_attributes: dict | None = None,
) -> PersonalizationReranker:
    reranker = PersonalizationReranker(
        effect_scores=effect_service or _FakeEffectScoreService()  # type: ignore[arg-type]
    )
    reranker._track_attributes.fetch_track_attributes = AsyncMock(  # type: ignore[method-assign]
        return_value=track_attributes if track_attributes is not None else {}
    )
    reranker._settings = settings if settings is not None else _FakeSettings()
    reranker._feedback_events.count_feedback_events = AsyncMock(return_value=feedback_count)  # type: ignore[method-assign]
    reranker._interactions.get_driver_personalization_signals = AsyncMock(  # type: ignore[method-assign]
        return_value=signals if signals is not None else DriverPersonalizationSignals()
    )
    return reranker


@pytest.mark.asyncio
async def test_disabled_returns_passthrough() -> None:
    candidates = [make_retrieved_candidate()]
    reranker = _reranker(settings=_FakeSettings(recommender_reranker_enabled=False))
    result = await reranker.rerank(candidates, driver_id="driver_001")
    assert result.applied is False
    assert result.candidates == candidates


@pytest.mark.asyncio
async def test_below_threshold_skips_reranking() -> None:
    candidates = [make_retrieved_candidate()]
    reranker = _reranker(
        settings=_FakeSettings(recommender_reranker_min_feedback_events=20),
        feedback_count=3,
    )
    result = await reranker.rerank(candidates, driver_id="driver_001")
    assert result.applied is False
    assert result.reason == "insufficient_feedback"
    assert result.candidates == candidates


@pytest.mark.asyncio
async def test_no_signal_skips_reranking() -> None:
    candidates = [make_retrieved_candidate()]
    reranker = _reranker(signals=DriverPersonalizationSignals())
    result = await reranker.rerank(candidates, driver_id="driver_001")
    assert result.applied is False
    assert result.reason == "no_signal"


@pytest.mark.asyncio
async def test_track_affinity_promotes_semantically_weaker_candidate() -> None:
    strong_semantic = make_retrieved_candidate(track_id="t1", artist="artist_a", score=0.9)
    weaker_but_liked = make_retrieved_candidate(track_id="t2", artist="artist_b", score=0.5)
    signals = DriverPersonalizationSignals(track_scores={"t2": 10.0})

    # Weight track affinity heavily so the mechanism itself is exercised,
    # independent of the production-tuned default weight balance.
    settings = _FakeSettings(
        recommender_reranker_weight_semantic=0.5,
        recommender_reranker_weight_track=0.5,
        recommender_reranker_weight_artist=0.0,
    )
    reranker = _reranker(settings=settings, signals=signals)
    result = await reranker.rerank([strong_semantic, weaker_but_liked], driver_id="driver_001")

    assert result.applied is True
    assert result.reason == "personalized"
    assert result.candidates[0].track_id == "t2"
    assert result.candidates[0].score_detail["track_affinity"] > 0
    assert result.candidates[0].score_detail["rerank_score"] == pytest.approx(result.candidates[0].score)
    assert "liked this track before" in result.candidates[0].why


@pytest.mark.asyncio
async def test_artist_affinity_boosts_novel_track_by_known_artist() -> None:
    unknown_artist = make_retrieved_candidate(track_id="t1", artist="artist_x", score=0.6)
    known_artist_track = make_retrieved_candidate(track_id="t2", artist="artist_y", score=0.55)
    signals = DriverPersonalizationSignals(
        artist_scores={"artist_y": ArtistAffinity(sum_score=8.0, negative_count=0)}
    )

    reranker = _reranker(signals=signals)
    result = await reranker.rerank([unknown_artist, known_artist_track], driver_id="driver_001")

    assert result.candidates[0].track_id == "t2"
    assert result.candidates[0].score_detail["artist_affinity"] > 0
    assert "like this artist" in result.candidates[0].why


@pytest.mark.asyncio
async def test_hard_exclusion_drops_strongly_disliked_artist() -> None:
    disliked = make_retrieved_candidate(track_id="t1", artist="artist_bad", score=0.95)
    neutral = make_retrieved_candidate(track_id="t2", artist="artist_ok", score=0.5)
    signals = DriverPersonalizationSignals(
        artist_scores={"artist_bad": ArtistAffinity(sum_score=-9.0, negative_count=3)}
    )

    reranker = _reranker(signals=signals)
    result = await reranker.rerank([disliked, neutral], driver_id="driver_001")

    assert result.applied is True
    assert [c.track_id for c in result.candidates] == ["t2"]


@pytest.mark.asyncio
async def test_exclusion_requires_min_negative_events() -> None:
    # sum_score is below the threshold, but negative_count is below the min-events guard,
    # so a single low-confidence signal must not blacklist the artist.
    candidate = make_retrieved_candidate(track_id="t1", artist="artist_bad", score=0.9)
    signals = DriverPersonalizationSignals(
        artist_scores={"artist_bad": ArtistAffinity(sum_score=-9.0, negative_count=1)}
    )

    reranker = _reranker(signals=signals)
    result = await reranker.rerank([candidate], driver_id="driver_001")

    assert result.applied is True
    assert [c.track_id for c in result.candidates] == ["t1"]


@pytest.mark.asyncio
async def test_all_excluded_falls_back_to_original_order() -> None:
    only_candidate = make_retrieved_candidate(track_id="t1", artist="artist_bad", score=0.9)
    signals = DriverPersonalizationSignals(
        artist_scores={"artist_bad": ArtistAffinity(sum_score=-9.0, negative_count=3)}
    )

    reranker = _reranker(signals=signals)
    result = await reranker.rerank([only_candidate], driver_id="driver_001")

    assert result.applied is False
    assert result.reason == "all_excluded"
    assert result.candidates == [only_candidate]


# --------------------------------------------------------------------------
# Phase 4: ordering fix
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_strong_candidates_are_ordered_not_flattened() -> None:
    """The bug the old _clamp01 hid.

    With weights whose blend exceeds 1.0, clamping collapsed every strong
    candidate onto the same score and the ordering became whatever the sort
    happened to leave. Ordering now uses the unclamped blend.
    """

    settings = _FakeSettings(
        recommender_reranker_weight_semantic=1.0,
        recommender_reranker_weight_track=1.0,
        recommender_reranker_weight_artist=0.0,
    )
    a = make_retrieved_candidate(track_id="t1", artist="artist_a", score=0.95)
    b = make_retrieved_candidate(track_id="t2", artist="artist_b", score=0.90)
    signals = DriverPersonalizationSignals(track_scores={"t1": 40.0, "t2": 40.0})

    reranker = _reranker(settings=settings, signals=signals)
    result = await reranker.rerank([b, a], driver_id="driver_001")

    # Both blends land above 1.0, so under clamping they would have tied.
    assert result.candidates[0].score_detail["rerank_raw"] > 1.0
    assert result.candidates[1].score_detail["rerank_raw"] > 1.0
    assert [c.track_id for c in result.candidates] == ["t1", "t2"]
    assert (
        result.candidates[0].score_detail["rerank_raw"]
        > result.candidates[1].score_detail["rerank_raw"]
    )


@pytest.mark.asyncio
async def test_the_reported_score_stays_within_the_response_contract() -> None:
    settings = _FakeSettings(
        recommender_reranker_weight_semantic=2.0,
        recommender_reranker_weight_track=2.0,
    )
    candidate = make_retrieved_candidate(track_id="t1", score=1.0)
    signals = DriverPersonalizationSignals(track_scores={"t1": 80.0})

    reranker = _reranker(settings=settings, signals=signals)
    result = await reranker.rerank([candidate], driver_id="driver_001")

    assert 0.0 < result.candidates[0].score < 1.0
    assert result.candidates[0].score_detail["rerank_score"] == pytest.approx(
        result.candidates[0].score
    )


@pytest.mark.asyncio
async def test_the_reported_score_does_not_depend_on_the_rest_of_the_set() -> None:
    """A min-max normalisation would break this, and with it the confidence the
    orchestrator derives from the top score."""

    signals = DriverPersonalizationSignals(track_scores={"t1": 10.0})
    alone = make_retrieved_candidate(track_id="t1", artist="artist_a", score=0.8)
    together = make_retrieved_candidate(track_id="t1", artist="artist_a", score=0.8)
    other = make_retrieved_candidate(track_id="t2", artist="artist_b", score=0.2)

    solo = await _reranker(signals=signals).rerank([alone], driver_id="d")
    pair = await _reranker(signals=signals).rerank([together, other], driver_id="d")

    assert solo.candidates[0].score == pytest.approx(
        next(c for c in pair.candidates if c.track_id == "t1").score
    )


# --------------------------------------------------------------------------
# Phase 4: effect term
# --------------------------------------------------------------------------


def _effect_settings(**overrides: object) -> _FakeSettings:
    base: dict[str, object] = {
        "recommender_effect_rerank_enabled": True,
        "recommender_reranker_weight_semantic": 0.7,
        "recommender_reranker_weight_track": 0.0,
        "recommender_reranker_weight_artist": 0.0,
        "recommender_effect_weight": 0.35,
        "recommender_explore_weight": 0.0,
    }
    base.update(overrides)
    return _FakeSettings(**base)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_effect_is_not_consulted_while_the_flag_is_off() -> None:
    service = _FakeEffectScoreService({"t1": _effect_score("t1", effect_mean=1.0)})
    signals = DriverPersonalizationSignals(track_scores={"t1": 1.0})

    result = await _reranker(signals=signals, effect_service=service).rerank(
        [make_retrieved_candidate(track_id="t1")], driver_id="d"
    )

    assert service.calls == []
    assert result.reason == "personalized"
    assert result.effect_applied is False
    assert "effect_mean" not in result.candidates[0].score_detail


@pytest.mark.asyncio
async def test_a_measurably_effective_track_is_promoted() -> None:
    weak_but_effective = make_retrieved_candidate(track_id="t1", artist="a", score=0.5)
    strong_but_unproven = make_retrieved_candidate(track_id="t2", artist="b", score=0.75)
    service = _FakeEffectScoreService(
        {"t1": _effect_score("t1", effect_mean=1.0, n_track=8.0)}
    )
    signals = DriverPersonalizationSignals(track_scores={"t1": 1.0})

    result = await _reranker(
        settings=_effect_settings(), signals=signals, effect_service=service
    ).rerank([strong_but_unproven, weak_but_effective], driver_id="d")

    assert result.reason == "personalized_with_effect"
    assert result.effect_applied is True
    assert [c.track_id for c in result.candidates] == ["t1", "t2"]
    assert result.candidates[0].score_detail["effect_mean"] == pytest.approx(1.0)
    assert result.candidates[0].score_detail["effect_signal"] > 0


@pytest.mark.asyncio
async def test_a_track_that_measurably_hurt_is_demoted() -> None:
    harmful = make_retrieved_candidate(track_id="t1", artist="a", score=0.8)
    neutral = make_retrieved_candidate(track_id="t2", artist="b", score=0.7)
    service = _FakeEffectScoreService(
        {"t1": _effect_score("t1", effect_mean=-1.5, n_track=8.0)}
    )
    signals = DriverPersonalizationSignals(track_scores={"t1": 1.0})

    result = await _reranker(
        settings=_effect_settings(), signals=signals, effect_service=service
    ).rerank([harmful, neutral], driver_id="d")

    assert [c.track_id for c in result.candidates] == ["t2", "t1"]
    assert result.candidates[1].score_detail["effect_signal"] < 0


@pytest.mark.asyncio
async def test_a_small_effect_weight_cannot_override_semantics() -> None:
    weak_but_effective = make_retrieved_candidate(track_id="t1", artist="a", score=0.5)
    strong_but_unproven = make_retrieved_candidate(track_id="t2", artist="b", score=0.75)
    signals = DriverPersonalizationSignals(track_scores={"t1": 1.0})

    timid = await _reranker(
        settings=_effect_settings(recommender_effect_weight=0.01),
        signals=signals,
        effect_service=_FakeEffectScoreService(
            {"t1": _effect_score("t1", effect_mean=1.0, n_track=8.0)}
        ),
    ).rerank([strong_but_unproven, weak_but_effective], driver_id="d")

    assert [c.track_id for c in timid.candidates] == ["t2", "t1"]


@pytest.mark.asyncio
async def test_effect_reranking_works_without_any_legacy_feedback() -> None:
    """The two signals are independent: a missing accept/skip history must not
    block the measured-effect signal."""

    service = _FakeEffectScoreService(
        {"t1": _effect_score("t1", effect_mean=1.0, n_track=8.0)}
    )
    candidates = [
        make_retrieved_candidate(track_id="t2", artist="b", score=0.9),
        make_retrieved_candidate(track_id="t1", artist="a", score=0.7),
    ]

    result = await _reranker(
        settings=_effect_settings(), feedback_count=0, effect_service=service
    ).rerank(candidates, driver_id="d")

    assert result.applied is True
    assert result.reason == "effect_only"
    # Effect scores were consulted despite there being no legacy feedback.
    assert service.calls == [{"track_ids": ["t2", "t1"], "driver_id": "d"}]
    assert [c.track_id for c in result.candidates] == ["t1", "t2"]


@pytest.mark.asyncio
async def test_an_effect_score_failure_degrades_to_personalisation() -> None:
    """A ranking request must not fail because the score store is unavailable."""

    service = _FakeEffectScoreService(error=RuntimeError("db down"))
    signals = DriverPersonalizationSignals(track_scores={"t1": 10.0})
    candidates = [
        make_retrieved_candidate(track_id="t2", artist="b", score=0.9),
        make_retrieved_candidate(track_id="t1", artist="a", score=0.5),
    ]

    result = await _reranker(
        settings=_effect_settings(recommender_reranker_weight_track=0.5),
        signals=signals,
        effect_service=service,
    ).rerank(candidates, driver_id="d")

    assert result.applied is True
    # Personalisation still ran, so the liked track is still promoted.
    assert result.candidates[0].track_id == "t1"
    assert "effect_mean" not in result.candidates[0].score_detail


@pytest.mark.asyncio
async def test_artist_exclusion_still_applies_alongside_the_effect_term() -> None:
    disliked = make_retrieved_candidate(track_id="t1", artist="artist_bad", score=0.95)
    ok = make_retrieved_candidate(track_id="t2", artist="artist_ok", score=0.4)
    signals = DriverPersonalizationSignals(
        artist_scores={"artist_bad": ArtistAffinity(sum_score=-9.0, negative_count=3)}
    )
    service = _FakeEffectScoreService(
        {"t1": _effect_score("t1", effect_mean=2.0, n_track=20.0)}
    )

    result = await _reranker(
        settings=_effect_settings(), signals=signals, effect_service=service
    ).rerank([disliked, ok], driver_id="d")

    assert [c.track_id for c in result.candidates] == ["t2"]


# --------------------------------------------------------------------------
# Phase 4: exploration term
# --------------------------------------------------------------------------


def _explore_pair() -> _FakeEffectScoreService:
    return _FakeEffectScoreService(
        {
            "t1": _effect_score(
                "t1", effect_mean=0.1, n_track=40.0, explore_bonus=0.05
            ),
            "t2": _effect_score("t2", effect_mean=0.0, n_track=0.0, explore_bonus=1.2),
        }
    )


@pytest.mark.asyncio
async def test_the_exploration_bonus_can_surface_a_thinly_evidenced_track() -> None:
    """Without it a negatively scored track never gets another chance and the
    catalogue keeps shrinking."""

    proven = make_retrieved_candidate(track_id="t1", artist="a", score=0.7)
    untried = make_retrieved_candidate(track_id="t2", artist="b", score=0.68)

    result = await _reranker(
        settings=_effect_settings(recommender_explore_weight=0.15),
        feedback_count=0,
        effect_service=_explore_pair(),
    ).rerank([proven, untried], driver_id="d")

    assert [c.track_id for c in result.candidates] == ["t2", "t1"]
    assert result.candidates[0].score_detail["explore_bonus"] == pytest.approx(1.2)


@pytest.mark.asyncio
async def test_a_zero_exploration_weight_disables_exploration() -> None:
    proven = make_retrieved_candidate(track_id="t1", artist="a", score=0.7)
    untried = make_retrieved_candidate(track_id="t2", artist="b", score=0.68)

    result = await _reranker(
        settings=_effect_settings(recommender_explore_weight=0.0),
        feedback_count=0,
        effect_service=_explore_pair(),
    ).rerank([proven, untried], driver_id="d")

    assert [c.track_id for c in result.candidates] == ["t1", "t2"]


# --------------------------------------------------------------------------
# Phase 4: explanations
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_track_level_effect_is_claimed_precisely() -> None:
    service = _FakeEffectScoreService(
        {"t1": _effect_score("t1", effect_mean=1.0, n_track=8.0, layer="track")}
    )

    result = await _reranker(
        settings=_effect_settings(), feedback_count=0, effect_service=service
    ).rerank([make_retrieved_candidate(track_id="t1")], driver_id="d")

    assert "this one measurably helped you before" in result.candidates[0].why


@pytest.mark.asyncio
async def test_a_generalised_effect_is_not_claimed_as_this_track() -> None:
    """Evidence from the artist or genre layer must not be reported as if this
    track itself had been measured."""

    service = _FakeEffectScoreService(
        {"t1": _effect_score("t1", effect_mean=1.0, n_track=0.0, layer="genre")}
    )

    result = await _reranker(
        settings=_effect_settings(), feedback_count=0, effect_service=service
    ).rerank([make_retrieved_candidate(track_id="t1")], driver_id="d")

    why = result.candidates[0].why
    assert "similar tracks helped you before" in why
    assert "this one measurably helped" not in why


# --------------------------------------------------------------------------
# Phase 4: A/B assignment
# --------------------------------------------------------------------------


def _ab_reranker(**overrides: object) -> PersonalizationReranker:
    return _reranker(
        settings=_effect_settings(**overrides),
        feedback_count=0,
        effect_service=_FakeEffectScoreService({"t1": _effect_score("t1")}),
    )


@pytest.mark.asyncio
async def test_the_arm_is_control_while_the_flag_is_off() -> None:
    result = await _reranker(
        signals=DriverPersonalizationSignals(track_scores={"t1": 1.0})
    ).rerank(
        [make_retrieved_candidate(track_id="t1")], driver_id="d", context_id="ctx-1"
    )

    assert result.arm == "control"


@pytest.mark.asyncio
async def test_everyone_gets_treatment_when_the_split_is_off() -> None:
    result = await _ab_reranker(recommender_effect_ab_enabled=False).rerank(
        [make_retrieved_candidate(track_id="t1")], driver_id="d", context_id="ctx-1"
    )

    assert result.arm == "treatment"
    assert result.effect_applied is True


@pytest.mark.asyncio
async def test_bucketing_is_deterministic_for_the_same_context() -> None:
    """A retried decide has to land in the same arm."""

    arms = set()
    for _ in range(5):
        result = await _ab_reranker(recommender_effect_ab_enabled=True).rerank(
            [make_retrieved_candidate(track_id="t1")],
            driver_id="d",
            context_id="ctx-stable",
        )
        arms.add(result.arm)

    assert len(arms) == 1


@pytest.mark.asyncio
async def test_the_split_separates_contexts_into_both_arms() -> None:
    arms = []
    for i in range(60):
        result = await _ab_reranker(recommender_effect_ab_enabled=True).rerank(
            [make_retrieved_candidate(track_id="t1")],
            driver_id="d",
            context_id=f"ctx-{i}",
        )
        arms.append(result.arm)

    assert "treatment" in arms
    assert "control" in arms
    # Roughly balanced at the default ratio, without asserting an exact split.
    assert 15 < arms.count("treatment") < 45


@pytest.mark.asyncio
async def test_a_zero_ratio_keeps_everyone_in_control() -> None:
    service = _FakeEffectScoreService({"t1": _effect_score("t1")})
    reranker = _reranker(
        settings=_effect_settings(
            recommender_effect_ab_enabled=True,
            recommender_effect_ab_treatment_ratio=0.0,
        ),
        feedback_count=0,
        effect_service=service,
    )

    result = await reranker.rerank(
        [make_retrieved_candidate(track_id="t1")], driver_id="d", context_id="ctx-1"
    )

    assert result.arm == "control"
    assert result.effect_applied is False
    assert service.calls == []


@pytest.mark.asyncio
async def test_a_control_bucket_does_not_consult_effect_scores() -> None:
    service = _FakeEffectScoreService({"t1": _effect_score("t1", effect_mean=2.0)})
    reranker = _reranker(
        settings=_effect_settings(
            recommender_effect_ab_enabled=True,
            recommender_effect_ab_treatment_ratio=0.0,
        ),
        signals=DriverPersonalizationSignals(track_scores={"t1": 1.0}),
        effect_service=service,
    )

    result = await reranker.rerank(
        [make_retrieved_candidate(track_id="t1")], driver_id="d", context_id="ctx-1"
    )

    assert service.calls == []
    assert result.reason == "personalized"


@pytest.mark.asyncio
async def test_bucketing_falls_back_to_the_driver_without_a_context() -> None:
    arms = set()
    for _ in range(3):
        result = await _ab_reranker(recommender_effect_ab_enabled=True).rerank(
            [make_retrieved_candidate(track_id="t1")], driver_id="driver_stable"
        )
        arms.add(result.arm)

    assert len(arms) == 1


# --- C3/C4: intervention context ---------------------------------------------

def _intervention(
    *,
    intervention_id: str = "int-1",
    attempt_no: int = 2,
    previous: list[tuple[str, str]] | None = None,
    distance_to_target: float | None = None,
) -> InterventionContext:
    return InterventionContext(
        intervention_id=intervention_id,
        attempt_no=attempt_no,
        distance_to_target=distance_to_target,
        previous_results=[
            {"track_id": track_id, "result": result}
            for track_id, result in (previous or [])
        ],
    )


@pytest.mark.asyncio
async def test_every_attempt_of_one_intervention_lands_in_the_same_arm() -> None:
    # The loop sends a fresh context_id per attempt so recommendation_id stays
    # unique. Bucketing on that would scatter one intervention across both
    # arms and "which ranking did this intervention use" would have no answer.
    settings = _FakeSettings(
        recommender_effect_rerank_enabled=True,
        recommender_effect_ab_enabled=True,
    )
    reranker = _reranker(settings=settings)
    arms = set()
    for attempt in (1, 2, 3):
        result = await reranker.rerank(
            [make_retrieved_candidate()],
            driver_id="driver_001",
            context_id=f"int-1:attempt:{attempt}",
            intervention=_intervention(attempt_no=attempt),
        )
        arms.add(result.arm)
    assert len(arms) == 1


@pytest.mark.asyncio
async def test_different_interventions_can_still_land_in_different_arms() -> None:
    settings = _FakeSettings(
        recommender_effect_rerank_enabled=True,
        recommender_effect_ab_enabled=True,
    )
    reranker = _reranker(settings=settings)
    arms = set()
    for index in range(20):
        result = await reranker.rerank(
            [make_retrieved_candidate()],
            driver_id="driver_001",
            context_id=f"int-{index}:attempt:1",
            intervention=_intervention(intervention_id=f"int-{index}"),
        )
        arms.add(result.arm)
    assert arms == {"control", "treatment"}


@pytest.mark.asyncio
async def test_bucketing_without_an_intervention_is_unchanged() -> None:
    # Pins the pre-Phase-C assignment: the key is still context_id, so these
    # buckets must not move when the intervention branch is added.
    settings = _FakeSettings(
        recommender_effect_rerank_enabled=True,
        recommender_effect_ab_enabled=True,
    )
    reranker = _reranker(settings=settings)
    arms = {}
    for context_id in ("ctx-a", "ctx-b", "ctx-c", "ctx-d"):
        result = await reranker.rerank(
            [make_retrieved_candidate()],
            driver_id="driver_001",
            context_id=context_id,
        )
        arms[context_id] = result.arm
    # Literal values, computed from sha256(context_id) at a 0.5 split before
    # the intervention branch existed. Recomputing them here would pass no
    # matter what the key became.
    assert arms == {
        "ctx-a": "control",
        "ctx-b": "control",
        "ctx-c": "control",
        "ctx-d": "control",
    }
    # driver_001 buckets to treatment, so the fallback key is exercised too.
    fallback = await reranker.rerank(
        [make_retrieved_candidate()], driver_id="driver_001"
    )
    assert fallback.arm == "treatment"


def _attrs(artist: str, genres: tuple[str, ...] = ()) -> TrackAttributes:
    return TrackAttributes(artist=artist, genres=genres)


@pytest.mark.asyncio
async def test_an_artist_whose_attempt_plateaued_is_demoted() -> None:
    strong = make_retrieved_candidate(
        track_id="spotify:track:same", artist="artist_a", score=0.90
    )
    other = make_retrieved_candidate(
        track_id="spotify:track:other", artist="artist_b", score=0.85
    )
    reranker = _reranker(
        track_attributes={"spotify:track:played": _attrs("artist_a")},
    )
    result = await reranker.rerank(
        [strong, other],
        driver_id="driver_001",
        intervention=_intervention(previous=[("spotify:track:played", "plateau")]),
    )
    # Semantically weaker, but it is not by the artist that just went nowhere.
    assert [c.track_id for c in result.candidates] == [
        "spotify:track:other",
        "spotify:track:same",
    ]
    assert strong.score_detail["repeat_penalty"] == 1.0
    assert "repeat_penalty" not in other.score_detail


@pytest.mark.asyncio
async def test_an_artist_that_improved_is_not_demoted() -> None:
    # improving and achieved are not unproductive: the loop would not be
    # re-recommending at all if the track were working.
    same = make_retrieved_candidate(
        track_id="spotify:track:same", artist="artist_a", score=0.90
    )
    other = make_retrieved_candidate(
        track_id="spotify:track:other", artist="artist_b", score=0.85
    )
    reranker = _reranker(
        track_attributes={"spotify:track:played": _attrs("artist_a")},
    )
    result = await reranker.rerank(
        [same, other],
        driver_id="driver_001",
        intervention=_intervention(previous=[("spotify:track:played", "improving")]),
    )
    assert result.candidates[0].track_id == "spotify:track:same"
    assert "repeat_penalty" not in same.score_detail


@pytest.mark.asyncio
async def test_a_shared_style_is_penalised_less_than_a_shared_artist() -> None:
    same_artist = make_retrieved_candidate(
        track_id="spotify:track:artist", artist="artist_a", score=0.9
    )
    same_genre = make_retrieved_candidate(
        track_id="spotify:track:genre",
        artist="artist_c",
        score=0.9,
        genres=("shoegaze",),
    )
    reranker = _reranker(
        track_attributes={
            "spotify:track:played": _attrs("artist_a", genres=("shoegaze",))
        },
    )
    await reranker.rerank(
        [same_artist, same_genre],
        driver_id="driver_001",
        intervention=_intervention(previous=[("spotify:track:played", "worsening")]),
    )
    assert same_artist.score_detail["repeat_penalty"] == 1.0
    assert same_genre.score_detail["repeat_penalty"] == 0.5


@pytest.mark.asyncio
async def test_a_candidate_without_style_information_is_never_style_penalised() -> None:
    # An unknown genre is not evidence of repetition.
    bare = make_retrieved_candidate(track_id="spotify:track:bare", artist="artist_c")
    reranker = _reranker(
        track_attributes={
            "spotify:track:played": _attrs("artist_a", genres=("shoegaze",))
        },
    )
    await reranker.rerank(
        [bare],
        driver_id="driver_001",
        intervention=_intervention(previous=[("spotify:track:played", "plateau")]),
    )
    assert "repeat_penalty" not in bare.score_detail


@pytest.mark.asyncio
async def test_an_unresolved_previous_artist_does_not_penalise_everything() -> None:
    # A previous track with no catalogue row buckets to _unknown, which would
    # otherwise match every candidate whose artist is also unresolved.
    unknown = make_retrieved_candidate(track_id="spotify:track:x", artist="")
    reranker = _reranker(track_attributes={"spotify:track:played": _attrs("")})
    await reranker.rerank(
        [unknown],
        driver_id="driver_001",
        intervention=_intervention(previous=[("spotify:track:played", "plateau")]),
    )
    assert "repeat_penalty" not in unknown.score_detail


@pytest.mark.asyncio
async def test_a_track_attribute_lookup_failure_degrades_to_no_penalty() -> None:
    candidate = make_retrieved_candidate(artist="artist_a")
    reranker = _reranker()
    reranker._track_attributes.fetch_track_attributes = AsyncMock(  # type: ignore[method-assign]
        side_effect=RuntimeError("catalogue down")
    )
    result = await reranker.rerank(
        [candidate],
        driver_id="driver_001",
        intervention=_intervention(previous=[("spotify:track:played", "plateau")]),
    )
    # Losing the penalty beats failing the switch and leaving the same track
    # on. With nothing else to rank by, that means an untouched passthrough.
    assert result.candidates == [candidate]
    assert "repeat_penalty" not in candidate.score_detail


@pytest.mark.asyncio
async def test_the_repeat_penalty_applies_without_any_feedback_or_effect_history() -> None:
    # Every driver starts with no feedback events and effect reranking off. If
    # the penalty needed either, C3 would silently never fire in practice.
    same = make_retrieved_candidate(
        track_id="spotify:track:same", artist="artist_a", score=0.9
    )
    other = make_retrieved_candidate(
        track_id="spotify:track:other", artist="artist_b", score=0.85
    )
    reranker = _reranker(
        feedback_count=0,
        track_attributes={"spotify:track:played": _attrs("artist_a")},
    )
    result = await reranker.rerank(
        [same, other],
        driver_id="driver_new",
        intervention=_intervention(previous=[("spotify:track:played", "plateau")]),
    )
    assert result.applied is True
    assert result.reason == "intervention_only"
    assert result.candidates[0].track_id == "spotify:track:other"


@pytest.mark.asyncio
async def test_distance_past_the_threshold_damps_the_exploration_bonus() -> None:
    # Section 8: clearly worsening -> a lower-risk candidate. The exploration
    # bonus is the only deliberate variance in the blend, so it is what gets
    # damped.
    thin = make_retrieved_candidate(
        track_id="spotify:track:thin", artist="artist_x", score=0.80
    )
    solid = make_retrieved_candidate(
        track_id="spotify:track:solid", artist="artist_y", score=0.85
    )
    settings = _FakeSettings(
        recommender_effect_rerank_enabled=True,
        recommender_explore_weight=0.6,
    )
    effect_service = _FakeEffectScoreService(
        {"spotify:track:thin": _effect_score("spotify:track:thin", explore_bonus=1.0)}
    )

    near = _reranker(settings=settings, effect_service=effect_service)
    near_result = await near.rerank(
        [thin, solid],
        driver_id="driver_001",
        intervention=_intervention(distance_to_target=0.5),
    )
    assert near_result.candidates[0].track_id == "spotify:track:thin"

    thin_far = make_retrieved_candidate(
        track_id="spotify:track:thin", artist="artist_x", score=0.80
    )
    solid_far = make_retrieved_candidate(
        track_id="spotify:track:solid", artist="artist_y", score=0.85
    )
    far = _reranker(
        settings=settings,
        effect_service=_FakeEffectScoreService(
            {
                "spotify:track:thin": _effect_score(
                    "spotify:track:thin", explore_bonus=1.0
                )
            }
        ),
    )
    far_result = await far.rerank(
        [thin_far, solid_far],
        driver_id="driver_001",
        intervention=_intervention(distance_to_target=2.2),
    )
    assert far_result.candidates[0].track_id == "spotify:track:solid"
    assert thin_far.score_detail["explore_damping"] == 0.6


@pytest.mark.asyncio
async def test_no_intervention_context_leaves_the_blend_bit_for_bit_unchanged() -> None:
    # The Phase C terms are subtracted, so they must contribute exactly 0.0
    # when no intervention is running -- not merely something small.
    settings = _FakeSettings(
        recommender_effect_rerank_enabled=True, recommender_explore_weight=0.6
    )
    candidate = make_retrieved_candidate(artist="artist_a")
    reranker = _reranker(
        settings=settings,
        effect_service=_FakeEffectScoreService(
            {candidate.track_id: _effect_score(candidate.track_id, explore_bonus=1.0)}
        ),
    )
    blend_without = reranker._blend(candidate, DriverPersonalizationSignals(), {})
    blend_with_inert = reranker._blend(
        candidate,
        DriverPersonalizationSignals(),
        {},
        repeats=None,
        conservative=False,
    )
    assert blend_without.raw_score == blend_with_inert.raw_score
    assert blend_without.repeat_penalty == 0.0
    assert blend_without.explore_damping == 0.0
