"""The four operator presets, turned into a mimamori ``MusicDecisionRequest``.

Ported from ``mimamori/backend/tools/mock_event_trigger_ui.py`` (the Gradio mock
trigger screen). This service may not import mimamori, so the request is built
here and the tests check it against
``mimamori/docs/contracts/music_decision_request.schema.json``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from tan_ui.events import iso, utc_now


@dataclass(frozen=True)
class Preset:
    id: str
    label: str
    description: str
    values: dict[str, Any] = field(default_factory=dict)


_COMMON: dict[str, Any] = {
    "execution_mode": "autoplay",
    "autoplay_allowed": True,
    "avoid_high_arousal": True,
    "prefers_calm_voice": True,
    "music_during_highway": True,
}

PRESETS: dict[str, Preset] = {
    p.id: p
    for p in [
        Preset(
            id="stress_high_calm_down",
            label="ストレス → リラックス",
            description="不安・ストレスが高い（高速道路、小雨）。目標は calm_down",
            values={
                **_COMMON,
                "emotion_label": "anxious",
                "emotion_score": 0.72,
                "stress_score": 0.68,
                "fatigue_score": 0.31,
                "heart_rate_bpm": 92,
                "road_type": "highway",
                "speed_kmh": 96,
                "traffic_density": "moderate",
                "continuous_drive_min": 85,
                "weather": "light_rain",
                "cabin_mode": "normal",
                "local_time": "19:20",
                "preferred_genres": ["jazz", "lofi", "pop"],
                "disliked_genres": ["hard_metal"],
                "familiar_artists": ["artist_a", "artist_b"],
                "age_band": "30-39",
            },
        ),
        Preset(
            id="fatigue_high_refresh_up",
            label="疲労 → リフレッシュ",
            description="眠気・疲労が高い（一般道）。目標は refresh_up",
            values={
                **_COMMON,
                "emotion_label": "drowsy",
                "emotion_score": 0.66,
                "stress_score": 0.28,
                "fatigue_score": 0.74,
                "heart_rate_bpm": 70,
                "road_type": "local",
                "speed_kmh": 42,
                "traffic_density": "low",
                "continuous_drive_min": 45,
                "weather": "clear",
                "cabin_mode": "quiet",
                "local_time": "14:10",
                "preferred_genres": ["pop", "funk"],
                "disliked_genres": ["hard_metal"],
                "familiar_artists": ["artist_d"],
                "age_band": "30-39",
            },
        ),
        Preset(
            id="continuous_drive_long_refresh_up",
            label="長時間運転 → リフレッシュ",
            description="連続運転 125 分（高速道路）。目標は refresh_up",
            values={
                **_COMMON,
                "emotion_label": "calm",
                "emotion_score": 0.48,
                "stress_score": 0.35,
                "fatigue_score": 0.52,
                "heart_rate_bpm": 76,
                "road_type": "highway",
                "speed_kmh": 88,
                "traffic_density": "moderate",
                "continuous_drive_min": 125,
                "weather": "clear",
                "cabin_mode": "focus",
                "local_time": "16:35",
                "preferred_genres": ["pop", "city_pop"],
                "disliked_genres": ["hard_metal"],
                "familiar_artists": ["artist_a", "artist_e"],
                "age_band": "40-49",
            },
        ),
        Preset(
            id="unsafe_scene_recommend_only",
            label="危険シーン（推薦のみ）",
            description="雨の高速道路・交通量多。自動再生せず推薦だけを返す",
            values={
                **_COMMON,
                "emotion_label": "irritated",
                "emotion_score": 0.61,
                "stress_score": 0.58,
                "fatigue_score": 0.34,
                "heart_rate_bpm": 98,
                "road_type": "highway",
                "speed_kmh": 102,
                "traffic_density": "high",
                "continuous_drive_min": 70,
                "weather": "rain",
                "cabin_mode": "normal",
                "local_time": "21:05",
                "preferred_genres": ["jazz", "lofi"],
                "disliked_genres": ["hard_metal", "high_arousal_edm"],
                "familiar_artists": ["artist_a"],
                "age_band": "30-39",
            },
        ),
    ]
}


def infer_event_type(v: dict[str, Any]) -> str:
    """Same order as the mock trigger screen's ``infer_event_type`` with ``auto``."""
    if v["road_type"] == "highway" and v["weather"] != "clear" and v["traffic_density"] == "high":
        return "unsafe_scene"
    if v["stress_score"] >= 0.6 or v["emotion_label"] == "anxious":
        return "stress_high"
    if v["fatigue_score"] >= 0.6:
        return "fatigue_high"
    if v["continuous_drive_min"] >= 90:
        return "continuous_drive_long"
    return "manual_request"


def build_decision_request(
    preset: Preset, *, driver_id: str, now: datetime | None = None
) -> dict[str, Any]:
    now = now or utc_now()
    v = preset.values
    stamp = now.strftime("%Y%m%d-%H%M%S")
    return {
        # "ui" keeps these apart from the mock screen's ctx-<stamp> ids.
        "context_id": f"ctx-ui-{stamp}-{now.microsecond // 1000:03d}",
        "timestamp_utc": iso(now),
        "intent": "music_mood_regulation",
        "event_type": infer_event_type(v),
        "trigger_source": "operator",
        "execution_mode": v["execution_mode"],
        "policy_constraints": {
            "avoid_high_arousal": bool(v["avoid_high_arousal"]),
            "autoplay_allowed": bool(v["autoplay_allowed"]),
        },
        "user_profile": {
            "driver_id": driver_id,
            "age_band": v["age_band"],
            "music_preferences": {
                "preferred_genres": list(v["preferred_genres"]),
                "disliked_genres": list(v["disliked_genres"]),
                "familiar_artists": list(v["familiar_artists"]),
            },
            "driving_preferences": {
                "prefers_calm_voice": bool(v["prefers_calm_voice"]),
                "music_during_highway": bool(v["music_during_highway"]),
            },
        },
        "current_state": {
            "emotion": {"label": v["emotion_label"], "score": float(v["emotion_score"])},
            "fatigue": {"score": float(v["fatigue_score"])},
            "stress": {"score": float(v["stress_score"])},
            "vitals": {"heart_rate_bpm": int(v["heart_rate_bpm"])},
        },
        "driving_context": {
            "road_type": v["road_type"],
            "speed_kmh": float(v["speed_kmh"]),
            "traffic_density": v["traffic_density"],
            "continuous_drive_min": int(v["continuous_drive_min"]),
        },
        "environment": {
            "weather": v["weather"],
            "local_time": v["local_time"],
            "cabin_mode": v["cabin_mode"],
        },
    }
