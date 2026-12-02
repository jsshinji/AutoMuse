from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Any

import httpx


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Strict API contract smoke test for TAN recommender.",
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:18090")
    parser.add_argument("--driver-id", default="driver_001")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument(
        "--allow-empty",
        action="store_true",
        help="Allow empty recommendations in /v1/recommendations/decide.",
    )
    return parser


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decide_payload(driver_id: str) -> dict[str, Any]:
    return {
        "request_id": "smoke-req-001",
        "context_id": "smoke-ctx-001",
        "driver_id": driver_id,
        "target_effect": "calm_down",
        "event_type": "stress_high",
        "safety_context": {
            "unsafe_scene": False,
            "avoid_high_arousal": True,
            "autoplay_allowed": True,
        },
        "music_preferences": {
            "preferred_genres": ["jazz", "lofi"],
            "disliked_genres": ["hard_metal"],
            "familiar_artists": ["artist_a"],
        },
        "state_summary": {
            "emotion_label": "anxious",
            "emotion_score": 0.72,
            "fatigue_score": 0.31,
            "stress_score": 0.68,
            "heart_rate_bpm": 92,
        },
        "driving_summary": {
            "road_type": "highway",
            "traffic_density": "moderate",
            "speed_kmh": 96,
            "continuous_drive_min": 85,
            "weather": "light_rain",
            "cabin_mode": "normal",
            "local_time": "19:20",
        },
        "candidate_policy": {
            "limit": 3,
            "allowed_sources": ["item_cf", "cf_seed_fallback", "spotify_search_fallback"],
        },
    }


def _feedback_payload(driver_id: str, track_id: str) -> dict[str, Any]:
    return {
        "recommendation_id": "rec-smoke-ctx-001",
        "context_id": "smoke-ctx-001",
        "driver_id": driver_id,
        "track_id": track_id,
        "user_action": "accept",
        "observe_at_sec": 30,
        "state_delta": {
            "heart_rate_bpm_delta": -3,
            "stress_score_delta": -0.1,
            "emotion_score_delta": 0.05,
        },
        "playback_snapshot": {
            "is_playing": True,
            "track_id": track_id,
            "position_ms": 30000,
        },
        "created_at_utc": _now_iso(),
    }


def _ensure(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _print_step(name: str, data: Any) -> None:
    print(f"\n== {name} ==")
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _safe_get_json(
    client: httpx.Client,
    url: str,
    *,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        response = client.get(url, params=params)
        if response.status_code != 200:
            return {
                "ok": False,
                "status_code": response.status_code,
                "text": response.text[:400],
            }
        payload = response.json()
        if isinstance(payload, dict):
            return {"ok": True, "payload": payload}
        return {"ok": True, "payload": {"raw": payload}}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _assert_disabled_endpoints(
    *,
    client: httpx.Client,
    base_url: str,
    driver_id: str,
) -> None:
    disabled_calls = [
        (
            "sync",
            f"{base_url}/v1/users/{driver_id}/spotify/sync",
            {
                "driver_id": driver_id,
                "sources": ["recently_played"],
                "limit": 10,
            },
        ),
        (
            "debug_sync",
            f"{base_url}/v1/debug/users/{driver_id}/spotify/sync",
            {
                "driver_id": driver_id,
                "sources": ["recently_played"],
                "limit": 10,
            },
        ),
        (
            "track_features_build",
            f"{base_url}/v1/track-features/build",
            {
                "driver_id": driver_id,
                "limit": 10,
                "background": False,
                "seed_from_catalog": False,
                "seed_limit": 10,
            },
        ),
    ]

    for name, url, payload in disabled_calls:
        response = client.post(url, json=payload)
        _ensure(response.status_code == 410, f"{name} expected 410, got {response.status_code}")
        body = response.json()
        _print_step(name, body)
        detail = body.get("detail", {}) if isinstance(body, dict) else {}
        _ensure(
            detail.get("code") == "INGEST_MOVED_TO_EXTERNAL_PIPELINE",
            f"{name} returned unexpected detail.code",
        )


def _empty_recommendation_diagnostics(
    *,
    client: httpx.Client,
    base_url: str,
    driver_id: str,
    decide_body: dict[str, Any],
) -> dict[str, Any]:
    trace = decide_body.get("trace") if isinstance(decide_body.get("trace"), dict) else {}
    return {
        "reason": "decide returned empty recommendations",
        "candidate_source": decide_body.get("candidate_source"),
        "degraded": decide_body.get("degraded"),
        "fallback_reason": trace.get("fallback_reason"),
        "tool_calls": trace.get("tool_calls"),
        "debug_chroma_rows": _safe_get_json(
            client,
            f"{base_url}/v1/debug/chroma/rows",
            params={"limit": 5, "offset": 0, "include_embeddings": False},
        ),
        "debug_dashboard_summary": _safe_get_json(
            client,
            f"{base_url}/v1/debug/dashboard/summary",
            params={"driver_id": driver_id},
        ),
    }


def main() -> int:
    args = _build_parser().parse_args()
    base_url = args.base_url.rstrip("/")
    require_non_empty = not args.allow_empty

    try:
        with httpx.Client(timeout=args.timeout) as client:
            health = client.get(f"{base_url}/healthz")
            _ensure(health.status_code == 200, f"/healthz failed: {health.status_code}")
            _print_step("healthz", health.json())

            decide = client.post(
                f"{base_url}/v1/recommendations/decide",
                json=_decide_payload(args.driver_id),
            )
            _ensure(decide.status_code == 200, f"/decide failed: {decide.status_code}")
            decide_body = decide.json()
            _print_step("decide", decide_body)
            _ensure("recommendations" in decide_body, "decide response missing recommendations")
            _ensure("candidate_source" in decide_body, "decide response missing candidate_source")

            recs = decide_body.get("recommendations") or []
            if require_non_empty and not recs:
                diagnostics = _empty_recommendation_diagnostics(
                    client=client,
                    base_url=base_url,
                    driver_id=args.driver_id,
                    decide_body=decide_body,
                )
                _print_step("diagnostics", diagnostics)
                raise RuntimeError("strict mode: /decide returned empty recommendations")

            track_id = str(recs[0].get("track_id")) if recs else "spotify:track:smoke_dummy"
            feedback = client.post(
                f"{base_url}/v1/recommendations/feedback",
                json=_feedback_payload(args.driver_id, track_id),
            )
            _ensure(feedback.status_code == 200, f"/feedback failed: {feedback.status_code}")
            feedback_body = feedback.json()
            _print_step("feedback", feedback_body)
            _ensure(
                feedback_body.get("mapped_action") in {"LIKE", "DISLIKE", "SKIP"},
                "feedback response has invalid mapped_action",
            )

            _assert_disabled_endpoints(
                client=client,
                base_url=base_url,
                driver_id=args.driver_id,
            )

        print("\nStrict contract smoke completed successfully.")
        return 0
    except Exception as exc:
        print(f"\nStrict contract smoke failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
