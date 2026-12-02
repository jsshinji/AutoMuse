"""Convert a driver-state target into the short caption style CLAP expects."""

from __future__ import annotations

from tan_recommender.schemas.recommender_service_models import RecommendationDecideRequest


AUDIO_EFFECT_QUERIES = {
    "calm_down": (
        "calm, relaxing, low-energy music with a slow tempo, gentle dynamics, "
        "a peaceful mood, warm instruments, and minimal percussion"
    ),
    "refresh_up": (
        "energetic, upbeat, high-energy music with a fast tempo, bright instruments, "
        "a motivating mood, and strong driving percussion"
    ),
}


class AudioQueryAdapter:
    """Deterministic v1 adapter validated by the M2b anchor-query experiment."""

    prompt_version = "v1"

    @property
    def known_queries(self) -> frozenset[str]:
        """Every string ``adapt`` can return, when that set is finite.

        ``profile`` caches the CLAP embedding of these and only these, which
        keeps the local CLAP endpoint off the ``/decide`` hot path. A future
        adapter that builds a query per request returns an empty set here, and
        caching then switches itself off instead of growing without bound.
        """

        return frozenset(AUDIO_EFFECT_QUERIES.values())

    def adapt(self, request: RecommendationDecideRequest) -> str:
        try:
            return AUDIO_EFFECT_QUERIES[request.target_effect]
        except KeyError as exc:  # pragma: no cover - request schema rejects this first
            raise ValueError(f"unsupported target_effect: {request.target_effect}") from exc
