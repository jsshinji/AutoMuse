from __future__ import annotations

import json
from copy import deepcopy
from html import escape
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from app.schemas.request_models import MusicDecisionRequest


EVENT_TYPES = [
    "auto",
    "stress_high",
    "fatigue_high",
    "continuous_drive_long",
    "manual_request",
    "unsafe_scene",
]
EMOTION_LABELS = ["calm", "anxious", "drowsy", "irritated"]
ROAD_TYPES = ["highway", "urban", "local"]
TRAFFIC_DENSITIES = ["low", "moderate", "high"]
WEATHERS = ["clear", "rain", "light_rain", "snow"]
CABIN_MODES = ["normal", "quiet", "focus"]
EXECUTION_MODES = ["autoplay", "recommend_only"]


PRESETS: dict[str, dict[str, Any]] = {
    "stress_high_calm_down": {
        "driver_id": "driver_001",
        "manual_event_type": "auto",
        "execution_mode": "autoplay",
        "autoplay_allowed": True,
        "avoid_high_arousal": True,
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
        "preferred_genres": "jazz,lofi,pop",
        "disliked_genres": "hard_metal",
        "familiar_artists": "artist_a,artist_b",
        "age_band": "30-39",
        "prefers_calm_voice": True,
        "music_during_highway": True,
    },
    "fatigue_high_refresh_up": {
        "driver_id": "driver_001",
        "manual_event_type": "auto",
        "execution_mode": "autoplay",
        "autoplay_allowed": True,
        "avoid_high_arousal": True,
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
        "preferred_genres": "pop,funk",
        "disliked_genres": "hard_metal",
        "familiar_artists": "artist_d",
        "age_band": "30-39",
        "prefers_calm_voice": True,
        "music_during_highway": True,
    },
    "continuous_drive_long_refresh_up": {
        "driver_id": "driver_001",
        "manual_event_type": "auto",
        "execution_mode": "autoplay",
        "autoplay_allowed": True,
        "avoid_high_arousal": True,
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
        "preferred_genres": "pop,city_pop",
        "disliked_genres": "hard_metal",
        "familiar_artists": "artist_a,artist_e",
        "age_band": "40-49",
        "prefers_calm_voice": True,
        "music_during_highway": True,
    },
    "unsafe_scene_recommend_only": {
        "driver_id": "driver_001",
        "manual_event_type": "auto",
        "execution_mode": "autoplay",
        "autoplay_allowed": True,
        "avoid_high_arousal": True,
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
        "preferred_genres": "jazz,lofi",
        "disliked_genres": "hard_metal,high_arousal_edm",
        "familiar_artists": "artist_a",
        "age_band": "30-39",
        "prefers_calm_voice": True,
        "music_during_highway": True,
    },
}


FIELD_ORDER = [
    "driver_id",
    "manual_event_type",
    "execution_mode",
    "autoplay_allowed",
    "avoid_high_arousal",
    "emotion_label",
    "emotion_score",
    "stress_score",
    "fatigue_score",
    "heart_rate_bpm",
    "road_type",
    "speed_kmh",
    "traffic_density",
    "continuous_drive_min",
    "weather",
    "cabin_mode",
    "local_time",
    "preferred_genres",
    "disliked_genres",
    "familiar_artists",
    "age_band",
    "prefers_calm_voice",
    "music_during_highway",
]


def parse_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def pretty_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def infer_event_type(
    manual_event_type: str,
    emotion_label: str,
    stress_score: float,
    fatigue_score: float,
    road_type: str,
    weather: str,
    traffic_density: str,
    continuous_drive_min: int,
) -> str:
    if manual_event_type != "auto":
        return manual_event_type

    if road_type == "highway" and weather != "clear" and traffic_density == "high":
        return "unsafe_scene"
    if stress_score >= 0.6 or emotion_label == "anxious":
        return "stress_high"
    if fatigue_score >= 0.6:
        return "fatigue_high"
    if continuous_drive_min >= 90:
        return "continuous_drive_long"
    return "manual_request"


def utc_now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def make_ids(now: datetime) -> tuple[str, str]:
    stamp = now.strftime("%Y%m%d-%H%M%S")
    return f"evt-{stamp}", f"ctx-{stamp}"


def build_event_and_decision_request(
    driver_id: str,
    manual_event_type: str,
    execution_mode: str,
    autoplay_allowed: bool,
    avoid_high_arousal: bool,
    emotion_label: str,
    emotion_score: float,
    stress_score: float,
    fatigue_score: float,
    heart_rate_bpm: int,
    road_type: str,
    speed_kmh: float,
    traffic_density: str,
    continuous_drive_min: int,
    weather: str,
    cabin_mode: str,
    local_time: str,
    preferred_genres: str,
    disliked_genres: str,
    familiar_artists: str,
    age_band: str,
    prefers_calm_voice: bool,
    music_during_highway: bool,
    now: datetime | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    now = now or utc_now()
    event_id, context_id = make_ids(now)
    timestamp_utc = now.isoformat().replace("+00:00", "Z")
    local_time = local_time.strip() or now.strftime("%H:%M")

    event_type = infer_event_type(
        manual_event_type=manual_event_type,
        emotion_label=emotion_label,
        stress_score=float(stress_score),
        fatigue_score=float(fatigue_score),
        road_type=road_type,
        weather=weather,
        traffic_density=traffic_density,
        continuous_drive_min=int(continuous_drive_min),
    )

    event_trigger = {
        "event_id": event_id,
        "event_type": event_type,
        "event_time_utc": timestamp_utc,
        "driver_id": driver_id,
    }

    payload = {
        "context_id": context_id,
        "timestamp_utc": timestamp_utc,
        "intent": "music_mood_regulation",
        "event_type": event_type,
        "execution_mode": execution_mode,
        "policy_constraints": {
            "avoid_high_arousal": bool(avoid_high_arousal),
            "autoplay_allowed": bool(autoplay_allowed),
        },
        "user_profile": {
            "driver_id": driver_id,
            "age_band": age_band,
            "music_preferences": {
                "preferred_genres": parse_csv(preferred_genres),
                "disliked_genres": parse_csv(disliked_genres),
                "familiar_artists": parse_csv(familiar_artists),
            },
            "driving_preferences": {
                "prefers_calm_voice": bool(prefers_calm_voice),
                "music_during_highway": bool(music_during_highway),
            },
        },
        "current_state": {
            "emotion": {
                "label": emotion_label,
                "score": float(emotion_score),
            },
            "fatigue": {"score": float(fatigue_score)},
            "stress": {"score": float(stress_score)},
            "vitals": {"heart_rate_bpm": int(heart_rate_bpm)},
        },
        "driving_context": {
            "road_type": road_type,
            "speed_kmh": float(speed_kmh),
            "traffic_density": traffic_density,
            "continuous_drive_min": int(continuous_drive_min),
        },
        "environment": {
            "weather": weather,
            "local_time": local_time,
            "cabin_mode": cabin_mode,
        },
    }

    validated_payload = MusicDecisionRequest.model_validate(payload).model_dump(mode="json")
    return event_trigger, validated_payload


def summarize_backend_response(response: dict[str, Any]) -> str:
    if "error" in response:
        return f"### Backend Error\n\n```json\n{pretty_json(response['error'])}\n```"

    decision = response.get("decision", {})
    playback = response.get("playback_action", {})
    recommendations = response.get("recommendations", [])
    lines = [
        "### Decision Summary",
        "",
        f"- target_effect: `{decision.get('target_effect', '-')}`",
        f"- confidence: `{decision.get('confidence', '-')}`",
        f"- playback: `{playback.get('action', '-')}` / autoplay=`{playback.get('autoplay', '-')}`",
        f"- selected_track: `{playback.get('track_id', '-')}`",
        f"- degraded: `{response.get('degraded', '-')}`",
        "",
        "### Recommendations",
    ]
    if recommendations:
        for item in recommendations:
            lines.append(
                f"- `{item.get('track_id')}` {item.get('title')} / {item.get('artist')}: "
                f"{item.get('why')}"
            )
    else:
        lines.append("- none")
    return "\n".join(lines)


def generate_payload(*values: Any) -> tuple[str, str, str, str, str]:
    event_trigger, decision_request = build_event_and_decision_request(*values)
    return (
        pretty_json(event_trigger),
        pretty_json(decision_request),
        "",
        "### Backend Response\n\nNot sent yet.",
        "",
    )


def build_player_autoplay_html(
    *,
    backend_url: str,
    driver_id: str,
    response: dict[str, Any],
) -> str:
    playback = response.get("playback_action")
    recommendations = response.get("recommendations")
    if not isinstance(playback, dict) or not isinstance(recommendations, list):
        return ""
    top_track = recommendations[0] if recommendations else None
    selected_track_id = playback.get("track_id") or (
        top_track.get("track_id") if isinstance(top_track, dict) else None
    )
    if playback.get("autoplay") is not True or not selected_track_id:
        return ""

    context_id = str(response.get("context_id") or "").strip()
    if not context_id:
        return ""

    query = urlencode(
        {
            "driver_id": driver_id,
            "context_id": context_id,
            "autoplay": "1",
        }
    )
    player_url = f"{backend_url.rstrip('/')}/poc/music/player/test?{query}"
    escaped_url = escape(player_url, quote=True)
    return (
        "<div style='margin-top:12px'>"
        f"<a href='{escaped_url}' target='_blank' rel='noreferrer noopener'>"
        "Open Player and autoplay top recommendation</a>"
        "</div>"
        "<script>window.open("
        f"{json.dumps(player_url)}"
        ", '_blank', 'noopener,noreferrer');</script>"
    )


def send_to_backend(*values: Any) -> tuple[str, str, str, str, str]:
    backend_url = str(values[-1]).rstrip("/")
    form_values = values[:-1]
    event_trigger, decision_request = build_event_and_decision_request(*form_values)

    try:
        response = httpx.post(
            f"{backend_url}/poc/music/decision",
            json=decision_request,
            timeout=35.0,
        )
        response_json = response.json()
        if response.status_code >= 400:
            response_json = {
                "http_status": response.status_code,
                "error": response_json,
            }
    except Exception as exc:
        response_json = {
            "error": {
                "message": str(exc),
                "hint": "Check that the backend is running and backend_url is correct.",
            }
        }

    player_launch_html = ""
    if "error" not in response_json and "http_status" not in response_json:
        player_launch_html = build_player_autoplay_html(
            backend_url=backend_url,
            driver_id=str(decision_request["user_profile"]["driver_id"]),
            response=response_json,
        )

    return (
        pretty_json(event_trigger),
        pretty_json(decision_request),
        pretty_json(response_json),
        summarize_backend_response(response_json),
        player_launch_html,
    )


def preset_values(name: str) -> list[Any]:
    preset = deepcopy(PRESETS[name])
    return [preset[field] for field in FIELD_ORDER]


def build_ui() -> Any:
    try:
        import gradio as gr
    except ImportError as exc:
        raise RuntimeError(
            "Gradio is not installed. Run: python -m pip install -e .[mock-ui]"
        ) from exc

    default_values = preset_values("stress_high_calm_down")

    with gr.Blocks(title="EOS Music PoC Mock Event Trigger") as demo:
        gr.Markdown("# EOS Music PoC Mock Event Trigger")
        gr.Markdown(
            "Use this UI to generate mock Event Trigger data, build a backend-compatible "
            "`MusicDecisionRequest`, and optionally send it to `/poc/music/decision`."
        )

        with gr.Row():
            preset = gr.Dropdown(
                choices=list(PRESETS.keys()),
                value="stress_high_calm_down",
                label="Preset",
            )
            backend_url = gr.Textbox(
                value="http://127.0.0.1:18080",
                label="Backend URL",
            )

        with gr.Row():
            load_preset_btn = gr.Button("Load Preset")
            generate_btn = gr.Button("Generate JSON")
            send_btn = gr.Button("Send to Backend", variant="primary")

        with gr.Accordion("Basic Event", open=True):
            with gr.Row():
                driver_id = gr.Textbox(value=default_values[0], label="driver_id")
                manual_event_type = gr.Dropdown(
                    choices=EVENT_TYPES,
                    value=default_values[1],
                    label="event_type",
                )
                execution_mode = gr.Dropdown(
                    choices=EXECUTION_MODES,
                    value=default_values[2],
                    label="execution_mode",
                )
            with gr.Row():
                autoplay_allowed = gr.Checkbox(value=default_values[3], label="autoplay_allowed")
                avoid_high_arousal = gr.Checkbox(
                    value=default_values[4],
                    label="avoid_high_arousal",
                )

        with gr.Accordion("Driver State", open=True):
            with gr.Row():
                emotion_label = gr.Dropdown(
                    choices=EMOTION_LABELS,
                    value=default_values[5],
                    label="emotion_label",
                )
                emotion_score = gr.Slider(0, 1, value=default_values[6], step=0.01, label="emotion_score")
            with gr.Row():
                stress_score = gr.Slider(0, 1, value=default_values[7], step=0.01, label="stress_score")
                fatigue_score = gr.Slider(0, 1, value=default_values[8], step=0.01, label="fatigue_score")
                heart_rate_bpm = gr.Slider(40, 160, value=default_values[9], step=1, label="heart_rate_bpm")

        with gr.Accordion("Driving Context", open=True):
            with gr.Row():
                road_type = gr.Dropdown(choices=ROAD_TYPES, value=default_values[10], label="road_type")
                speed_kmh = gr.Slider(0, 140, value=default_values[11], step=1, label="speed_kmh")
                traffic_density = gr.Dropdown(
                    choices=TRAFFIC_DENSITIES,
                    value=default_values[12],
                    label="traffic_density",
                )
            with gr.Row():
                continuous_drive_min = gr.Slider(
                    0,
                    240,
                    value=default_values[13],
                    step=1,
                    label="continuous_drive_min",
                )
                weather = gr.Dropdown(choices=WEATHERS, value=default_values[14], label="weather")
                cabin_mode = gr.Dropdown(
                    choices=CABIN_MODES,
                    value=default_values[15],
                    label="cabin_mode",
                )
                local_time = gr.Textbox(value=default_values[16], label="local_time")

        with gr.Accordion("Music Preferences", open=True):
            with gr.Row():
                preferred_genres = gr.Textbox(value=default_values[17], label="preferred_genres CSV")
                disliked_genres = gr.Textbox(value=default_values[18], label="disliked_genres CSV")
                familiar_artists = gr.Textbox(value=default_values[19], label="familiar_artists CSV")
            with gr.Row():
                age_band = gr.Textbox(value=default_values[20], label="age_band")
                prefers_calm_voice = gr.Checkbox(
                    value=default_values[21],
                    label="prefers_calm_voice",
                )
                music_during_highway = gr.Checkbox(
                    value=default_values[22],
                    label="music_during_highway",
                )

        input_components = [
            driver_id,
            manual_event_type,
            execution_mode,
            autoplay_allowed,
            avoid_high_arousal,
            emotion_label,
            emotion_score,
            stress_score,
            fatigue_score,
            heart_rate_bpm,
            road_type,
            speed_kmh,
            traffic_density,
            continuous_drive_min,
            weather,
            cabin_mode,
            local_time,
            preferred_genres,
            disliked_genres,
            familiar_artists,
            age_band,
            prefers_calm_voice,
            music_during_highway,
        ]

        with gr.Row():
            event_json = gr.Code(label="Generated Event Trigger", language="json")
            request_json = gr.Code(label="Generated Decision Request", language="json")
        with gr.Row():
            response_json = gr.Code(label="Backend Response JSON", language="json")
            response_summary = gr.Markdown(label="Response Summary")
        player_launch = gr.HTML(label="Player Launch")

        load_preset_btn.click(
            fn=preset_values,
            inputs=[preset],
            outputs=input_components,
        )
        generate_btn.click(
            fn=generate_payload,
            inputs=input_components,
            outputs=[event_json, request_json, response_json, response_summary, player_launch],
        )
        send_btn.click(
            fn=send_to_backend,
            inputs=[*input_components, backend_url],
            outputs=[event_json, request_json, response_json, response_summary, player_launch],
        )

        demo.load(
            fn=generate_payload,
            inputs=input_components,
            outputs=[event_json, request_json, response_json, response_summary, player_launch],
        )

    return demo


def main() -> None:
    build_ui().launch(server_name="127.0.0.1", server_port=17860)


if __name__ == "__main__":
    main()
