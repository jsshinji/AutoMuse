from __future__ import annotations

from app.schemas.request_models import MusicDecisionRequest


class RuleEngine:
    def evaluate(self, payload: MusicDecisionRequest) -> tuple[str, list[str], bool]:
        reasons: list[str] = []

        if payload.current_state.stress.score >= 0.6 or payload.current_state.emotion.label == "anxious":
            reasons.append("stress or anxiety elevated")
            target = "calm_down"
        elif (
            payload.current_state.fatigue.score >= 0.6
            or payload.driving_context.continuous_drive_min >= 90
        ):
            reasons.append("fatigue or continuous driving elevated")
            target = "refresh_up"
        else:
            reasons.append("default to calm profile")
            target = "calm_down"

        unsafe_scene = (
            payload.driving_context.road_type == "highway"
            and payload.environment.weather != "clear"
            and payload.driving_context.traffic_density == "high"
        )
        return target, reasons, unsafe_scene

