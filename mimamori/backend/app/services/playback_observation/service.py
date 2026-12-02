"""Playback observation supervisor (self-improving reranker, Phase 1).

One asyncio task, started from the FastAPI lifespan and disabled by default.
Each tick it reads TAN_tension and the Spotify player, feeds the session state
machine, and on session end computes and stores the measurement.

Scope boundaries worth keeping in mind when extending this:

* Measurement and delivery are separate. Outcomes are stored with
  ``forwarded_at IS NULL``; ``forwarder.py`` delivers them to TAN_recommender
  on its own retry loop.
* Session state lives in memory, so only one process may run this loop.
  ``infra/owner_lease.py`` enforces that; a second instance stays standby.
* TAN_tension is polled here independently of ``tools/tension_bridge.py``.
  Two 5-second readers on a read-only endpoint is not a load concern.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol
from uuid import UUID, uuid4

from app.adapters.spotify_client import SpotifyPlayerState
from app.adapters.spotify_player_state_client import SpotifyPlayerStateClient
from app.infra.repositories.playback_observation_repository import (
    PlaybackObservationRepository,
    SampleRow,
)
from app.infra.settings import Settings, get_settings
from app.integrations.tension_client import TensionClient, TensionClientError
from app.schemas.tension_models import TensionDriverState
from app.services.music_recommender_client import MusicRecommenderClient
from app.services.playback_observation.forwarder import EffectOutcomeForwarder
from app.services.playback_observation.scoring import (
    OutcomeMeasurement,
    PlaybackFacts,
    ScoringParams,
    TensionSample,
    compute_measurement,
)
from app.services.playback_observation.session_state import (
    ActiveSession,
    EndedSession,
    PlaybackSessionTracker,
    PlayerObservation,
    RecommendationRef,
    TrackerParams,
)
from app.services.tension_bridge_policy import is_actionable


logger = logging.getLogger(__name__)

ClockCallable = Callable[[], datetime]

# Reason used when the observer itself stops. It has to be one of the
# non-user-driven reasons so the playback grades as unknown rather than being
# blamed on the driver.
OBSERVER_STOP_REASON = "session_lost"


class TensionStateProvider(Protocol):
    async def get_latest_state(self) -> TensionDriverState: ...


class PlayerStateProvider(Protocol):
    async def get_player_state(self) -> SpotifyPlayerState: ...


class TickObserver(Protocol):
    """Notified after every completed observation tick.

    Deliberately narrow, and deliberately a Protocol: the intervention loop
    needs the Fusion samples this service already holds, but this service must
    not depend on the intervention package in return.

    The intervention loop rides on this hook rather than running a loop of its
    own. A second loop would poll TAN_tension again, hold a second and possibly
    disagreeing view of the same samples, and race this one for the session
    state. ``on_tick`` is called after this tick's sample has been recorded, so
    what it receives is settled.

    Samples and the player reading are passed in rather than fetched back out
    of this service, so the observer never needs a reference to it. The player
    reading carries the active device and the playback position, which is what
    the intervention loop needs to target a switch and to report where the
    outgoing track was stopped.
    """

    async def on_tick(
        self,
        *,
        now: datetime,
        session: ActiveSession | None,
        samples: list[TensionSample],
        player: PlayerObservation,
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class SystemPlaybackBinding:
    """What the intervention loop knows about a track it just asked for.

    Supplied at command time so the resulting session is attributed to the
    right attempt, rather than inferred afterwards from the track id.
    """

    track_id: str
    context_id: str
    driver_id: str
    target_effect: str | None = None
    intervention_id: UUID | None = None
    attempt_no: int | None = None


@dataclass(frozen=True, slots=True)
class ObservationConfig:
    poll_interval_sec: float = 5.0
    pre_roll_sec: float = 60.0
    tension_max_age_sec: float = 15.0
    recommendation_lookup_window_min: int = 120
    include_unrecommended: bool = False
    sample_retention_days: int = 90
    forward_interval_sec: float = 60.0
    scoring: ScoringParams = field(default_factory=ScoringParams)
    tracker: TrackerParams = field(default_factory=TrackerParams)


def build_config(settings: Settings | None = None) -> ObservationConfig:
    settings = settings or get_settings()
    return ObservationConfig(
        poll_interval_sec=settings.observation_poll_interval_sec,
        pre_roll_sec=settings.observation_pre_roll_sec,
        tension_max_age_sec=settings.observation_tension_max_age_sec,
        recommendation_lookup_window_min=(settings.observation_recommendation_lookup_window_min),
        include_unrecommended=settings.observation_include_unrecommended,
        sample_retention_days=settings.observation_sample_retention_days,
        forward_interval_sec=settings.observation_forward_interval_sec,
        scoring=ScoringParams(
            baseline_window_sec=settings.observation_baseline_window_sec,
            effect_start_sec=settings.observation_effect_start_sec,
            min_baseline_samples=settings.observation_min_baseline_samples,
            min_effect_samples=settings.observation_min_effect_samples,
            min_coverage_ratio=settings.observation_min_coverage_ratio,
            grade_threshold=settings.observation_grade_threshold,
            early_skip_sec=settings.observation_early_skip_sec,
            late_skip_completion=settings.observation_late_skip_completion,
            target_level_calm_down=settings.observation_target_level_calm_down,
            target_level_refresh_up=settings.observation_target_level_refresh_up,
        ),
        tracker=TrackerParams(
            pause_grace_sec=settings.observation_pause_grace_sec,
            lost_grace_sec=settings.observation_lost_grace_sec,
            completion_grace_ms=settings.observation_completion_grace_ms,
        ),
    )


@dataclass(frozen=True, slots=True)
class BufferedSample:
    """A Fusion observation before it is attached to a playback session."""

    sampled_at: datetime
    fusion_valid: bool
    actionable: bool
    reason: str
    fusion_level: int | None = None
    au_level: int | None = None
    rri_level: int | None = None
    rri_value: float | None = None
    measurement_status: str | None = None
    age_sec: float | None = None
    tension_sequence: int | None = None
    tension_session_id: UUID | None = None

    @property
    def usable(self) -> bool:
        # Same predicate as the Phase 0 probe: the contract also reports a valid
        # Fusion in analysis mode and stopped state, and neither may be used.
        return self.fusion_valid and self.actionable and self.fusion_level is not None


@dataclass(slots=True)
class ObservationCounters:
    ticks: int = 0
    tension_errors: int = 0
    player_unreachable: int = 0
    sessions_started: int = 0
    sessions_ended: int = 0
    outcomes_written: int = 0
    samples_recorded: int = 0
    forward_delivered: int = 0
    forward_failed: int = 0
    forward_rejected: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "ticks": self.ticks,
            "tension_errors": self.tension_errors,
            "player_unreachable": self.player_unreachable,
            "sessions_started": self.sessions_started,
            "sessions_ended": self.sessions_ended,
            "outcomes_written": self.outcomes_written,
            "samples_recorded": self.samples_recorded,
            "forward_delivered": self.forward_delivered,
            "forward_failed": self.forward_failed,
            "forward_rejected": self.forward_rejected,
        }


def build_tension_sample(
    *,
    sampled_at: datetime,
    snapshot: TensionDriverState,
    max_acceptable_age_sec: float,
) -> BufferedSample:
    actionable = is_actionable(snapshot, max_acceptable_age_sec=max_acceptable_age_sec)
    quality = snapshot.quality
    measurement = snapshot.measurement
    rri_value = measurement.rri.value
    return BufferedSample(
        sampled_at=sampled_at,
        fusion_valid=quality.fusion.valid,
        actionable=actionable.actionable,
        reason=actionable.reason,
        fusion_level=measurement.fusion.level,
        au_level=measurement.au.level,
        rri_level=measurement.rri.level,
        rri_value=float(rri_value) if rri_value is not None else None,
        measurement_status=snapshot.measurement_status,
        age_sec=(
            float(snapshot.freshness.age_sec) if snapshot.freshness.age_sec is not None else None
        ),
        tension_sequence=snapshot.sequence,
        tension_session_id=snapshot.session_id,
    )


class PlaybackObservationService:
    def __init__(
        self,
        *,
        tension: TensionStateProvider,
        player: PlayerStateProvider,
        repository: PlaybackObservationRepository | None = None,
        config: ObservationConfig | None = None,
        clock: ClockCallable | None = None,
        session_id_factory: Callable[[], UUID] = uuid4,
        forwarder: EffectOutcomeForwarder | None = None,
        tick_observer: TickObserver | None = None,
    ) -> None:
        self._tension = tension
        self._player = player
        self._repo = repository or PlaybackObservationRepository()
        self._config = config or build_config()
        self._forwarder = forwarder
        self._tick_observer = tick_observer
        self._binding: SystemPlaybackBinding | None = None
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._tracker = PlaybackSessionTracker(
            params=self._config.tracker,
            session_id_factory=session_id_factory,
            observe_unrecommended=self._config.include_unrecommended,
        )
        self._buffer: deque[BufferedSample] = deque()
        self._session_samples: list[TensionSample] = []
        self._counters = ObservationCounters()
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._last_tick_at: datetime | None = None
        self._last_error: str | None = None
        self._last_forward_sweep_at: datetime | None = None

    # ------------------------------------------------------------- lifecycle

    async def start(self) -> None:
        if self._task is not None:
            return
        closed = await self._repo.close_stale_running_sessions()
        if closed:
            logger.info("closed %s stale running playback sessions", closed)
        if self._config.sample_retention_days > 0:
            pruned = await self._repo.delete_samples_older_than(
                days=self._config.sample_retention_days
            )
            if pruned:
                logger.info("pruned %s tension samples past retention", pruned)

        self._stop.clear()
        self._task = asyncio.create_task(self.run())
        logger.info(
            "playback observation started interval_sec=%s pre_roll_sec=%s",
            self._config.poll_interval_sec,
            self._config.pre_roll_sec,
        )

    async def stop(self) -> None:
        self._stop.set()
        task, self._task = self._task, None
        if task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await task

        ended = self._tracker.force_end(now=self._clock(), end_reason=OBSERVER_STOP_REASON)
        if ended is not None:
            await self._finalize(ended)

        # Duck-typed so tests can inject a plain stub provider. The real
        # TensionClient owns an httpx client that must be released.
        aclose = getattr(self._tension, "aclose", None)
        if callable(aclose):
            await aclose()

        logger.info("playback observation stopped")

    async def run(self) -> None:
        while not self._stop.is_set():
            try:
                await self.tick()
            except Exception as exc:  # pragma: no cover - loop must survive
                self._last_error = f"{type(exc).__name__}: {exc}"
                logger.exception("playback observation tick failed")
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(
                    self._stop.wait(),
                    timeout=self._config.poll_interval_sec,
                )

    # ------------------------------------------------------------------ tick

    async def tick(self) -> None:
        now = self._clock()
        self._counters.ticks += 1
        self._last_tick_at = now

        sample = await self._read_tension(now)
        self._append_buffer(sample, now)

        player = await self._read_player()
        recommendation = await self._lookup_recommendation(player)

        decision = self._tracker.observe(
            player=player,
            now=now,
            recommendation=recommendation,
        )

        if decision.ended is not None:
            self._counters.sessions_ended += 1
            await self._finalize(decision.ended)

        if decision.started is not None:
            self._counters.sessions_started += 1
            await self._open_session(decision.started)

        if decision.active is not None:
            await self._record_sample(decision.active, sample)

        await self._notify_tick_observer(now=now, session=decision.active, player=player)

        await self._maybe_sweep_forwards(now)

    async def _notify_tick_observer(
        self,
        *,
        now: datetime,
        session: ActiveSession | None,
        player: PlayerObservation,
    ) -> None:
        """Hand the tick to the intervention loop, if one is attached.

        Failures are swallowed on purpose and in the same spirit as ``run``'s
        catch-all: observation is the thing that produces the biometric record,
        and a fault in the intervention loop must never be able to stop it.
        """

        if self._tick_observer is None:
            return
        try:
            await self._tick_observer.on_tick(
                now=now,
                session=session,
                samples=self.sample_snapshot(),
                player=player,
            )
        except Exception as exc:  # pragma: no cover - defensive, loop must survive
            logger.warning("intervention tick observer failed: %s", exc, exc_info=True)

    async def _maybe_sweep_forwards(self, now: datetime) -> None:
        if self._forwarder is None:
            return
        last = self._last_forward_sweep_at
        if last is not None and now - last < timedelta(seconds=self._config.forward_interval_sec):
            return
        self._last_forward_sweep_at = now
        await self._sweep_forwards()

    async def _sweep_forwards(self) -> None:
        if self._forwarder is None:
            return
        try:
            result = await self._forwarder.sweep()
        except Exception as exc:  # pragma: no cover - delivery is best effort
            logger.warning("effect outcome forward sweep failed: %s", exc)
            return
        self._counters.forward_delivered += result.delivered
        self._counters.forward_failed += result.failed
        self._counters.forward_rejected += result.rejected

    async def _read_tension(self, now: datetime) -> BufferedSample:
        try:
            snapshot = await self._tension.get_latest_state()
        except TensionClientError as exc:
            self._counters.tension_errors += 1
            return BufferedSample(
                sampled_at=now,
                fusion_valid=False,
                actionable=False,
                reason=f"tension_{type(exc).__name__}",
            )
        return build_tension_sample(
            sampled_at=now,
            snapshot=snapshot,
            max_acceptable_age_sec=self._config.tension_max_age_sec,
        )

    async def _read_player(self) -> PlayerObservation:
        state = await self._player.get_player_state()
        if not state.reachable:
            self._counters.player_unreachable += 1
        return PlayerObservation(
            reachable=state.reachable,
            is_playing=state.is_playing,
            track_id=state.track_id,
            progress_ms=state.progress_ms,
            duration_ms=state.duration_ms,
            device_available=state.device_available,
            device_id=state.device_id,
        )

    async def _lookup_recommendation(
        self,
        player: PlayerObservation,
    ) -> RecommendationRef | None:
        """Resolve the playing track to a recommendation, if a session may start.

        Skipped entirely while the same track keeps playing, so the steady state
        costs no database round trip.
        """

        if not player.reachable or not player.is_playing or not player.track_id:
            return None
        active = self._tracker.active
        if active is not None and active.track_id == player.track_id:
            return None

        binding = self._binding
        if binding is not None and binding.track_id == player.track_id:
            return RecommendationRef(
                context_id=binding.context_id,
                driver_id=binding.driver_id,
                is_recommended=True,
                recommendation_id=f"rec-{binding.context_id}",
                target_effect=binding.target_effect,
                intervention_id=binding.intervention_id,
                attempt_no=binding.attempt_no,
            )

        match = await self._repo.find_recommended_track(
            track_id=player.track_id,
            lookup_window_min=self._config.recommendation_lookup_window_min,
        )
        if match is not None:
            return RecommendationRef(
                context_id=match.context_id,
                driver_id=match.driver_id,
                is_recommended=True,
                recommendation_id=f"rec-{match.context_id}",
                target_effect=match.target_effect,
            )

        return RecommendationRef(
            context_id=f"unmatched:{player.track_id}",
            driver_id=get_settings().spotify_default_driver_id,
            is_recommended=False,
        )

    # ------------------------------------------------------------- persistence

    def _append_buffer(self, sample: BufferedSample, now: datetime) -> None:
        self._buffer.append(sample)
        horizon = now - timedelta(seconds=self._config.pre_roll_sec)
        while self._buffer and self._buffer[0].sampled_at < horizon:
            self._buffer.popleft()

    @staticmethod
    def _offset_ms(session: ActiveSession, sampled_at: datetime) -> int:
        return int((sampled_at - session.started_at).total_seconds() * 1000)

    def _to_row(self, session: ActiveSession, sample: BufferedSample) -> SampleRow:
        return SampleRow(
            offset_ms=self._offset_ms(session, sample.sampled_at),
            sampled_at_utc=sample.sampled_at,
            fusion_level=sample.fusion_level,
            au_level=sample.au_level,
            rri_level=sample.rri_level,
            rri_value=sample.rri_value,
            measurement_status=sample.measurement_status,
            fusion_valid=sample.fusion_valid,
            age_sec=sample.age_sec,
            tension_sequence=sample.tension_sequence,
            tension_session_id=sample.tension_session_id,
            actionable=sample.actionable,
            reason=sample.reason,
        )

    async def _open_session(self, session: ActiveSession) -> None:
        await self._repo.create_session(
            play_session_id=session.play_session_id,
            context_id=session.context_id,
            driver_id=session.driver_id,
            track_id=session.track_id,
            recommendation_id=session.recommendation_id,
            target_effect=session.target_effect,
            started_at_utc=session.started_at,
            start_reason=session.start_reason,
            track_duration_ms=session.track_duration_ms,
            prev_track_id=session.prev_track_id,
            tension_session_id=self._current_tension_session_id(),
            is_recommended=session.is_recommended,
            intervention_id=session.intervention_id,
            attempt_no=session.attempt_no,
        )
        # Consumed: the binding described one command, and leaving it set would
        # attribute the driver's next manual play to the same attempt.
        if self._binding is not None and self._binding.track_id == session.track_id:
            self._binding = None

        # Backfill the pre-roll baseline. The final buffer entry is this tick's
        # sample, which is recorded separately at offset zero.
        backfill = list(self._buffer)[:-1]
        self._session_samples = []
        rows: list[SampleRow] = []
        for sample in backfill:
            row = self._to_row(session, sample)
            rows.append(row)
            self._session_samples.append(
                TensionSample(
                    offset_ms=row.offset_ms,
                    fusion_level=sample.fusion_level,
                    usable=sample.usable,
                )
            )
        if rows:
            await self._repo.insert_samples(play_session_id=session.play_session_id, samples=rows)
            self._counters.samples_recorded += len(rows)

    async def _record_sample(
        self,
        session: ActiveSession,
        sample: BufferedSample,
    ) -> None:
        row = self._to_row(session, sample)
        self._session_samples.append(
            TensionSample(
                offset_ms=row.offset_ms,
                fusion_level=sample.fusion_level,
                usable=sample.usable,
            )
        )
        await self._repo.insert_samples(play_session_id=session.play_session_id, samples=[row])
        self._counters.samples_recorded += 1

    async def _finalize(
        self,
        ended: EndedSession,
        *,
        policy_switch_reason: str | None = None,
    ) -> None:
        session = ended.session
        samples = self._session_samples
        self._session_samples = []

        measurement = compute_measurement(
            samples,
            PlaybackFacts(
                driver_id=session.driver_id,
                track_id=session.track_id,
                is_recommended=session.is_recommended,
                target_effect=session.target_effect,
                end_reason=ended.end_reason,
                skip_at_ms=ended.skip_at_ms,
                completion_ratio=ended.completion_ratio,
            ),
            self._config.scoring,
        )

        state = "discarded" if measurement.provisional_grade == "discarded" else "scored"
        await self._repo.finish_session(
            policy_switch_reason=policy_switch_reason,
            play_session_id=session.play_session_id,
            ended_at_utc=ended.ended_at,
            end_reason=ended.end_reason,
            played_ms=ended.played_ms,
            skip_at_ms=ended.skip_at_ms,
            completion_ratio=ended.completion_ratio,
            track_duration_ms=session.track_duration_ms,
            state=state,
        )
        written = await self._repo.insert_outcome(
            play_session_id=session.play_session_id,
            driver_id=session.driver_id,
            track_id=session.track_id,
            context_id=session.context_id,
            target_effect=session.target_effect,
            baseline_mean=measurement.baseline_mean,
            baseline_n=measurement.baseline_n,
            effect_mean=measurement.effect_mean,
            effect_n=measurement.effect_n,
            coverage_ratio=measurement.coverage_ratio,
            oriented_gain=measurement.oriented_gain,
            skip_at_ms=ended.skip_at_ms,
            completion_ratio=ended.completion_ratio,
            end_reason=ended.end_reason,
            driving_context=None,
            provisional_grade=measurement.provisional_grade,
            unknown_reason=measurement.unknown_reason,
            rule_version=measurement.rule_version,
        )
        if written:
            self._counters.outcomes_written += 1

        self._log_outcome(session, ended, measurement)

        # Deliver promptly rather than waiting for the next scheduled sweep. The
        # row is already durable, so a failure here just leaves it pending.
        if written and measurement.provisional_grade != "discarded":
            await self._sweep_forwards()

    def _log_outcome(
        self,
        session: ActiveSession,
        ended: EndedSession,
        measurement: OutcomeMeasurement,
    ) -> None:
        logger.info(
            "playback observed session=%s track=%s driver=%s end_reason=%s "
            "grade=%s unknown_reason=%s baseline=%s/%s effect=%s/%s "
            "coverage=%s gain=%s",
            session.play_session_id,
            session.track_id,
            session.driver_id,
            ended.end_reason,
            measurement.provisional_grade,
            measurement.unknown_reason or "-",
            _round(measurement.baseline_mean),
            measurement.baseline_n,
            _round(measurement.effect_mean),
            measurement.effect_n,
            _round(measurement.coverage_ratio),
            _round(measurement.oriented_gain),
        )

    def _current_tension_session_id(self) -> UUID | None:
        for sample in reversed(self._buffer):
            if sample.tension_session_id is not None:
                return sample.tension_session_id
        return None

    # ------------------------------------------------------------------ public

    def note_system_playback(
        self,
        track_id: str | None,
        *,
        binding: SystemPlaybackBinding | None = None,
    ) -> None:
        """Flag a playback this service itself asked for.

        ``binding`` attaches the intervention attempt directly. Without it the
        session is matched back to a recommendation by looking up the track id,
        which picks "the most recent snapshot containing this track" -- fine for
        a one-shot recommendation, wrong once an intervention plays several
        tracks from snapshots written seconds apart, and wrong in a way that
        only shows up as mislabelled attempts much later.
        """

        self._tracker.note_system_playback(track_id)
        self._binding = binding if track_id else None

    def attach_tick_observer(self, observer: TickObserver | None) -> None:
        """Attach the observer after construction.

        Needed because the intervention executor holds a reference to this
        service (to close the outgoing session) while the coordinator that owns
        the executor is the observer -- so one of the two has to be wired in a
        second step.
        """

        self._tick_observer = observer

    def sample_snapshot(self) -> list[TensionSample]:
        """The active session's samples so far, as a copy.

        The intervention loop evaluates the goal from these while the track is
        still playing, which is why it is a snapshot rather than the live list:
        handing out the internal list would let a caller mutate what the final
        outcome is computed from.

        ``TensionSample`` is frozen, so a shallow copy is enough. Empty when no
        session is active.
        """

        return list(self._session_samples)

    def baseline_snapshot(self, window_sec: float) -> tuple[float | None, int]:
        """Mean and count of usable Fusion over the last ``window_sec``.

        This is where an intervention's baseline comes from: the pre-roll ring
        buffer already holds the seconds *before* the trigger, which is exactly
        the reference the whole session is then measured against.

        Deliberately distinct from a playback session's own baseline. That one
        is relative to a track's start, and for a second or third attempt it
        falls inside the previous track. This one is frozen once, when the
        intervention opens.
        """

        if not self._buffer:
            return None, 0
        horizon = self._buffer[-1].sampled_at - timedelta(seconds=window_sec)
        levels = [
            float(sample.fusion_level)
            for sample in self._buffer
            if sample.sampled_at >= horizon and sample.usable and sample.fusion_level is not None
        ]
        if not levels:
            return None, 0
        return sum(levels) / len(levels), len(levels)

    async def report_stop(
        self,
        *,
        end_reason: str,
        position_ms: int | None = None,
        policy_switch_reason: str | None = None,
    ) -> bool:
        """End the active session now, from an explicit client signal.

        Returns False when there was nothing to end.
        """

        ended = self._tracker.force_end(
            now=self._clock(),
            end_reason=end_reason,
            position_ms=position_ms,
        )
        if ended is None:
            return False
        self._counters.sessions_ended += 1
        await self._finalize(
            ended,
            policy_switch_reason=policy_switch_reason,
        )
        return True

    def status(self) -> dict[str, Any]:
        active = self._tracker.active
        return {
            "running": self._task is not None and not self._task.done(),
            "last_tick_at_utc": (
                self._last_tick_at.isoformat().replace("+00:00", "Z")
                if self._last_tick_at
                else None
            ),
            "last_error": self._last_error,
            "buffered_samples": len(self._buffer),
            "poll_interval_sec": self._config.poll_interval_sec,
            "forwarding_enabled": self._forwarder is not None,
            "counters": self._counters.as_dict(),
            "active_session": (
                {
                    "play_session_id": str(active.play_session_id),
                    "track_id": active.track_id,
                    "context_id": active.context_id,
                    "driver_id": active.driver_id,
                    "target_effect": active.target_effect,
                    "is_recommended": active.is_recommended,
                    "start_reason": active.start_reason,
                    "started_at_utc": active.started_at.isoformat().replace("+00:00", "Z"),
                    "max_progress_ms": active.max_progress_ms,
                    "track_duration_ms": active.track_duration_ms,
                    "collected_samples": len(self._session_samples),
                }
                if active is not None
                else None
            ),
        }


def _round(value: float | None, digits: int = 3) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


# --------------------------------------------------------------------------
# Process-wide handle so the playback endpoint can flag system-initiated plays
# --------------------------------------------------------------------------

_service: PlaybackObservationService | None = None


def get_observation_service() -> PlaybackObservationService | None:
    return _service


def set_observation_service(service: PlaybackObservationService | None) -> None:
    global _service
    _service = service


def build_default_service(
    settings: Settings | None = None,
    *,
    tick_observer: TickObserver | None = None,
) -> PlaybackObservationService:
    settings = settings or get_settings()
    tension = TensionClient(
        base_url=settings.observation_tension_base_url,
        timeout_ms=settings.observation_tension_timeout_ms,
    )
    forwarder = None
    if settings.observation_forward_enabled:
        forwarder = EffectOutcomeForwarder(
            sender=MusicRecommenderClient(),
            batch_size=settings.observation_forward_batch_size,
            max_attempts=settings.observation_forward_max_attempts,
        )
    return PlaybackObservationService(
        tension=tension,
        player=SpotifyPlayerStateClient(),
        config=build_config(settings),
        forwarder=forwarder,
        tick_observer=tick_observer,
    )
