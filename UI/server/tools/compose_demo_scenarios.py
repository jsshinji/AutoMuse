"""Writes the hand-composed demo scenarios into UI/scenarios/.

These are for developing and checking the screens before real runs are recorded.
Every value is made up: the header says ``origin: composed`` and the screens label
them "シミュレーション". Never present them as a recorded run.

    uv run python tools/compose_demo_scenarios.py
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from tan_ui.events import iso, parse_iso
from tan_ui.scenario import load_scenario
from tan_ui.settings import get_settings

SNAPSHOT_EVERY_MS = 2000
PROGRESS_EVERY_MS = 10_000


@dataclass
class Track:
    track_id: str
    title: str
    artist: str
    duration_ms: int
    why: str


@dataclass
class Evaluation:
    t_ms: int
    state: str
    result: str
    current_mean: float
    distance: float
    reason: str


class Composer:
    def __init__(self, scenario_id: str, title: str, recorded_at: str, duration_ms: int, notes: str):
        self.header = {
            "kind": "header",
            "format": "tan-ui-scenario/v1",
            "id": scenario_id,
            "title": title,
            "origin": "composed",
            "recorded_at": recorded_at,
            "duration_ms": duration_ms,
            "default_speed": 4.0,
            "notes": notes,
        }
        self.base = parse_iso(recorded_at)
        self.entries: list[dict[str, Any]] = []

    def at(self, t_ms: int) -> str:
        return iso(self.base + timedelta(milliseconds=t_ms))

    def marker(self, t_ms: int, stage: str, caption: str | None = None) -> None:
        self.entries.append({"kind": "marker", "t_ms": t_ms, "stage": stage, "caption": caption})

    def event(self, t_ms: int, type_: str, data: dict[str, Any]) -> None:
        self.entries.append({"kind": "event", "t_ms": t_ms, "type": type_, "data": data})

    def tension(self, levels: Iterable[tuple[int, int]]) -> None:
        """``levels``: (until_ms, fusion_level) segments, applied every 2 seconds."""
        segments = list(levels)
        t = 0
        seq = 1000
        wobble = [0, 0, 1, 0, -1, 0, 0, 1]
        while t <= self.header["duration_ms"]:
            fusion = next(level for until, level in segments if t <= until)
            w = wobble[(t // SNAPSHOT_EVERY_MS) % len(wobble)]
            au = min(5, max(1, fusion + (1 if w > 0 else 0)))
            rri = min(5, max(1, fusion - (1 if w < 0 else 0)))
            self.event(
                t,
                "tension.snapshot",
                {
                    "measurement_status": "valid",
                    "mode": "realtime",
                    "is_live": True,
                    "running": True,
                    "session_id": "demo-session",
                    "sequence": seq,
                    "au_level": au,
                    "rri_level": rri,
                    "rri_value": round(1.0 + rri * 0.4, 1),
                    "fusion_level": fusion,
                    "confidence": round(0.86 + 0.01 * (seq % 7), 2),
                    "age_sec": 1.0,
                    "reasons": [],
                },
            )
            t += SNAPSHOT_EVERY_MS
            seq += 1

    def playback(self, start_ms: int, end_ms: int, track: Track) -> None:
        t = start_ms
        while t < end_ms:
            self.event(
                t,
                "playback.state",
                {
                    "track_id": track.track_id,
                    "title": track.title,
                    "artist": track.artist,
                    "image_url": None,
                    "is_playing": True,
                    "position_ms": t - start_ms,
                    "duration_ms": track.duration_ms,
                },
            )
            t += PROGRESS_EVERY_MS

    def write(self, directory: Path) -> Path:
        self.entries.sort(key=lambda e: (e["t_ms"], 0 if e["kind"] == "marker" else 1))
        path = directory / f"{self.header['id']}.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            for row in [self.header, *self.entries]:
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        load_scenario(path)  # fail loudly if the composer produced something invalid
        return path


def intervention_base(c: Composer, *, target: str, low: float, high: float, start_ms: int,
                      baseline: float, candidates: int) -> dict[str, Any]:
    return {
        "enabled": True,
        "active": True,
        "shadow": False,
        "driver_id": "demo_driver",
        "intervention_id": f"demo-{c.header['id']}",
        "state": "playing",
        "target_effect": target,
        "target_low": low,
        "target_high": high,
        "target_rule_version": "band-v1",
        "attempt_no": 1,
        "max_attempts": 3,
        "candidates_remaining": candidates,
        "baseline_fusion_mean": baseline,
        "current_fusion_mean": None,
        "current_distance": None,
        "started_at_utc": c.at(start_ms),
        "deadline_at_utc": c.at(start_ms + 900_000),
        "end_reason": None,
    }


def transition(c: Composer, t_ms: int, *, event: str, from_state: str, to_state: str,
               reason: str, attempt: int, action: str = "none", result: str | None = None,
               distance: float | None = None) -> None:
    c.event(
        t_ms,
        "intervention.transition",
        {
            "intervention_id": f"demo-{c.header['id']}",
            "event_type": event,
            "from_state": from_state,
            "to_state": to_state,
            "reason": reason,
            "suggested_action": action,
            "evaluation_result": result,
            "current_distance": distance,
            "attempt_no": attempt,
            "occurred_at_utc": c.at(t_ms),
        },
    )


def calm_down_switch_then_success() -> Composer:
    c = Composer(
        "composed_calm_down_switch_then_success",
        "リラックス：曲を切り替えて目標へ（シミュレーション）",
        "2026-12-01T01:00:00Z",
        440_000,
        "手工编写的演示数据，数值不是实测。第 1 首没有改善，换到第 2 首后进入目标区间。",
    )
    tracks = [
        Track("demo:track:evening-drift", "Evening Drift", "Demo Artist A", 245_000,
              "ゆったりしたテンポと穏やかな歌詞で、気持ちを落ち着けます"),
        Track("demo:track:quiet-harbor", "Quiet Harbor", "Demo Artist B", 262_000,
              "柔らかいピアノの響きが、呼吸のリズムを整えます"),
        Track("demo:track:soft-lights", "Soft Lights", "Demo Artist C", 231_000,
              "落ち着いた声と少ない音数で、緊張をほぐします"),
        Track("demo:track:long-road", "Long Road Home", "Demo Artist D", 250_000,
              "広がりのある音で、視界が開けるような感覚をつくります"),
    ]
    c.tension([(24_000, 4), (30_000, 5), (180_000, 4), (240_000, 3), (300_000, 3),
               (330_000, 2), (440_000, 2)])

    c.marker(0, "sensing", "表情と心拍から、緊張度を推定しています")
    c.marker(24_000, "deciding", "緊張が高まっています。落ち着ける音楽で介入します")
    c.event(25_000, "decision.created", {
        "context_id": "ctx-demo-calm-001",
        "event_type": "stress_high",
        "target_effect": "calm_down",
        "reason": ["stress or anxiety elevated"],
        "confidence": 0.78,
        "music_strategy": {"tempo_bpm_range": [60, 80], "energy_level": "low",
                           "valence": "positive", "genre_bias": ["jazz", "lofi"],
                           "avoid": ["high_arousal"]},
        "rule_hits": ["candidate_source:recommender"],
        "recommendations": [
            {"track_id": t.track_id, "title": t.title, "artist": t.artist, "album": None,
             "image_url": None, "external_url": None, "why": t.why} for t in tracks
        ],
        "playback_track_id": tracks[0].track_id,
        "degraded": False,
    })
    c.marker(27_000, "recommending", "歌詞と音の特徴から、いまの状態に合う曲を選びました")

    base = intervention_base(c, target="calm_down", low=1.0, high=2.0, start_ms=30_000,
                             baseline=4.1, candidates=3)
    c.marker(30_000, "playing", "1 曲目を再生します")
    transition(c, 30_000, event="candidate_available", from_state="selecting", to_state="playing",
               reason="start_playback", attempt=1, action="start_playback")
    c.event(30_000, "intervention.updated", base)
    c.playback(30_000, 180_000, tracks[0])

    c.marker(120_000, "verifying", "再生後の緊張度を、目標の範囲と比べています")
    evals_1 = [Evaluation(120_000, "evaluating", "plateau", 3.9, 1.9, "plateau"),
               Evaluation(150_000, "evaluating", "plateau", 3.8, 1.8, "plateau")]
    for e in evals_1:
        transition(c, e.t_ms, event="evaluation", from_state="playing" if e.t_ms == 120_000
                   else "evaluating", to_state=e.state, reason=e.reason, attempt=1,
                   result=e.result, distance=e.distance)
        c.event(e.t_ms, "intervention.updated", {**base, "state": e.state,
                "current_fusion_mean": e.current_mean, "current_distance": e.distance,
                "last_evaluated_at_utc": c.at(e.t_ms)})

    c.marker(180_000, "playing", "改善が見られないため、別の曲に切り替えます")
    transition(c, 180_000, event="evaluation", from_state="evaluating", to_state="playing",
               reason="plateau_switch", attempt=2, action="switch_track", result="plateau",
               distance=1.8)
    second = {**base, "state": "playing", "attempt_no": 2, "candidates_remaining": 2,
              "current_fusion_mean": 3.8, "current_distance": 1.8}
    c.event(180_000, "intervention.updated", second)
    c.playback(180_000, 440_000, tracks[1])

    c.marker(270_000, "verifying", "2 曲目の効果を確かめています")
    evals_2 = [Evaluation(270_000, "evaluating", "improving", 3.1, 1.1, "improving"),
               Evaluation(300_000, "evaluating", "improving", 2.6, 0.6, "improving"),
               Evaluation(330_000, "verifying", "achieved", 2.0, 0.0, "entered_target_band"),
               Evaluation(360_000, "completed", "achieved", 1.9, 0.0, "target_held")]
    prev = "playing"
    for e in evals_2:
        transition(c, e.t_ms, event="evaluation", from_state=prev, to_state=e.state,
                   reason=e.reason, attempt=2, result=e.result, distance=e.distance)
        update = {**second, "state": e.state, "current_fusion_mean": e.current_mean,
                  "current_distance": e.distance, "last_evaluated_at_utc": c.at(e.t_ms)}
        if e.state == "completed":
            update.update({"active": False, "end_reason": "target_achieved"})
        c.event(e.t_ms, "intervention.updated", update)
        prev = e.state
    c.marker(362_000, "done", "緊張度が目標の範囲に入り、介入を終了しました")
    return c


def refresh_up_first_track_success() -> Composer:
    c = Composer(
        "composed_refresh_up_first_track_success",
        "リフレッシュ：1 曲目で目標へ（シミュレーション）",
        "2026-12-01T03:00:00Z",
        260_000,
        "手工编写的演示数据，数值不是实测。疲劳导致紧张度偏低，第 1 首进入目标区间。",
    )
    tracks = [
        Track("demo:track:morning-run", "Morning Run", "Demo Artist E", 214_000,
              "明るいテンポと前向きな歌詞で、気分を切り替えます"),
        Track("demo:track:city-lights", "City Lights", "Demo Artist F", 228_000,
              "軽快なリズムで、眠気を払います"),
        Track("demo:track:open-window", "Open Window", "Demo Artist G", 199_000,
              "爽やかなギターで、集中を取り戻します"),
    ]
    c.tension([(30_000, 1), (150_000, 2), (260_000, 3)])
    c.marker(0, "sensing", "表情と心拍から、緊張度を推定しています")
    c.marker(20_000, "deciding", "眠気の兆候があります。気分を切り替える音楽で介入します")
    c.event(21_000, "decision.created", {
        "context_id": "ctx-demo-refresh-001",
        "event_type": "fatigue_high",
        "target_effect": "refresh_up",
        "reason": ["fatigue or continuous driving elevated"],
        "confidence": 0.74,
        "music_strategy": {"tempo_bpm_range": [100, 120], "energy_level": "medium",
                           "valence": "positive", "genre_bias": ["pop", "funk"],
                           "avoid": ["hard_metal"]},
        "rule_hits": ["candidate_source:recommender"],
        "recommendations": [
            {"track_id": t.track_id, "title": t.title, "artist": t.artist, "album": None,
             "image_url": None, "external_url": None, "why": t.why} for t in tracks
        ],
        "playback_track_id": tracks[0].track_id,
        "degraded": False,
    })
    c.marker(23_000, "recommending", "歌詞と音の特徴から、いまの状態に合う曲を選びました")
    base = intervention_base(c, target="refresh_up", low=2.5, high=3.5, start_ms=26_000,
                             baseline=1.3, candidates=2)
    c.marker(26_000, "playing", "1 曲目を再生します")
    transition(c, 26_000, event="candidate_available", from_state="selecting", to_state="playing",
               reason="start_playback", attempt=1, action="start_playback")
    c.event(26_000, "intervention.updated", base)
    c.playback(26_000, 240_000, tracks[0])
    c.marker(116_000, "verifying", "再生後の緊張度を、目標の範囲と比べています")
    prev = "playing"
    for t_ms, state, result, mean, dist, reason in [
        (116_000, "evaluating", "improving", 2.0, 0.5, "improving"),
        (146_000, "evaluating", "improving", 2.3, 0.2, "improving"),
        (176_000, "verifying", "achieved", 2.8, 0.0, "entered_target_band"),
        (206_000, "completed", "achieved", 3.0, 0.0, "target_held"),
    ]:
        transition(c, t_ms, event="evaluation", from_state=prev, to_state=state, reason=reason,
                   attempt=1, result=result, distance=dist)
        update = {**base, "state": state, "current_fusion_mean": mean, "current_distance": dist,
                  "last_evaluated_at_utc": c.at(t_ms)}
        if state == "completed":
            update.update({"active": False, "end_reason": "target_achieved"})
        c.event(t_ms, "intervention.updated", update)
        prev = state
    c.marker(208_000, "done", "緊張度が目標の範囲に入り、介入を終了しました")
    return c


def main() -> None:
    directory = get_settings().scenarios_dir
    directory.mkdir(parents=True, exist_ok=True)
    for build in (calm_down_switch_then_success, refresh_up_first_track_success):
        path = build().write(directory)
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
