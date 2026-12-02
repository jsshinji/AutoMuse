from __future__ import annotations

import logging
import math
from dataclasses import dataclass

from tan_recommender.application.recommendation_v2.ab_bucketing import (
    CONTROL,
    TREATMENT,
    assign_arm,
    bucket_key,
)
from tan_recommender.application.recommendation_v2.effect_score_service import (
    EffectScoreService,
)
from tan_recommender.application.recommendation_v2.effect_scoring import (
    UNKNOWN_ARTIST,
    EffectScore,
    artist_key,
)
from tan_recommender.application.recommendation_v2.models import RetrievedCandidate
from tan_recommender.infrastructure.repositories.feedback_event_repository import (
    FeedbackEventRepository,
)
from tan_recommender.infrastructure.repositories.effect_score_repository import (
    EffectScoreRepository,
)
from tan_recommender.infrastructure.repositories.interaction_repository import (
    DriverPersonalizationSignals,
    InteractionRepository,
)
from tan_recommender.infrastructure.settings import get_settings
from tan_recommender.schemas.recommender_service_models import InterventionContext


logger = logging.getLogger(__name__)

# Maps the unbounded blend onto the (0, 1) range the response contract requires.
#
# Ordering is decided on the raw blend, never on this value. Clamping the blend
# instead -- as this module used to -- silently collapsed every candidate above
# 1.0 to the same score, so with more than one strong candidate the ordering was
# whatever the sort happened to leave. A logistic keeps the mapping strictly
# monotone, and unlike a min-max normalisation it does not depend on the rest of
# the candidate set, so the same blend always yields the same score and the
# confidence derived from it stays meaningful.
_SQUASH_STEEPNESS = 2.0


@dataclass(slots=True)
class RerankResult:
    candidates: list[RetrievedCandidate]
    applied: bool
    reason: str
    # Which A/B arm produced this ordering, so the two groups can be compared.
    arm: str = "control"
    effect_applied: bool = False


@dataclass(slots=True)
class _Blend:
    track_signal: float
    artist_signal: float
    raw_score: float
    rerank_score: float
    effect_signal: float = 0.0
    explore_bonus: float = 0.0
    effect_mean: float = 0.0
    effect_n: float = 0.0
    effect_layer: str | None = None
    # Both are exactly 0.0 without an intervention context, so the blend is
    # bit-for-bit what it was before Phase C.
    repeat_penalty: float = 0.0
    explore_damping: float = 0.0


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _squash(value: float) -> float:
    return 1.0 / (1.0 + math.exp(-_SQUASH_STEEPNESS * value))


def _artist_key(candidate: RetrievedCandidate) -> str:
    return artist_key(candidate.artist)


# Verdicts that make a candidate resembling that attempt a worse bet for the
# *next* attempt of the same intervention. `improving` and `achieved` are not
# here: the loop would not be re-recommending if the track were working.
_UNPRODUCTIVE_RESULTS = frozenset({"plateau", "worsening"})


@dataclass(frozen=True, slots=True)
class _RepeatProfile:
    """What the earlier attempts of this intervention already sounded like.

    Built from the loop's real-time verdicts, which are not effect evidence --
    see ``InterventionPreviousAttempt``. It is used to order the candidates of
    one intervention and is thrown away when the intervention ends.
    """

    artists: frozenset[str]
    genres: frozenset[str]

    @property
    def empty(self) -> bool:
        return not self.artists and not self.genres


def _dominant_layer(score: EffectScore) -> str | None:
    """The layer that actually carried the estimate, for traceability."""

    contributing = [layer for layer in score.layers if layer.confidence > 0]
    if not contributing:
        return None
    return max(contributing, key=lambda layer: layer.confidence).layer


class PersonalizationReranker:
    def __init__(
        self,
        effect_scores: EffectScoreService | None = None,
        track_attributes: EffectScoreRepository | None = None,
    ) -> None:
        self._settings = get_settings()
        self._feedback_events = FeedbackEventRepository()
        self._interactions = InteractionRepository()
        self._effect_scores = effect_scores or EffectScoreService()
        # Reused rather than duplicated: the artist and genre keys that steer a
        # re-recommendation have to bucket identically to the effect ledger, or
        # the two would disagree about what counts as the same artist.
        self._track_attributes = track_attributes or EffectScoreRepository()

    async def rerank(
        self,
        candidates: list[RetrievedCandidate],
        *,
        driver_id: str,
        context_id: str | None = None,
        intervention: InterventionContext | None = None,
    ) -> RerankResult:
        if not self._settings.recommender_reranker_enabled or not candidates:
            return RerankResult(candidates, applied=False, reason="disabled")

        arm = self._ab_arm(
            context_id=context_id, driver_id=driver_id, intervention=intervention
        )
        effect_enabled = (
            self._settings.recommender_effect_rerank_enabled and arm == "treatment"
        )

        signals, personalization_reason = await self._load_personalization(driver_id)
        personalization_ok = personalization_reason is None

        # Resolved before the gate below, because a re-recommendation has to
        # steer away from the artist that just went nowhere even for a driver
        # with no feedback history and with effect reranking off -- which is
        # the state every new driver starts in.
        repeats = await self._repeat_profile(intervention)
        conservative = self._is_conservative(intervention)

        # The three signals are independent. Lacking legacy accept/skip
        # feedback must not block effect reranking, and neither must block the
        # intervention ordering.
        if not personalization_ok and not effect_enabled and repeats.empty:
            return RerankResult(
                candidates,
                applied=False,
                reason=personalization_reason or "effect_disabled",
                arm=arm,
            )

        effect_scores: dict[str, EffectScore] = {}
        if effect_enabled:
            effect_scores = await self._load_effect_scores(candidates, driver_id)

        survivors = candidates
        if personalization_ok:
            excluded_artists = self._excluded_artists(signals)
            survivors = [c for c in candidates if _artist_key(c) not in excluded_artists]
            if not survivors:
                return RerankResult(
                    candidates, applied=False, reason="all_excluded", arm=arm
                )

        pairs = [
            (
                c,
                self._blend(
                    c,
                    signals,
                    effect_scores,
                    repeats=repeats,
                    conservative=conservative,
                ),
            )
            for c in survivors
        ]
        # Sort on the raw blend; the squashed score is presentation only.
        pairs.sort(key=lambda pair: pair[1].raw_score, reverse=True)
        self._annotate(pairs)

        if not personalization_ok and not effect_enabled:
            reason = "intervention_only"
        else:
            if not personalization_ok:
                reason = "effect_only"
            elif effect_enabled:
                reason = "personalized_with_effect"
            else:
                reason = "personalized"
            if not repeats.empty:
                reason = f"{reason}+intervention"
        return RerankResult(
            [c for c, _ in pairs],
            applied=True,
            reason=reason,
            arm=arm,
            effect_applied=effect_enabled,
        )

    # ------------------------------------------------------------------ gates

    async def _load_personalization(
        self,
        driver_id: str,
    ) -> tuple[DriverPersonalizationSignals, str | None]:
        count = await self._feedback_events.count_feedback_events(driver_id)
        if count < self._settings.recommender_reranker_min_feedback_events:
            return DriverPersonalizationSignals(), "insufficient_feedback"

        signals = await self._interactions.get_driver_personalization_signals(driver_id)
        if not signals.track_scores and not signals.artist_scores:
            return signals, "no_signal"
        return signals, None

    def _excluded_artists(self, signals: DriverPersonalizationSignals) -> set[str]:
        return {
            artist
            for artist, affinity in signals.artist_scores.items()
            if affinity.sum_score <= self._settings.recommender_artist_exclude_threshold
            and affinity.negative_count
            >= self._settings.recommender_artist_exclude_min_events
        }

    async def _load_effect_scores(
        self,
        candidates: list[RetrievedCandidate],
        driver_id: str,
    ) -> dict[str, EffectScore]:
        try:
            bundle = await self._effect_scores.score(
                track_ids=[c.track_id for c in candidates],
                driver_id=driver_id,
            )
        except Exception as exc:  # pragma: no cover - ranking must survive
            # Degrade to personalisation only rather than failing the request.
            logger.warning("effect scores unavailable, reranking without them: %s", exc)
            return {}
        return bundle.scores

    def _ab_arm(
        self,
        *,
        context_id: str | None,
        driver_id: str,
        intervention: InterventionContext | None = None,
    ) -> str:
        """Which arm this ordering belongs to.

        Key selection and hashing live in ``ab_bucketing`` so the audio branch
        can run its own experiment without a second copy of this logic. This
        experiment keeps the empty namespace, which is the digest it has always
        used, so no existing assignment moved.
        """

        if not self._settings.recommender_effect_rerank_enabled:
            return CONTROL
        if not self._settings.recommender_effect_ab_enabled:
            return TREATMENT

        return assign_arm(
            key=bucket_key(
                context_id=context_id,
                driver_id=driver_id,
                intervention=intervention,
            ),
            treatment_ratio=self._settings.recommender_effect_ab_treatment_ratio,
        )

    async def _repeat_profile(
        self,
        intervention: InterventionContext | None,
    ) -> _RepeatProfile:
        """Artists and styles of the attempts that went nowhere.

        The loop sends track ids and verdicts -- a queue of ids is all it
        holds -- so the artist and the genres are resolved here, from the same
        catalogue and feature tables the effect ledger reads. That keeps one
        definition of "the same artist" across both.

        Only ``previous_results`` contributes. ``previous_track_ids`` is the
        exclusion list, applied by the filter; a bare id says nothing about
        which artist to steer away from.
        """

        empty = _RepeatProfile(artists=frozenset(), genres=frozenset())
        if intervention is None:
            return empty

        unproductive = {
            previous.track_id
            for previous in intervention.previous_results
            if previous.result in _UNPRODUCTIVE_RESULTS
        }
        if not unproductive:
            return empty

        try:
            attributes = await self._track_attributes.fetch_track_attributes(
                unproductive
            )
        except Exception as exc:  # pragma: no cover - ordering must survive
            # Losing the penalty is strictly better than failing the
            # re-recommendation and leaving the driver on the same track.
            logger.warning(
                "track attributes unavailable for re-recommendation: %s", exc
            )
            return empty

        artists: set[str] = set()
        genres: set[str] = set()
        for attrs in attributes.values():
            artists.add(attrs.artist_key)
            for genre in attrs.genres:
                normalized = genre.strip().lower()
                if normalized:
                    genres.add(normalized)
        # An unresolved artist must not steer every unresolved candidate away.
        artists.discard(UNKNOWN_ARTIST)
        if not artists and not genres:
            return empty
        return _RepeatProfile(artists=frozenset(artists), genres=frozenset(genres))

    def _is_conservative(self, intervention: InterventionContext | None) -> bool:
        """Whether this re-recommendation should stop gambling.

        Section 8 asks for a lower-risk candidate once the driver is clearly
        worsening. The only deliberate variance in the blend is the exploration
        bonus -- the term that promotes tracks precisely because little is known
        about them -- so damping it is what lower-risk can honestly mean with
        the signals that exist today.
        """

        if intervention is None or intervention.distance_to_target is None:
            return False
        return (
            intervention.distance_to_target
            >= self._settings.recommender_intervention_conservative_distance
        )

    # ------------------------------------------------------------------ blend

    def _blend(
        self,
        candidate: RetrievedCandidate,
        signals: DriverPersonalizationSignals,
        effect_scores: dict[str, EffectScore],
        *,
        repeats: _RepeatProfile | None = None,
        conservative: bool = False,
    ) -> _Blend:
        track_score = signals.track_scores.get(candidate.track_id, 0.0)
        artist_affinity = signals.artist_scores.get(_artist_key(candidate))
        artist_score = artist_affinity.sum_score if artist_affinity else 0.0

        track_signal = math.tanh(
            track_score / self._settings.recommender_reranker_track_signal_scale
        )
        artist_signal = math.tanh(
            artist_score / self._settings.recommender_reranker_artist_signal_scale
        )

        effect = effect_scores.get(candidate.track_id)
        effect_signal = 0.0
        explore_bonus = 0.0
        effect_mean = 0.0
        effect_n = 0.0
        effect_layer = None
        if effect is not None:
            effect_mean = effect.effect_mean
            effect_n = effect.n_track_effective
            effect_layer = _dominant_layer(effect)
            effect_signal = math.tanh(
                effect_mean / self._settings.recommender_effect_scale
            )
            explore_bonus = effect.explore_bonus

        repeat_penalty = self._repeat_penalty(candidate, repeats)
        # Damping is a subtracted amount rather than a scaled weight so that
        # the no-intervention case adds exactly 0.0 and leaves the blend
        # bit-for-bit what it was before Phase C.
        explore_damping = 0.0
        if conservative and explore_bonus:
            surviving = _clamp01(
                self._settings.recommender_intervention_conservative_explore_factor
            )
            explore_damping = (
                self._settings.recommender_explore_weight
                * explore_bonus
                * (1.0 - surviving)
            )

        raw_score = (
            self._settings.recommender_reranker_weight_semantic * candidate.score
            + self._settings.recommender_reranker_weight_track * track_signal
            + self._settings.recommender_reranker_weight_artist * artist_signal
            + self._settings.recommender_effect_weight * effect_signal
            + self._settings.recommender_explore_weight * explore_bonus
            - self._settings.recommender_intervention_repeat_penalty_weight
            * repeat_penalty
            - explore_damping
        )

        return _Blend(
            track_signal=track_signal,
            artist_signal=artist_signal,
            raw_score=raw_score,
            rerank_score=_squash(raw_score),
            effect_signal=effect_signal,
            explore_bonus=explore_bonus,
            effect_mean=effect_mean,
            effect_n=effect_n,
            effect_layer=effect_layer,
            repeat_penalty=repeat_penalty,
            explore_damping=explore_damping,
        )

    def _repeat_penalty(
        self,
        candidate: RetrievedCandidate,
        repeats: _RepeatProfile | None,
    ) -> float:
        """How much this candidate resembles an attempt that went nowhere.

        Same artist is the strong case and scores 1.0. Sharing styles is a
        weaker signal, so it is scaled down and made proportional to how much
        of the candidate is already-tried territory. A candidate with no style
        information is never penalised on style: an unknown genre is not
        evidence of repetition.
        """

        if repeats is None or repeats.empty:
            return 0.0

        if _artist_key(candidate) in repeats.artists:
            return 1.0

        if not candidate.genres or not repeats.genres:
            return 0.0
        overlap = sum(1 for genre in candidate.genres if genre in repeats.genres)
        ratio = overlap / len(candidate.genres)
        return _clamp01(
            ratio * self._settings.recommender_intervention_genre_penalty_ratio
        )

    def _annotate(self, pairs: list[tuple[RetrievedCandidate, _Blend]]) -> None:
        for candidate, blend in pairs:
            candidate.score_detail["track_affinity"] = round(blend.track_signal, 6)
            candidate.score_detail["artist_affinity"] = round(blend.artist_signal, 6)
            candidate.score_detail["rerank_raw"] = round(blend.raw_score, 6)
            candidate.score_detail["rerank_score"] = round(blend.rerank_score, 6)
            candidate.score = blend.rerank_score

            if blend.effect_layer is not None:
                candidate.score_detail["effect_mean"] = round(blend.effect_mean, 6)
                candidate.score_detail["effect_signal"] = round(blend.effect_signal, 6)
                candidate.score_detail["effect_n"] = round(blend.effect_n, 6)
                candidate.score_detail["explore_bonus"] = round(blend.explore_bonus, 6)

            # Written only when they fired, so a non-intervention response
            # carries exactly the keys it carried before Phase C.
            if blend.repeat_penalty:
                candidate.score_detail["repeat_penalty"] = round(blend.repeat_penalty, 6)
            if blend.explore_damping:
                candidate.score_detail["explore_damping"] = round(
                    blend.explore_damping, 6
                )

            self._explain(candidate, blend)

    def _explain(self, candidate: RetrievedCandidate, blend: _Blend) -> None:
        # Only claim a measured effect when the evidence came from this track
        # rather than from an artist- or genre-level fallback.
        if blend.effect_mean > 0.05 and blend.effect_layer == "track":
            candidate.why = f"{candidate.why}; this one measurably helped you before"
        elif blend.effect_mean > 0.05:
            candidate.why = f"{candidate.why}; similar tracks helped you before"
        elif blend.track_signal > 0.05:
            candidate.why = f"{candidate.why}; you've liked this track before"
        elif blend.artist_signal > 0.05:
            candidate.why = f"{candidate.why}; you like this artist"


__all__ = ["PersonalizationReranker", "RerankResult"]
