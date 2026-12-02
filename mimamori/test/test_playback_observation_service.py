from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from app.adapters.spotify_client import SpotifyPlayerState
from app.infra.repositories.playback_observation_repository import (
    RecommendedTrackMatch,
    SampleRow,
)
from app.integrations.tension_client import TensionTransportError
from app.schemas.tension_models import TensionDriverState
from app.services.playback_observation.scoring import ScoringParams
from app.services.playback_observation.service import (
    ObservationConfig,
    PlaybackObservationService,
    build_config,
    build_tension_sample,
)
from app.services.playback_observation.session_state import TrackerParams


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLES = _PROJECT_ROOT / "docs" / "contracts" / "tension" / "v1" / "examples"

T0 = datetime(2026, 8, 3, 12, 0, 0, tzinfo=UTC)
TRACK_A = "spotify:track:aaa"
TRACK_B = "spotify:track:bbb"
DURATION = 180_000


def _example(name: str, *, fusion_level: int | None = None) -> TensionDriverState:
    payload = json.loads((_EXAMPLES / name).read_text(encoding="utf-8"))
    if fusion_level is not None:
        payload["measurement"]["fusion"]["level"] = fusion_level
    return TensionDriverState.model_validate(payload)


class FakeTension:
    """Serves snapshots in order, repeating the last one."""

    def __init__(self, snapshots: list[TensionDriverState | Exception]) -> None:
        self._snapshots = snapshots
        self.calls = 0

    async def get_latest_state(self) -> TensionDriverState:
        item = self._snapshots[min(self.calls, len(self._snapshots) - 1)]
        self.calls += 1
        if isinstance(item, Exception):
            raise item
        return item


class FakePlayer:
    def __init__(self, states: list[SpotifyPlayerState]) -> None:
        self._states = states
        self.calls = 0

    async def get_player_state(self) -> SpotifyPlayerState:
        state = self._states[min(self.calls, len(self._states) - 1)]
        self.calls += 1
        return state


class FakeRepo:
    def __init__(self, *, match: RecommendedTrackMatch | None = None) -> None:
        self.match = match
        self.sessions: list[dict[str, Any]] = []
        self.samples: dict[UUID, list[SampleRow]] = {}
        self.finished: list[dict[str, Any]] = []
        self.outcomes: list[dict[str, Any]] = []
        self.lookups: list[str] = []
        self.closed_stale = 0
        self.pruned = 0

    async def find_recommended_track(
        self, *, track_id: str, lookup_window_min: int
    ) -> RecommendedTrackMatch | None:
        self.lookups.append(track_id)
        return self.match

    async def create_session(self, **kwargs: Any) -> bool:
        self.sessions.append(kwargs)
        return True

    async def insert_samples(self, *, play_session_id: UUID, samples: list[SampleRow]) -> bool:
        self.samples.setdefault(play_session_id, []).extend(samples)
        return True

    async def finish_session(self, **kwargs: Any) -> bool:
        self.finished.append(kwargs)
        return True

    async def insert_outcome(self, **kwargs: Any) -> bool:
        self.outcomes.append(kwargs)
        return True

    async def close_stale_running_sessions(self, **_: Any) -> int:
        self.closed_stale += 1
        return 0

    async def delete_samples_older_than(self, *, days: int) -> int:
        self.pruned += 1
        return 0


def _ids() -> Any:
    counter = count(1)
    return lambda: UUID(int=next(counter))


def _config(**overrides: Any) -> ObservationConfig:
    base: dict[str, Any] = {
        "poll_interval_sec": 5.0,
        "pre_roll_sec": 60.0,
        "tension_max_age_sec": 15.0,
        "recommendation_lookup_window_min": 120,
        "include_unrecommended": False,
        "sample_retention_days": 0,
        "scoring": ScoringParams(),
        "tracker": TrackerParams(),
    }
    base.update(overrides)
    return ObservationConfig(**base)


class Clock:
    def __init__(self, start: datetime = T0) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


def _playing(
    track_id: str = TRACK_A,
    progress_ms: int = 0,
    duration_ms: int | None = DURATION,
) -> SpotifyPlayerState:
    return SpotifyPlayerState(
        reachable=True,
        is_playing=True,
        track_id=track_id,
        progress_ms=progress_ms,
        duration_ms=duration_ms,
    )


def _match() -> RecommendedTrackMatch:
    return RecommendedTrackMatch(
        context_id="ctx-1", driver_id="driver_001", target_effect="calm_down"
    )


def _service(
    *,
    tension: FakeTension,
    player: FakePlayer,
    repo: FakeRepo,
    clock: Clock,
    config: ObservationConfig | None = None,
) -> PlaybackObservationService:
    return PlaybackObservationService(
        tension=tension,
        player=player,
        repository=repo,  # type: ignore[arg-type]
        config=config or _config(),
        clock=clock,
        session_id_factory=_ids(),
    )


# --------------------------------------------------------------------------
# build_tension_sample
# --------------------------------------------------------------------------


def test_valid_snapshot_is_usable() -> None:
    sample = build_tension_sample(
        sampled_at=T0,
        snapshot=_example("tension_driver_state_v1.valid.json"),
        max_acceptable_age_sec=15,
    )

    assert sample.fusion_valid is True
    assert sample.actionable is True
    assert sample.fusion_level is not None
    assert sample.usable is True


@pytest.mark.parametrize(
    "example",
    [
        "tension_driver_state_v1.analysis.json",
        "tension_driver_state_v1.stopped.json",
    ],
)
def test_valid_fusion_outside_realtime_is_not_usable(example: str) -> None:
    """Same trap as the Phase 0 probe: the contract reports a real Fusion level
    in analysis mode and stopped state, and neither may feed a score."""

    sample = build_tension_sample(
        sampled_at=T0, snapshot=_example(example), max_acceptable_age_sec=15
    )

    assert sample.fusion_valid is True
    assert sample.fusion_level is not None
    assert sample.actionable is False
    assert sample.usable is False


def test_degraded_snapshot_is_not_usable() -> None:
    sample = build_tension_sample(
        sampled_at=T0,
        snapshot=_example("tension_driver_state_v1.degraded.json"),
        max_acceptable_age_sec=15,
    )

    assert sample.usable is False
    assert sample.reason == "status_not_valid"


# --------------------------------------------------------------------------
# tick behaviour
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_tick_without_playback_records_nothing() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([SpotifyPlayerState(reachable=True, is_playing=False)]),
        repo=repo,
        clock=clock,
    )

    await service.tick()

    assert repo.sessions == []
    assert repo.samples == {}
    # The Fusion sample is still buffered, ready to become a baseline.
    assert service.status()["buffered_samples"] == 1


@pytest.mark.asyncio
async def test_playback_start_opens_a_session_and_backfills_the_baseline() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json", fusion_level=4)]),
        player=FakePlayer(
            [SpotifyPlayerState(reachable=True, is_playing=False)] * 3 + [_playing()]
        ),
        repo=repo,
        clock=clock,
    )

    # Three idle ticks fill the ring buffer, then playback starts.
    for _ in range(3):
        await service.tick()
        clock.advance(5)
    await service.tick()

    assert len(repo.sessions) == 1
    session = repo.sessions[0]
    assert session["track_id"] == TRACK_A
    assert session["driver_id"] == "driver_001"
    assert session["context_id"] == "ctx-1"
    assert session["target_effect"] == "calm_down"
    assert session["is_recommended"] is True

    rows = repo.samples[session["play_session_id"]]
    # Three backfilled pre-roll samples plus this tick at offset zero.
    assert [row.offset_ms for row in rows] == [-15_000, -10_000, -5_000, 0]
    assert all(row.fusion_level == 4 for row in rows)


@pytest.mark.asyncio
async def test_pre_roll_buffer_is_trimmed_to_its_window() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([SpotifyPlayerState(reachable=True, is_playing=False)]),
        repo=repo,
        clock=clock,
        config=_config(pre_roll_sec=20.0),
    )

    for _ in range(10):
        await service.tick()
        clock.advance(5)

    # 20 seconds at 5 second ticks keeps the current sample plus four.
    assert service.status()["buffered_samples"] == 5


@pytest.mark.asyncio
async def test_recommendation_lookup_is_skipped_while_the_track_is_unchanged() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing()]),
        repo=repo,
        clock=clock,
    )

    for _ in range(5):
        await service.tick()
        clock.advance(5)

    # One lookup on the first tick, none for the steady state.
    assert repo.lookups == [TRACK_A]


@pytest.mark.asyncio
async def test_unmatched_track_is_not_observed_by_default() -> None:
    clock = Clock()
    repo = FakeRepo(match=None)
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing()]),
        repo=repo,
        clock=clock,
    )

    await service.tick()

    assert repo.sessions == []
    assert repo.samples == {}


@pytest.mark.asyncio
async def test_tension_failure_records_an_unusable_sample_and_continues() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([TensionTransportError("down")]),
        player=FakePlayer([_playing()]),
        repo=repo,
        clock=clock,
    )

    await service.tick()

    session_id = repo.sessions[0]["play_session_id"]
    rows = repo.samples[session_id]
    assert len(rows) == 1
    assert rows[0].fusion_level is None
    assert rows[0].actionable is False
    assert rows[0].reason == "tension_TensionTransportError"
    assert service.status()["counters"]["tension_errors"] == 1


@pytest.mark.asyncio
async def test_unreachable_player_is_counted() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([SpotifyPlayerState(reachable=False)]),
        repo=repo,
        clock=clock,
    )

    await service.tick()

    assert service.status()["counters"]["player_unreachable"] == 1


@pytest.mark.asyncio
async def test_missing_active_device_is_not_counted_as_api_unreachable() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer(
            [
                SpotifyPlayerState(
                    reachable=True,
                    is_playing=False,
                    device_available=False,
                )
            ]
        ),
        repo=repo,
        clock=clock,
    )

    await service.tick()

    assert service.status()["counters"]["player_unreachable"] == 0


# --------------------------------------------------------------------------
# End-to-end measurement through the loop
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_calming_playback_is_graded_good_end_to_end() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    high = _example("tension_driver_state_v1.valid.json", fusion_level=5)
    low = _example("tension_driver_state_v1.valid.json", fusion_level=2)

    # Baseline high for 6 idle ticks, then playback with Fusion dropping.
    tension = FakeTension([high] * 7 + [low] * 40)
    player_states = [SpotifyPlayerState(reachable=True, is_playing=False)] * 6
    for i in range(38):
        player_states.append(_playing(progress_ms=i * 5_000))
    player_states.append(_playing(TRACK_B, progress_ms=0))

    service = _service(
        tension=tension,
        player=FakePlayer(player_states),
        repo=repo,
        clock=clock,
    )

    for _ in range(len(player_states)):
        await service.tick()
        clock.advance(5)

    assert len(repo.outcomes) == 1
    outcome = repo.outcomes[0]
    assert outcome["provisional_grade"] == "good"
    assert outcome["unknown_reason"] is None
    assert outcome["baseline_mean"] == pytest.approx(5.0)
    assert outcome["effect_mean"] == pytest.approx(2.0)
    assert outcome["oriented_gain"] == pytest.approx(3.0)
    assert outcome["target_effect"] == "calm_down"
    assert repo.finished[0]["state"] == "scored"
    assert repo.finished[0]["end_reason"] == "completed"


@pytest.mark.asyncio
async def test_an_early_skip_is_graded_without_needing_fusion() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.degraded.json")]),
        player=FakePlayer(
            [
                _playing(progress_ms=0),
                _playing(progress_ms=10_000),
                _playing(TRACK_B, progress_ms=0),
            ]
        ),
        repo=repo,
        clock=clock,
    )

    await service.tick()
    clock.advance(10)
    await service.tick()
    clock.advance(5)
    await service.tick()

    assert len(repo.outcomes) == 1
    assert repo.outcomes[0]["provisional_grade"] == "early_skip"
    assert repo.outcomes[0]["skip_at_ms"] == 10_000


@pytest.mark.asyncio
async def test_a_system_switch_does_not_penalise_the_outgoing_track() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer(
            [
                _playing(progress_ms=0),
                _playing(progress_ms=10_000),
                _playing(TRACK_B, progress_ms=0),
            ]
        ),
        repo=repo,
        clock=clock,
    )

    await service.tick()
    clock.advance(10)
    await service.tick()
    service.note_system_playback(TRACK_B)
    clock.advance(5)
    await service.tick()

    outcome = repo.outcomes[0]
    assert outcome["end_reason"] == "replaced"
    assert outcome["provisional_grade"] == "unknown"
    assert outcome["unknown_reason"] == "non_user_interruption"


@pytest.mark.asyncio
async def test_each_session_gets_its_own_offsets_and_pre_roll() -> None:
    """Offsets are per session, and the pre-roll deliberately reaches back
    across a track change.

    The baseline is "the 30 seconds before this playback started", whatever was
    playing then. That is the carry-over effect the design acknowledges and
    records ``prev_track_id`` to control for later, not a leak to be prevented.
    """

    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json", fusion_level=3)]),
        player=FakePlayer(
            [
                _playing(TRACK_A, progress_ms=0),
                _playing(TRACK_B, progress_ms=0),
                _playing(TRACK_B, progress_ms=5_000),
            ]
        ),
        repo=repo,
        clock=clock,
    )

    await service.tick()
    clock.advance(5)
    await service.tick()
    clock.advance(5)
    await service.tick()

    first, second = repo.sessions[0], repo.sessions[1]
    assert first["prev_track_id"] is None
    assert second["prev_track_id"] == TRACK_A

    first_rows = repo.samples[first["play_session_id"]]
    second_rows = repo.samples[second["play_session_id"]]
    assert [row.offset_ms for row in first_rows] == [0]
    # The tick taken while TRACK_A played becomes TRACK_B's baseline at -5s.
    assert [row.offset_ms for row in second_rows] == [-5_000, 0, 5_000]


@pytest.mark.asyncio
async def test_report_stop_closes_the_session_with_a_precise_position() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing(progress_ms=0)]),
        repo=repo,
        clock=clock,
    )

    await service.tick()
    clock.advance(3)
    ended = await service.report_stop(end_reason="user_skip", position_ms=3_500)

    assert ended is True
    assert repo.outcomes[0]["provisional_grade"] == "early_skip"
    assert repo.outcomes[0]["skip_at_ms"] == 3_500


@pytest.mark.asyncio
async def test_report_stop_persists_the_policy_switch_reason() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing(progress_ms=0)]),
        repo=repo,
        clock=clock,
    )

    await service.tick()
    await service.report_stop(
        end_reason="policy_switch",
        position_ms=95_000,
        policy_switch_reason="plateau",
    )

    assert repo.finished[0]["end_reason"] == "policy_switch"
    assert repo.finished[0]["policy_switch_reason"] == "plateau"


@pytest.mark.asyncio
async def test_report_stop_without_a_session_is_a_no_op() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([SpotifyPlayerState(reachable=True, is_playing=False)]),
        repo=repo,
        clock=clock,
    )

    assert await service.report_stop(end_reason="user_skip") is False
    assert repo.outcomes == []


# --------------------------------------------------------------------------
# Lifecycle
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_start_closes_stale_sessions_from_a_previous_process() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([SpotifyPlayerState(reachable=True, is_playing=False)]),
        repo=repo,
        clock=clock,
        config=_config(poll_interval_sec=0.01, sample_retention_days=90),
    )

    await service.start()
    await service.stop()

    assert repo.closed_stale == 1
    assert repo.pruned == 1


@pytest.mark.asyncio
async def test_stop_finalizes_an_in_flight_session_as_unknown() -> None:
    """A shutdown mid-playback must not leave the row running forever, and must
    not be blamed on the driver."""

    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing()]),
        repo=repo,
        clock=clock,
        config=_config(poll_interval_sec=0.01),
    )

    await service.tick()
    await service.stop()

    assert len(repo.outcomes) == 1
    assert repo.outcomes[0]["provisional_grade"] == "unknown"
    assert repo.outcomes[0]["unknown_reason"] == "non_user_interruption"
    assert repo.finished[0]["state"] == "scored"


@pytest.mark.asyncio
async def test_run_loop_survives_a_failing_tick() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())

    class Exploding:
        async def get_player_state(self) -> SpotifyPlayerState:
            raise RuntimeError("boom")

    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=Exploding(),  # type: ignore[arg-type]
        repo=repo,
        clock=clock,
        config=_config(poll_interval_sec=0.01),
    )

    await service.start()
    for _ in range(200):
        await asyncio.sleep(0.005)
        if service.status()["last_error"]:
            break
    running_before_stop = service.status()["running"]
    await service.stop()

    status = service.status()
    assert status["last_error"] is not None
    assert "RuntimeError" in status["last_error"]
    # The loop kept going rather than dying on the first exception.
    assert running_before_stop is True
    assert status["counters"]["ticks"] >= 1


@pytest.mark.asyncio
async def test_status_reports_the_active_session() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing(progress_ms=1_000)]),
        repo=repo,
        clock=clock,
    )

    await service.tick()
    status = service.status()

    assert status["active_session"] is not None
    assert status["active_session"]["track_id"] == TRACK_A
    assert status["active_session"]["collected_samples"] == 1
    assert status["counters"]["sessions_started"] == 1


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------


def test_build_config_maps_settings_through() -> None:
    from app.infra.settings import Settings

    settings = Settings(
        observation_poll_interval_sec=3.0,
        observation_effect_start_sec=45.0,
        observation_grade_threshold=0.25,
        observation_pause_grace_sec=11.0,
        observation_target_level_refresh_up=3.5,
    )

    config = build_config(settings)

    assert config.poll_interval_sec == 3.0
    assert config.scoring.effect_start_sec == 45.0
    assert config.scoring.grade_threshold == 0.25
    assert config.scoring.target_level_refresh_up == 3.5
    assert config.tracker.pause_grace_sec == 11.0


def test_playback_observation_is_disabled_by_default() -> None:
    from app.infra.settings import Settings

    assert Settings().playback_observation_enabled is False
    assert Settings().observation_include_unrecommended is False
    assert Settings().observation_forward_enabled is False


# --------------------------------------------------------------------------
# Forwarding integration (Phase 2)
# --------------------------------------------------------------------------


class FakeForwarder:
    def __init__(self, *, delivered: int = 1, error: Exception | None = None) -> None:
        self.delivered = delivered
        self.error = error
        self.sweeps = 0

    async def sweep(self) -> Any:
        self.sweeps += 1
        if self.error is not None:
            raise self.error
        from app.services.playback_observation.forwarder import ForwardSweepResult

        return ForwardSweepResult(attempted=self.delivered, delivered=self.delivered)


@pytest.mark.asyncio
async def test_without_a_forwarder_nothing_is_delivered() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing()]),
        repo=repo,
        clock=clock,
    )

    await service.tick()

    assert service.status()["forwarding_enabled"] is False
    assert service.status()["counters"]["forward_delivered"] == 0


@pytest.mark.asyncio
async def test_a_finished_session_is_forwarded_without_waiting_for_the_sweep() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    forwarder = FakeForwarder()
    service = PlaybackObservationService(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer(
            [
                _playing(progress_ms=0),
                _playing(progress_ms=10_000),
                _playing(TRACK_B, progress_ms=0),
            ]
        ),
        repository=repo,  # type: ignore[arg-type]
        config=_config(forward_interval_sec=3600.0),
        clock=clock,
        session_id_factory=_ids(),
        forwarder=forwarder,  # type: ignore[arg-type]
    )

    await service.tick()
    clock.advance(10)
    await service.tick()
    clock.advance(5)
    await service.tick()

    # One sweep for the finished session, one for the first scheduled sweep.
    assert forwarder.sweeps >= 1
    assert service.status()["counters"]["forward_delivered"] >= 1
    assert service.status()["forwarding_enabled"] is True


@pytest.mark.asyncio
async def test_a_discarded_outcome_is_not_forwarded() -> None:
    """It carries no learning signal and its driver id is unusable."""

    clock = Clock()
    repo = FakeRepo(match=None)
    forwarder = FakeForwarder()
    service = PlaybackObservationService(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing()]),
        repository=repo,  # type: ignore[arg-type]
        config=_config(include_unrecommended=True, forward_interval_sec=3600.0),
        clock=clock,
        session_id_factory=_ids(),
        forwarder=forwarder,  # type: ignore[arg-type]
    )

    await service.tick()
    clock.advance(5)
    await service.stop()

    assert repo.outcomes[0]["provisional_grade"] == "discarded"
    # The scheduled sweep on the first tick may run; no sweep may be triggered
    # by finalising a discarded outcome.
    assert service.status()["counters"]["forward_delivered"] == forwarder.delivered


@pytest.mark.asyncio
async def test_the_sweep_runs_on_its_interval() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    forwarder = FakeForwarder(delivered=0)
    service = PlaybackObservationService(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([SpotifyPlayerState(reachable=True, is_playing=False)]),
        repository=repo,  # type: ignore[arg-type]
        config=_config(forward_interval_sec=30.0),
        clock=clock,
        session_id_factory=_ids(),
        forwarder=forwarder,  # type: ignore[arg-type]
    )

    # 12 ticks at 5s = 55s elapsed, so the 30s interval elapses once after the
    # first sweep.
    for _ in range(12):
        await service.tick()
        clock.advance(5)

    assert forwarder.sweeps == 2


@pytest.mark.asyncio
async def test_a_failing_sweep_does_not_break_the_tick() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    forwarder = FakeForwarder(error=RuntimeError("boom"))
    service = PlaybackObservationService(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing()]),
        repository=repo,  # type: ignore[arg-type]
        config=_config(),
        clock=clock,
        session_id_factory=_ids(),
        forwarder=forwarder,  # type: ignore[arg-type]
    )

    await service.tick()

    # The measurement still happened; only delivery failed.
    assert repo.sessions != []
    assert service.status()["counters"]["forward_delivered"] == 0


def test_build_default_service_only_attaches_a_forwarder_when_enabled() -> None:
    from app.infra.settings import Settings
    from app.services.playback_observation.service import build_default_service

    off = build_default_service(Settings(observation_forward_enabled=False))
    on = build_default_service(Settings(observation_forward_enabled=True))

    assert off.status()["forwarding_enabled"] is False
    assert on.status()["forwarding_enabled"] is True


# --------------------------------------------------------------------------
# tick observer hook (intervention loop, Phase A / A6)
# --------------------------------------------------------------------------


class FakeTickObserver:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def on_tick(
        self, *, now: datetime, session: Any, samples: Any, player: Any
    ) -> None:
        self.calls.append(
            {"now": now, "session": session, "samples": samples, "player": player}
        )
        if self.error is not None:
            raise self.error


def _service_with_observer(
    observer: FakeTickObserver,
    *,
    clock: Clock,
    repo: FakeRepo,
    player: FakePlayer | None = None,
) -> PlaybackObservationService:
    return PlaybackObservationService(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=player or FakePlayer([_playing()]),
        repository=repo,  # type: ignore[arg-type]
        config=_config(),
        clock=clock,
        session_id_factory=_ids(),
        tick_observer=observer,  # type: ignore[arg-type]
    )


@pytest.mark.asyncio
async def test_tick_observer_receives_the_active_session() -> None:
    clock = Clock()
    observer = FakeTickObserver()
    service = _service_with_observer(observer, clock=clock, repo=FakeRepo(match=_match()))

    await service.tick()

    assert len(observer.calls) == 1
    assert observer.calls[0]["now"] == T0
    assert observer.calls[0]["session"] is not None
    assert observer.calls[0]["session"].track_id == TRACK_A


@pytest.mark.asyncio
async def test_tick_observer_is_called_with_none_when_nothing_is_playing() -> None:
    clock = Clock()
    observer = FakeTickObserver()
    service = _service_with_observer(
        observer,
        clock=clock,
        repo=FakeRepo(match=_match()),
        player=FakePlayer([SpotifyPlayerState(reachable=True, is_playing=False)]),
    )

    await service.tick()

    assert len(observer.calls) == 1
    assert observer.calls[0]["session"] is None


@pytest.mark.asyncio
async def test_tick_observer_is_called_after_the_sample_is_recorded() -> None:
    """The intervention loop evaluates the snapshot, so this tick's sample has
    to already be in it when the hook runs."""

    clock = Clock()
    repo = FakeRepo(match=_match())
    seen: list[int] = []

    class Recording(FakeTickObserver):
        async def on_tick(
            self, *, now: datetime, session: Any, samples: Any, player: Any
        ) -> None:
            seen.append(len(samples))

    observer = Recording()
    service = _service_with_observer(observer, clock=clock, repo=repo)

    await service.tick()
    clock.advance(5)
    await service.tick()

    assert seen == [1, 2]


@pytest.mark.asyncio
async def test_a_failing_tick_observer_does_not_break_observation() -> None:
    """A fault in the intervention loop must never stop the biometric record."""

    clock = Clock()
    repo = FakeRepo(match=_match())
    observer = FakeTickObserver(error=RuntimeError("boom"))
    service = _service_with_observer(observer, clock=clock, repo=repo)

    await service.tick()

    assert repo.sessions != []
    assert repo.samples != {}
    assert service.status()["last_error"] is None


@pytest.mark.asyncio
async def test_no_observer_leaves_behaviour_unchanged() -> None:
    clock = Clock()
    with_repo = FakeRepo(match=_match())
    without_repo = FakeRepo(match=_match())

    with_observer = _service_with_observer(FakeTickObserver(), clock=clock, repo=with_repo)
    without_observer = PlaybackObservationService(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing()]),
        repository=without_repo,  # type: ignore[arg-type]
        config=_config(),
        clock=Clock(),
        session_id_factory=_ids(),
    )

    await with_observer.tick()
    await without_observer.tick()

    assert with_repo.sessions[0].keys() == without_repo.sessions[0].keys()
    assert with_observer.status()["counters"] == without_observer.status()["counters"]


@pytest.mark.asyncio
async def test_sample_snapshot_is_a_copy() -> None:
    clock = Clock()
    service = _service_with_observer(
        FakeTickObserver(), clock=clock, repo=FakeRepo(match=_match())
    )

    await service.tick()
    snapshot = service.sample_snapshot()
    snapshot.clear()

    assert service.sample_snapshot() != []


@pytest.mark.asyncio
async def test_sample_snapshot_is_empty_without_an_active_session() -> None:
    clock = Clock()
    service = _service_with_observer(
        FakeTickObserver(),
        clock=clock,
        repo=FakeRepo(match=_match()),
        player=FakePlayer([SpotifyPlayerState(reachable=True, is_playing=False)]),
    )

    await service.tick()

    assert service.sample_snapshot() == []


# --------------------------------------------------------------------------
# Intervention attribution binding (Phase B / B4)
#
# Without an explicit binding a session is matched back to a recommendation by
# looking up the track id, which takes "the most recent snapshot containing
# this track". That is fine for a one-shot recommendation and wrong once one
# intervention plays several tracks from snapshots written seconds apart.
# --------------------------------------------------------------------------


def _binding(track_id: str = TRACK_A, attempt_no: int = 2) -> Any:
    from uuid import UUID as _UUID

    from app.services.playback_observation.service import SystemPlaybackBinding

    return SystemPlaybackBinding(
        track_id=track_id,
        context_id="ctx-attempt-2",
        driver_id="driver_001",
        target_effect="calm_down",
        intervention_id=_UUID("88888888-8888-8888-8888-888888888888"),
        attempt_no=attempt_no,
    )


@pytest.mark.asyncio
async def test_a_binding_attributes_the_session_without_a_lookup() -> None:
    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing()]),
        repo=repo,
        clock=clock,
    )
    service.note_system_playback(TRACK_A, binding=_binding())

    await service.tick()

    assert repo.lookups == []
    session = repo.sessions[0]
    assert session["context_id"] == "ctx-attempt-2"
    assert session["attempt_no"] == 2
    assert session["intervention_id"] is not None


@pytest.mark.asyncio
async def test_a_binding_for_a_different_track_is_ignored() -> None:
    """The driver started something else. Attributing their choice to the
    loop's attempt would be a lie in the ledger."""

    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing(track_id=TRACK_B)]),
        repo=repo,
        clock=clock,
    )
    service.note_system_playback(TRACK_A, binding=_binding(track_id=TRACK_A))

    await service.tick()

    assert repo.lookups == [TRACK_B]
    assert repo.sessions[0]["attempt_no"] is None


@pytest.mark.asyncio
async def test_the_binding_is_consumed_by_the_session_it_described() -> None:
    """Leaving it set would attribute the driver's next manual play to the same
    attempt."""

    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing(), _playing(track_id=TRACK_B)]),
        repo=repo,
        clock=clock,
    )
    service.note_system_playback(TRACK_A, binding=_binding())

    await service.tick()
    clock.advance(5)
    await service.tick()

    assert repo.sessions[0]["attempt_no"] == 2
    assert repo.sessions[1]["attempt_no"] is None


@pytest.mark.asyncio
async def test_playback_without_a_binding_keeps_the_old_lookup() -> None:
    """Ordinary recommendations and manual plays are unaffected."""

    clock = Clock()
    repo = FakeRepo(match=_match())
    service = _service(
        tension=FakeTension([_example("tension_driver_state_v1.valid.json")]),
        player=FakePlayer([_playing()]),
        repo=repo,
        clock=clock,
    )

    await service.tick()

    assert repo.lookups == [TRACK_A]
    assert repo.sessions[0]["context_id"] == "ctx-1"
    assert repo.sessions[0]["intervention_id"] is None
