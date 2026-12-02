from __future__ import annotations

from datetime import UTC, datetime

from tools.mock_event_trigger_ui import (
    build_event_and_decision_request,
    build_player_autoplay_html,
    infer_event_type,
    parse_csv,
)


def test_parse_csv_trims_and_removes_empty_values() -> None:
    assert parse_csv("jazz, lofi,, pop ") == ["jazz", "lofi", "pop"]


def test_infer_event_type_prioritizes_unsafe_scene() -> None:
    event_type = infer_event_type(
        manual_event_type="auto",
        emotion_label="anxious",
        stress_score=0.8,
        fatigue_score=0.8,
        road_type="highway",
        weather="rain",
        traffic_density="high",
        continuous_drive_min=130,
    )

    assert event_type == "unsafe_scene"


def test_build_event_and_decision_request_creates_valid_stress_payload() -> None:
    event_trigger, request = build_event_and_decision_request(
        driver_id="driver_001",
        manual_event_type="auto",
        execution_mode="autoplay",
        autoplay_allowed=True,
        avoid_high_arousal=True,
        emotion_label="anxious",
        emotion_score=0.72,
        stress_score=0.68,
        fatigue_score=0.31,
        heart_rate_bpm=92,
        road_type="highway",
        speed_kmh=96,
        traffic_density="moderate",
        continuous_drive_min=85,
        weather="light_rain",
        cabin_mode="normal",
        local_time="19:20",
        preferred_genres="jazz,lofi",
        disliked_genres="hard_metal",
        familiar_artists="artist_a,artist_b",
        age_band="30-39",
        prefers_calm_voice=True,
        music_during_highway=True,
        now=datetime(2026, 5, 6, 3, 10, tzinfo=UTC),
    )

    assert event_trigger == {
        "event_id": "evt-20260506-031000",
        "event_type": "stress_high",
        "event_time_utc": "2026-05-06T03:10:00Z",
        "driver_id": "driver_001",
    }
    assert request["context_id"] == "ctx-20260506-031000"
    assert request["event_type"] == "stress_high"
    assert request["intent"] == "music_mood_regulation"
    assert request["policy_constraints"]["avoid_high_arousal"] is True
    assert request["user_profile"]["music_preferences"]["preferred_genres"] == ["jazz", "lofi"]


def test_build_player_autoplay_html_targets_context_and_driver() -> None:
    html = build_player_autoplay_html(
        backend_url="http://127.0.0.1:8080",
        driver_id="driver_001",
        response={
            "context_id": "ctx-20260627-120000",
            "playback_action": {
                "action": "play",
                "autoplay": True,
                "track_id": "spotify:track:top001",
            },
            "recommendations": [
                {
                    "track_id": "spotify:track:top001",
                    "title": "Top Track",
                    "artist": "Top Artist",
                    "why": "ranked first",
                }
            ],
        },
    )

    assert "/poc/music/player/test?" in html
    assert "driver_id=driver_001" in html
    assert "context_id=ctx-20260627-120000" in html
    assert "autoplay=1" in html
    assert "window.open" in html


def test_build_player_autoplay_html_suppresses_recommend_only() -> None:
    html = build_player_autoplay_html(
        backend_url="http://127.0.0.1:8080",
        driver_id="driver_001",
        response={
            "context_id": "ctx-unsafe",
            "playback_action": {
                "action": "none",
                "autoplay": False,
                "track_id": "spotify:track:top001",
            },
            "recommendations": [
                {"track_id": "spotify:track:top001", "title": "Top", "artist": "Artist"}
            ],
        },
    )

    assert html == ""