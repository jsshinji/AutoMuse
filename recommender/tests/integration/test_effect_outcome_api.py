"""POST /v1/recommendations/effect-outcome and the debug listing.

Phase 2 of the self-improving reranker. The recorder and repository are mocked
so the endpoints can be exercised without a database.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import tan_recommender.app.main as main_mod
from tan_recommender.app.main import app
from tan_recommender.schemas.recommender_service_models import (
    RecommendationEffectOutcomeResponse,
)


ENDPOINT = "/v1/recommendations/effect-outcome"


def _body(**overrides: object) -> dict:
    body: dict[str, object] = {
        "play_session_id": "11111111-1111-1111-1111-111111111111",
        "context_id": "ctx-1",
        "driver_id": "driver_001",
        "track_id": "spotify:track:aaa",
        "target_effect": "calm_down",
        "baseline_mean": 4.2,
        "baseline_n": 6,
        "effect_mean": 2.1,
        "effect_n": 24,
        "coverage_ratio": 0.93,
        "oriented_gain": 2.1,
        "provisional_grade": "good",
        "rule_version": "v1",
        "occurred_at_utc": "2026-08-03T12:00:00Z",
        "metadata": {"prev_track_id": "spotify:track:bbb"},
    }
    body.update(overrides)
    return body


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_a_valid_outcome_is_accepted(client: TestClient) -> None:
    main_mod.recommendation_service.ingest_effect_outcome = AsyncMock(  # type: ignore[method-assign]
        return_value=RecommendationEffectOutcomeResponse(
            play_session_id="11111111-1111-1111-1111-111111111111",
            result="accepted",
            event_key="outcome:11111111-1111-1111-1111-111111111111",
            baseline_band=4,
        )
    )

    response = client.post(ENDPOINT, json=_body())

    assert response.status_code == 200
    payload = response.json()
    assert payload["result"] == "accepted"
    assert payload["baseline_band"] == 4
    main_mod.recommendation_service.ingest_effect_outcome.assert_awaited_once()
    forwarded = main_mod.recommendation_service.ingest_effect_outcome.call_args.args[0]
    assert forwarded.metadata == {"prev_track_id": "spotify:track:bbb"}


def test_redelivery_reports_duplicate(client: TestClient) -> None:
    main_mod.recommendation_service.ingest_effect_outcome = AsyncMock(  # type: ignore[method-assign]
        return_value=RecommendationEffectOutcomeResponse(
            play_session_id="s1", result="duplicate", event_key="outcome:s1"
        )
    )

    response = client.post(ENDPOINT, json=_body())

    assert response.status_code == 200
    assert response.json()["result"] == "duplicate"


def test_a_storage_failure_returns_503_so_the_sender_retries(
    client: TestClient,
) -> None:
    """Reporting success on a failed write would silently lose the measurement."""

    main_mod.recommendation_service.ingest_effect_outcome = AsyncMock(  # type: ignore[method-assign]
        side_effect=OperationalError("insert", {}, Exception("db down"))
    )

    response = client.post(ENDPOINT, json=_body())

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["code"] == "EFFECT_OUTCOME_STORAGE_UNAVAILABLE"
    assert "idempotent" in detail["message"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"provisional_grade": "excellent"},
        {"baseline_mean": 0.4},
        {"effect_mean": 7.0},
        {"oriented_gain": 9.0},
        {"coverage_ratio": 2.0},
        {"target_effect": "energise"},
        {"play_session_id": ""},
        {"rule_version": ""},
        {"skip_at_ms": -1},
    ],
)
def test_contract_violations_are_rejected(
    client: TestClient, overrides: dict
) -> None:
    main_mod.recommendation_service.ingest_effect_outcome = AsyncMock()  # type: ignore[method-assign]

    response = client.post(ENDPOINT, json=_body(**overrides))

    assert response.status_code == 422
    main_mod.recommendation_service.ingest_effect_outcome.assert_not_awaited()


def test_a_minimal_unknown_outcome_is_accepted(client: TestClient) -> None:
    """An outcome with no usable Fusion still has to be storable."""

    main_mod.recommendation_service.ingest_effect_outcome = AsyncMock(  # type: ignore[method-assign]
        return_value=RecommendationEffectOutcomeResponse(
            play_session_id="s1", result="accepted", event_key="outcome:s1"
        )
    )

    response = client.post(
        ENDPOINT,
        json={
            "play_session_id": "s1",
            "context_id": "ctx-1",
            "driver_id": "driver_001",
            "track_id": "spotify:track:aaa",
            "provisional_grade": "unknown",
            "unknown_reason": "low_coverage",
            "rule_version": "v1",
            "occurred_at_utc": "2026-08-03T12:00:00Z",
        },
    )

    assert response.status_code == 200
    assert response.json()["result"] == "accepted"


def test_debug_listing_exposes_grades_and_baseline_band_stats(
    client: TestClient,
) -> None:
    repo = main_mod.track_effect_event_repository
    repo.count_events = AsyncMock(return_value=7)  # type: ignore[method-assign]
    repo.list_recent = AsyncMock(  # type: ignore[method-assign]
        return_value=[{"track_id": "spotify:track:aaa", "provisional_grade": "good"}]
    )
    repo.grade_distribution = AsyncMock(  # type: ignore[method-assign]
        return_value=[
            {"provisional_grade": "good", "unknown_reason": None, "n": 4},
            {"provisional_grade": "unknown", "unknown_reason": "low_coverage", "n": 3},
        ]
    )
    repo.baseline_band_stats = AsyncMock(  # type: ignore[method-assign]
        return_value=[
            {
                "target_effect": "calm_down",
                "baseline_band": 5,
                "n": 4,
                "mean_oriented_gain": 1.9,
                "stdev_oriented_gain": 0.4,
            }
        ]
    )

    response = client.get("/v1/debug/effect-outcomes", params={"limit": 10})

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_events"] == 7
    assert payload["grade_distribution"][1]["unknown_reason"] == "low_coverage"
    # The regression-to-the-mean bias residualisation will subtract, visible
    # during the observation period.
    assert payload["baseline_band_stats"][0]["mean_oriented_gain"] == 1.9


def test_debug_listing_validates_the_limit(client: TestClient) -> None:
    assert (
        client.get("/v1/debug/effect-outcomes", params={"limit": 0}).status_code == 422
    )
    assert (
        client.get("/v1/debug/effect-outcomes", params={"limit": 9999}).status_code
        == 422
    )
