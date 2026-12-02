from __future__ import annotations

from fastapi.testclient import TestClient

from app.api import routes_player
from app.infra.latest_decision import latest_decision_store
from app.main import app
from app.schemas.response_models import (
    Decision,
    MusicDecisionResponse,
    MusicStrategy,
    PlaybackAction,
    Recommendation,
)


def test_player_resolve_returns_mock_track_without_spotify_token() -> None:
    client = TestClient(app)

    response = client.post(
        "/poc/music/player/resolve",
        json={"title": "Evening Drive", "artist": "artist_a", "market": "JP"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "mocked"
    assert data["selected"]["track_uri"] == "spotify:track:001"
    assert data["selected"]["title"] == "Evening Drive"
    assert data["selected"]["artist"] == "artist_a"


def test_player_test_page_is_served() -> None:
    client = TestClient(app)

    response = client.get("/poc/music/player/test")

    assert response.status_code == 200
    assert "TAN Spotify Player Test" in response.text
    assert "https://sdk.scdn.co/spotify-player.js" in response.text
    assert "Latest Recommendations" in response.text
    assert 'id="driverIdInput"' in response.text
    assert "recommendations-panel" in response.text
    assert "current-track-panel" in response.text
    assert "recommendation-cover" in response.text
    assert "/player/latest-recommendations" in response.text
    assert "Observation" in response.text
    assert "/observation/ingest" in response.text
    assert "Submit Observation" in response.text
    assert "Route A CF" not in response.text
    assert "/sync/spotify" not in response.text
    assert "/recommender/rebuild" not in response.text


def test_latest_recommendations_returns_latest_decision_response() -> None:
    latest_decision_store.save(
        MusicDecisionResponse(
            context_id="ctx-latest-test-001",
            decision=Decision(
                target_effect="calm_down",
                reason=["test"],
                confidence=0.8,
            ),
            music_strategy=MusicStrategy(
                tempo_bpm_range=(60, 85),
                energy_level="low",
                valence="positive",
            ),
            recommendations=[
                Recommendation(
                    track_id="spotify:track:test001",
                    title="Latest Track",
                    artist="Latest Artist",
                    album="Latest Album",
                    image_url="https://example.com/latest.jpg",
                    why="test recommendation",
                )
            ],
            playback_action=PlaybackAction(
                action="play",
                autoplay=True,
                track_id="spotify:track:test001",
            ),
        )
    )
    client = TestClient(app)

    response = client.get(
        "/poc/music/player/latest-recommendations",
        params={"context_id": "ctx-latest-test-001"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["context_id"] == "ctx-latest-test-001"
    assert data["target_effect"] == "calm_down"
    assert data["playback_track_id"] == "spotify:track:test001"
    assert data["recommendations"][0]["track_id"] == "spotify:track:test001"
    assert data["recommendations"][0]["album"] == "Latest Album"
    assert data["recommendations"][0]["image_url"] == "https://example.com/latest.jpg"
    latest_decision_store.clear()


def test_player_token_returns_404_when_not_authorized() -> None:
    client = TestClient(app)

    response = client.get("/poc/music/player/token")

    assert response.status_code == 404


def test_player_login_returns_redirect_when_oauth_is_configured() -> None:
    client = TestClient(app)

    response = client.get(
        "/poc/music/player/login",
        params={"return_url": "http://127.0.0.1:8080/poc/music/player/test?autoplay=1"},
        follow_redirects=False,
    )

    assert response.status_code == 302
    location = response.headers["location"]
    assert "127.0.0.1:18090/v1/spotify/login" in location
    assert "driver_id=driver_001" in location
    assert "return_url=" in location
    assert "scope=" in location
    assert "streaming" in location
    assert "user-read-email" in location
    assert "user-read-private" in location
    assert "show_dialog=true" in location
    assert "force_reauthorize=true" in location


def test_player_token_rejects_oauth_token_missing_web_sdk_identity_scopes(monkeypatch) -> None:
    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "available": True,
                "access_token": "token-without-streaming",
                "token_type": "Bearer",
                "scope": "streaming user-modify-playback-state",
                "expires_in": 3000,
                "source": "oauth",
            }

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self) -> "FakeAsyncClient":
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def get(self, *args, **kwargs) -> FakeResponse:
            return FakeResponse()

    monkeypatch.setattr(routes_player.httpx, "AsyncClient", FakeAsyncClient)
    client = TestClient(app)

    response = client.get("/poc/music/player/token")

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "SPOTIFY_SCOPE_MISSING"
    assert response.json()["detail"]["missing_scopes"] == ["user-read-email", "user-read-private"]


def test_playback_execute_keeps_mock_success_without_spotify_token() -> None:
    client = TestClient(app)

    response = client.post(
        "/poc/music/playback/execute",
        json={
            "context_id": "ctx-player-test-001",
            "device_id": "web-sdk-device-001",
            "action": "play",
            "track_id": "spotify:track:001",
            "autoplay": True,
            "policy_constraints": {
                "avoid_high_arousal": True,
                "autoplay_allowed": True,
            },
            "idempotency_key": "ctx-player-test-001:play",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "ok"
    assert data["provider_status"] == "success"
    assert data["action_executed"] == "play"
    assert data["message"] == "mock playback started"
