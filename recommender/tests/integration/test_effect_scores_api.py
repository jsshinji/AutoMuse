"""GET /v1/debug/effect-scores.

Phase 3 of the self-improving reranker. The service is mocked so the endpoint can
be exercised without a database.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import tan_recommender.app.main as main_mod
from tan_recommender.app.main import app
from tan_recommender.application.recommendation_v2.effect_score_service import (
    EffectScoreBundle,
)
from tan_recommender.application.recommendation_v2.effect_scoring import (
    EffectEvent,
    EffectScoringParams,
    TrackAttributes,
    build_statistics,
    score_candidates,
)


ENDPOINT = "/v1/debug/effect-scores"
NOW = datetime(2026, 8, 3, 12, 0, tzinfo=UTC)
TRACK_A = "spotify:track:aaa"
TRACK_B = "spotify:track:bbb"


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _bundle(track_ids: list[str], *, events: int = 4) -> EffectScoreBundle:
    evts = [
        EffectEvent(
            track_id=TRACK_A,
            driver_id="driver_001",
            provisional_grade="good",
            occurred_at_utc=NOW,
            target_effect="calm_down",
            baseline_band=5,
            oriented_gain=2.0,
        )
        for _ in range(events)
    ]
    attrs = {TRACK_A: TrackAttributes(artist="Artist A", genres=("jazz",))}
    params = EffectScoringParams()
    stats = build_statistics(evts, attrs, params, now=NOW)
    return EffectScoreBundle(
        scores=score_candidates(track_ids, stats, attrs, driver_id="driver_001"),
        statistics=stats,
        events=evts,
    )


def test_scores_are_returned_with_a_full_layer_trace(client: TestClient) -> None:
    """Traceability is the Phase 3 acceptance criterion."""

    main_mod.effect_score_service.score = AsyncMock(  # type: ignore[method-assign]
        return_value=_bundle([TRACK_A, TRACK_B])
    )

    response = client.get(
        ENDPOINT,
        params={"track_ids": [TRACK_A, TRACK_B], "driver_id": "driver_001"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["driver_id"] == "driver_001"
    assert {entry["track_id"] for entry in payload["scores"]} == {TRACK_A, TRACK_B}
    entry = next(e for e in payload["scores"] if e["track_id"] == TRACK_A)
    assert [layer["layer"] for layer in entry["layers"]] == ["track", "artist", "genre"]
    assert entry["n_track_effective"] == pytest.approx(4.0)


def test_the_response_echoes_the_parameters_in_effect(client: TestClient) -> None:
    """A score is meaningless without knowing what produced it."""

    main_mod.effect_score_service.score = AsyncMock(return_value=_bundle([TRACK_A]))  # type: ignore[method-assign]

    payload = client.get(ENDPOINT, params={"track_ids": [TRACK_A]}).json()

    for key in (
        "window_days",
        "half_life_days",
        "shrinkage_k",
        "grade_threshold",
        "residualize_min_n",
        "layer_prior_track",
        "layer_prior_artist",
        "layer_prior_genre",
        "layer_credibility_k",
        "personal_k",
        "explore_c",
    ):
        assert key in payload["params"]


def test_the_trace_exposes_the_evidence_behind_the_scores(
    client: TestClient,
) -> None:
    main_mod.effect_score_service.score = AsyncMock(return_value=_bundle([TRACK_A]))  # type: ignore[method-assign]

    trace = client.get(ENDPOINT, params={"track_ids": [TRACK_A]}).json()["trace"]

    assert trace["events_in_window"] == 4
    assert trace["events_scored"] == 4
    assert "grade_distribution" in trace
    assert "grade_shift_from_residualisation" in trace
    assert trace["baseline_bands"][0]["baseline_band"] == 5


def test_no_track_ids_returns_an_empty_score_list(client: TestClient) -> None:
    main_mod.effect_score_service.score = AsyncMock(return_value=_bundle([]))  # type: ignore[method-assign]

    response = client.get(ENDPOINT)

    assert response.status_code == 200
    assert response.json()["scores"] == []


def test_driver_id_is_optional(client: TestClient) -> None:
    main_mod.effect_score_service.score = AsyncMock(return_value=_bundle([TRACK_A]))  # type: ignore[method-assign]

    response = client.get(ENDPOINT, params={"track_ids": [TRACK_A]})

    assert response.status_code == 200
    assert response.json()["driver_id"] is None
    assert main_mod.effect_score_service.score.call_args.kwargs["driver_id"] is None


def test_the_endpoint_does_not_touch_the_decide_path(client: TestClient) -> None:
    """Phase 3 computes scores; ranking is untouched until Phase 4."""

    main_mod.effect_score_service.score = AsyncMock(return_value=_bundle([TRACK_A]))  # type: ignore[method-assign]
    main_mod.recommendation_service.decide = AsyncMock()  # type: ignore[method-assign]

    client.get(ENDPOINT, params={"track_ids": [TRACK_A]})

    main_mod.recommendation_service.decide.assert_not_awaited()
