from __future__ import annotations

import logging
import re

import httpx

from app.infra.repositories.recommendation_repository import RecommendationRepository
from app.infra.latest_decision import latest_decision_store
from app.infra.settings import get_settings
from app.schemas.recommender_service_models import (
    RecommendationDecideRequest,
    RecommenderCandidatePolicy,
    RecommenderDrivingSummary,
    RecommenderSafetyContext,
    RecommenderStateSummary,
)
from app.schemas.request_models import MusicDecisionRequest
from app.schemas.response_models import (
    Decision,
    MusicDecisionResponse,
    MusicStrategy,
    PlaybackAction,
    Recommendation,
    Trace,
    ToolCallTrace,
)
from app.services.intervention.starter import (
    InterventionStarter,
    SuppressionDecision,
)
from app.services.music_recommender_client import MusicRecommenderClient
from app.services.playback_observation.service import get_observation_service
from app.services.rule_engine import RuleEngine


logger = logging.getLogger(__name__)


def _normalize_candidate_source_tag(value: str) -> str:
    source = value.strip().lower()
    if not source:
        return "none"
    normalized = re.sub(r"[^a-z0-9._:-]+", "_", source)
    return normalized[:64] or "none"


def _effect_arm_rule_hit(tool_calls: list[dict[str, object]]) -> str | None:
    """Keep the downstream A/B arm in the existing, persistence-safe trace shape."""
    personalize_status = next(
        (
            tool_call.get("status")
            for tool_call in tool_calls
            if tool_call.get("name") == "reranker.personalize"
        ),
        None,
    )
    if personalize_status in {None, "disabled"}:
        return None
    for tool_call in tool_calls:
        if tool_call.get("name") != "reranker.effect_arm":
            continue
        arm = tool_call.get("status")
        if arm in {"control", "treatment"}:
            return f"effect_arm:{arm}"
    return None


class DecisionService:
    def __init__(self) -> None:
        self._rules = RuleEngine()
        self._recommender = MusicRecommenderClient()
        self._repo = RecommendationRepository()
        self._intervention = InterventionStarter()

    async def decide(self, payload: MusicDecisionRequest) -> MusicDecisionResponse:
        target_effect, reasons, unsafe_scene = self._rules.evaluate(payload)
        unsafe_scene = unsafe_scene or payload.event_type == "unsafe_scene"
        driver_id = payload.user_profile.driver_id
        # Sampled here, at the trigger, and not where the session is opened
        # further down. The recommender round trip can take minutes on a local
        # model, and the observer's pre-roll buffer only holds 60 seconds, so a
        # baseline read afterwards would describe the driver well after the
        # stress that justified the trigger -- understating the distance the
        # intervention then has to close.
        baseline = self._baseline()
        recommender_request = RecommendationDecideRequest(
            request_id=payload.context_id,
            context_id=payload.context_id,
            driver_id=driver_id,
            target_effect=target_effect,
            event_type=payload.event_type,
            safety_context=RecommenderSafetyContext(
                unsafe_scene=unsafe_scene,
                avoid_high_arousal=payload.policy_constraints.avoid_high_arousal,
                autoplay_allowed=payload.policy_constraints.autoplay_allowed,
            ),
            music_preferences=payload.user_profile.music_preferences,
            state_summary=RecommenderStateSummary(
                emotion_label=payload.current_state.emotion.label,
                emotion_score=payload.current_state.emotion.score,
                fatigue_score=payload.current_state.fatigue.score,
                stress_score=payload.current_state.stress.score,
                heart_rate_bpm=payload.current_state.vitals.heart_rate_bpm,
            ),
            driving_summary=RecommenderDrivingSummary(
                road_type=payload.driving_context.road_type,
                traffic_density=payload.driving_context.traffic_density,
                speed_kmh=payload.driving_context.speed_kmh,
                continuous_drive_min=payload.driving_context.continuous_drive_min,
                weather=payload.environment.weather,
                cabin_mode=payload.environment.cabin_mode,
                local_time=payload.environment.local_time,
            ),
            candidate_policy=RecommenderCandidatePolicy(limit=3),
        )
        if target_effect == "calm_down":
            music_strategy = MusicStrategy(
                tempo_bpm_range=(60, 85),
                energy_level="low",
                valence="positive",
                genre_bias=payload.user_profile.music_preferences.preferred_genres[:2],
                avoid=payload.user_profile.music_preferences.disliked_genres
                + ["high_arousal_edm"],
            )
        else:
            music_strategy = MusicStrategy(
                tempo_bpm_range=(90, 115),
                energy_level="medium",
                valence="positive",
                genre_bias=payload.user_profile.music_preferences.preferred_genres[:2],
                avoid=payload.user_profile.music_preferences.disliked_genres,
            )

        recommender_status = "ok"
        recommender_strategy = "unknown"
        candidate_source_tag = "none"
        confidence = 0.35
        recommender_items = []
        effect_arm_rule_hit: str | None = None
        try:
            recommender_response = await self._recommender.decide(recommender_request)
            recommender_items = recommender_response.recommendations
            confidence = recommender_response.confidence
            candidate_source_tag = _normalize_candidate_source_tag(
                recommender_response.candidate_source
            )
            recommender_strategy = recommender_response.trace.strategy or "unknown"
            effect_arm_rule_hit = _effect_arm_rule_hit(
                recommender_response.trace.tool_calls
            )
        except Exception as exc:
            recommender_status = (
                "timeout" if isinstance(exc, httpx.TimeoutException) else "error"
            )
            logger.warning(
                "decision degraded because remote recommender failed: %s", exc
            )
            reasons.append(f"remote recommender {recommender_status}: degraded")

        recommendations = [
            Recommendation(
                track_id=item.track_id,
                title=item.title,
                artist=item.artist,
                album=item.album,
                image_url=item.image_url,
                external_url=item.external_url,
                why=item.why,
            )
            for item in recommender_items
        ]

        autoplay = (
            payload.execution_mode == "autoplay"
            and payload.policy_constraints.autoplay_allowed
        )
        if unsafe_scene:
            autoplay = False
            reasons.append("unsafe_scene detected: force recommend_only")

        selected_track = recommendations[0].track_id if recommendations else None
        if not selected_track:
            autoplay = False
        # Decide takeover only once we have a playable replacement. Keep the
        # actual event type for ranking, audit, and subsequent recommendations.
        operator_takeover = payload.trigger_source == "operator" and autoplay
        suppression = await self._check_active_intervention(
            "manual_request" if operator_takeover else payload.event_type, driver_id
        )
        if suppression.suppress:
            # The loop is already steering this driver. Candidates are still
            # returned, for display and for debugging, but nothing here may
            # start playback alongside it.
            autoplay = False
        action = "play" if autoplay and selected_track else "none"

        scored_rows = [
            {
                "rank": idx,
                "track_id": item.track_id,
                "title": item.title,
                "artist": item.artist,
                "score_final": item.score,
                "score_detail_json": item.score_detail,
                "why": item.why,
                "selected": item.track_id == selected_track,
            }
            for idx, item in enumerate(recommender_items)
        ]

        response = MusicDecisionResponse(
            context_id=payload.context_id,
            decision=Decision(
                target_effect=target_effect,
                reason=reasons,
                confidence=confidence,
            ),
            music_strategy=music_strategy,
            recommendations=recommendations,
            playback_action=PlaybackAction(
                action=action,
                autoplay=autoplay,
                track_id=selected_track,
            ),
            degraded=not bool(recommendations),
            trace=Trace(
                rule_hits=(["unsafe_scene"] if unsafe_scene else [])
                + [
                    f"strategy:{recommender_strategy}",
                    f"candidate_source:{candidate_source_tag}",
                ]
                + ([effect_arm_rule_hit] if effect_arm_rule_hit else [])
                + list(suppression.rule_hits),
                tool_calls=[
                    ToolCallTrace(
                        name=f"candidate_provider.{candidate_source_tag}",
                        status=recommender_status,
                        latency_ms=0,
                    ),
                    ToolCallTrace(
                        name="llm.rank_tracks",
                        status=recommender_status,
                        latency_ms=0,
                    ),
                    ToolCallTrace(
                        name="recommender.rerank",
                        status=recommender_status,
                        latency_ms=0,
                    ),
                ],
            ),
        )
        latest_decision_store.save(response)

        try:
            await self._repo.save_snapshot_and_items(
                response=response,
                driver_id=driver_id,
                strategy=recommender_strategy,
                event_type=payload.event_type,
                scored_items=scored_rows,
            )
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("decision snapshot save skipped: %s", exc)

        if not autoplay:
            # A live coordinator can start playback even without a UI player.
            # Never queue a recommendation-only decision for later execution.
            return response

        await self._open_intervention(
            context_id=payload.context_id,
            driver_id=driver_id,
            target_effect=target_effect,
            track_ids=[item.track_id for item in recommendations],
            baseline=baseline,
            decide_request=recommender_request,
        )

        return response

    async def _check_active_intervention(
        self,
        event_type: str,
        driver_id: str,
    ) -> SuppressionDecision:
        """Whether an active intervention should hold this trigger back.

        Never allowed to fail the recommendation: an error reading the session
        is not a reason to stop recommending music, so it degrades to "do not
        suppress" and the loop simply sees one more trigger than it needed to.
        """

        try:
            return await self._intervention.evaluate_trigger(
                driver_id=driver_id,
                event_type=event_type,
            )
        except Exception as exc:  # pragma: no cover - must never fail /decide
            logger.warning("intervention suppression check skipped: %s", exc)
            return SuppressionDecision(suppress=False)

    async def _open_intervention(
        self,
        *,
        context_id: str,
        driver_id: str,
        target_effect: str | None,
        track_ids: list[str],
        baseline: tuple[float | None, int],
        decide_request: RecommendationDecideRequest | None = None,
    ) -> None:
        """Open a shadow intervention session for this trigger.

        Deliberately after the response has been fully built, and deliberately
        without touching it: Phase A must not change ``/decide`` in any
        observable way. Failure is logged and swallowed, exactly like the
        snapshot save above -- a recommendation must never fail because the
        shadow loop could not start.

        ``baseline`` is passed in rather than read here, because by this point
        the recommender call has already happened and the pre-roll buffer no
        longer reaches back to the trigger. See ``decide``.
        """

        if not track_ids:
            return

        baseline_mean, baseline_n = baseline
        try:
            await self._intervention.open(
                context_id=context_id,
                driver_id=driver_id,
                target_effect=target_effect,
                track_ids=track_ids,
                baseline_fusion_mean=baseline_mean,
                baseline_n=baseline_n,
                # Phase C rebuilds a re-recommendation from this, refreshed
                # with the live reading. Nothing else persists the request.
                decide_request=decide_request,
            )
        except Exception as exc:  # pragma: no cover - must never fail /decide
            logger.warning("intervention session not opened for %s: %s", context_id, exc)

    @staticmethod
    def _baseline() -> tuple[float | None, int]:
        """Fusion just before the trigger, from the observer's pre-roll buffer.

        Absent when observation is disabled, which leaves the session without a
        baseline. That is recorded honestly rather than substituted for: the
        evaluator reports ``no_progress_reference`` instead of inventing one.
        """

        observer = get_observation_service()
        if observer is None:
            return None, 0
        settings = get_settings()
        return observer.baseline_snapshot(settings.observation_baseline_window_sec)

