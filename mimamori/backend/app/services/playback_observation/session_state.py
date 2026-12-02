"""Playback session state machine. Pure logic, no IO.

Implements section 10.1 of the design document. The tracker is fed one player
observation per tick and decides whether a session starts, continues or ends,
and with which ``end_reason``.

The hard part is that Spotify's player API does not tell us *why* playback
stopped. Distinguishing a real skip from a pause, a Bluetooth drop or a
system-initiated switch has to be inferred here, because grading a non-user
interruption as an early skip would penalise a track for something the driver
never did.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class PlayerObservation:
    """What the player reported this tick.

    ``reachable`` false means the player state could not be read at all, which
    is different from "nothing is playing".
    """

    reachable: bool
    is_playing: bool = False
    track_id: str | None = None
    progress_ms: int | None = None
    duration_ms: int | None = None
    # False means the provider is reachable but has no active playback device.
    # None preserves compatibility with providers that cannot report it.
    device_available: bool | None = None
    # Which device is playing. Unused by the tracker; carried so the
    # intervention loop can target it when Phase B starts switching tracks.
    device_id: str | None = None


@dataclass(frozen=True, slots=True)
class RecommendationRef:
    """The recommendation a played track was matched against."""

    context_id: str
    driver_id: str
    is_recommended: bool
    recommendation_id: str | None = None
    target_effect: str | None = None
    # Set only when the intervention loop asked for this track. Carrying it
    # here is what lets the outcome say which attempt it belongs to, which is
    # what decision D2's filter reads on the recommender side.
    intervention_id: UUID | None = None
    attempt_no: int | None = None


@dataclass(frozen=True, slots=True)
class TrackerParams:
    pause_grace_sec: float = 20.0
    lost_grace_sec: float = 30.0
    completion_grace_ms: int = 10_000


@dataclass(slots=True)
class ActiveSession:
    play_session_id: UUID
    track_id: str
    context_id: str
    driver_id: str
    is_recommended: bool
    started_at: datetime
    start_reason: str
    recommendation_id: str | None = None
    target_effect: str | None = None
    prev_track_id: str | None = None
    track_duration_ms: int | None = None
    max_progress_ms: int = 0
    not_playing_since: datetime | None = None
    unreachable_since: datetime | None = None
    intervention_id: UUID | None = None
    attempt_no: int | None = None


@dataclass(frozen=True, slots=True)
class EndedSession:
    session: ActiveSession
    ended_at: datetime
    end_reason: str
    played_ms: int
    skip_at_ms: int | None
    completion_ratio: float | None


@dataclass(frozen=True, slots=True)
class TrackerDecision:
    ended: EndedSession | None = None
    started: ActiveSession | None = None
    # The session this tick's Fusion sample belongs to, after any transition.
    active: ActiveSession | None = None


class PlaybackSessionTracker:
    def __init__(
        self,
        *,
        params: TrackerParams | None = None,
        session_id_factory: Callable[[], UUID] = uuid4,
        observe_unrecommended: bool = False,
    ) -> None:
        self._params = params or TrackerParams()
        self._new_id = session_id_factory
        self._observe_unrecommended = observe_unrecommended
        self._active: ActiveSession | None = None
        # The track seen playing on the previous tick, observed or not. Used for
        # prev_track_id, so it must never be updated before the start decision.
        self._last_seen_track_id: str | None = None
        self._pending_system_track: str | None = None

    @property
    def active(self) -> ActiveSession | None:
        return self._active

    def note_system_playback(self, track_id: str | None) -> None:
        """Record that the backend itself asked for ``track_id`` to play.

        Without this the next track change is indistinguishable from the driver
        pressing next, and the outgoing track would be blamed for a skip that
        the system caused.
        """

        self._pending_system_track = track_id

    def observe(
        self,
        *,
        player: PlayerObservation,
        now: datetime,
        recommendation: RecommendationRef | None,
    ) -> TrackerDecision:
        ended = self._advance_active(player=player, now=now)
        if ended is not None:
            self._active = None

        started = self._maybe_start(player=player, now=now, recommendation=recommendation)

        # Updated last, after the start decision has consumed the previous value.
        if player.reachable:
            self._last_seen_track_id = player.track_id

        return TrackerDecision(ended=ended, started=started, active=self._active)

    def force_end(
        self,
        *,
        now: datetime,
        end_reason: str,
        position_ms: int | None = None,
    ) -> EndedSession | None:
        """Close the active session without waiting for a player observation.

        Two callers: shutdown, and an explicit client signal. The client path
        matters for accuracy -- polling every 5 seconds can misplace
        ``skip_at_ms`` by up to a full interval, which is a lot when the early
        skip boundary is 30 seconds.
        """

        active = self._active
        if active is None:
            return None
        if position_ms is not None:
            active.max_progress_ms = max(active.max_progress_ms, position_ms)
        self._active = None
        return self._end(active, now, end_reason)

    # ----------------------------------------------------------------- helpers

    def _advance_active(
        self,
        *,
        player: PlayerObservation,
        now: datetime,
    ) -> EndedSession | None:
        active = self._active
        if active is None:
            return None

        if not player.reachable or player.device_available is False:
            if active.unreachable_since is None:
                active.unreachable_since = now
            elif now - active.unreachable_since >= timedelta(seconds=self._params.lost_grace_sec):
                return self._end(active, now, "session_lost")
            return None

        active.unreachable_since = None

        if player.track_id is not None and player.track_id != active.track_id:
            return self._end(active, now, self._reason_for_track_change(active, player))

        if player.track_id is None:
            # The player is reachable but has nothing loaded. Treat it like a
            # stop rather than a skip, and prefer "completed" when the track had
            # effectively finished.
            return self._handle_not_playing(active, now)

        if player.progress_ms is not None:
            active.max_progress_ms = max(active.max_progress_ms, player.progress_ms)
        if player.duration_ms is not None:
            active.track_duration_ms = player.duration_ms

        if player.is_playing:
            active.not_playing_since = None
            return None

        return self._handle_not_playing(active, now)

    def _handle_not_playing(
        self,
        active: ActiveSession,
        now: datetime,
    ) -> EndedSession | None:
        if self._near_completion(active):
            return self._end(active, now, "completed")

        if active.not_playing_since is None:
            active.not_playing_since = now
            return None
        if now - active.not_playing_since >= timedelta(seconds=self._params.pause_grace_sec):
            return self._end(active, now, "pause_timeout")
        return None

    def _reason_for_track_change(
        self,
        active: ActiveSession,
        player: PlayerObservation,
    ) -> str:
        if self._near_completion(active):
            return "completed"
        if self._pending_system_track is not None and player.track_id == self._pending_system_track:
            return "replaced"
        return "user_skip"

    def _near_completion(self, active: ActiveSession) -> bool:
        duration = active.track_duration_ms
        if duration is None or duration <= 0:
            return False
        return duration - active.max_progress_ms <= self._params.completion_grace_ms

    def _end(
        self,
        active: ActiveSession,
        now: datetime,
        end_reason: str,
    ) -> EndedSession:
        played_ms = active.max_progress_ms
        duration = active.track_duration_ms
        completion_ratio = min(1.0, played_ms / duration) if duration and duration > 0 else None
        return EndedSession(
            session=active,
            ended_at=now,
            end_reason=end_reason,
            played_ms=played_ms,
            skip_at_ms=played_ms if end_reason == "user_skip" else None,
            completion_ratio=completion_ratio,
        )

    def _maybe_start(
        self,
        *,
        player: PlayerObservation,
        now: datetime,
        recommendation: RecommendationRef | None,
    ) -> ActiveSession | None:
        if self._active is not None:
            return None
        if not player.reachable or not player.is_playing or not player.track_id:
            return None
        if recommendation is None:
            return None
        if not recommendation.is_recommended and not self._observe_unrecommended:
            # Storing biometric traces against personal listening that can never
            # be scored is collection without purpose.
            return None

        # Never attribute a session's own track as its predecessor.
        prev_track_id = (
            self._last_seen_track_id if self._last_seen_track_id != player.track_id else None
        )

        is_system = (
            self._pending_system_track is not None and player.track_id == self._pending_system_track
        )
        if is_system:
            self._pending_system_track = None
            start_reason = "switch" if prev_track_id else "autoplay"
        else:
            start_reason = "manual_play"

        started = ActiveSession(
            play_session_id=self._new_id(),
            track_id=player.track_id,
            context_id=recommendation.context_id,
            driver_id=recommendation.driver_id,
            is_recommended=recommendation.is_recommended,
            started_at=now,
            start_reason=start_reason,
            recommendation_id=recommendation.recommendation_id,
            target_effect=recommendation.target_effect,
            prev_track_id=prev_track_id,
            track_duration_ms=player.duration_ms,
            max_progress_ms=player.progress_ms or 0,
            intervention_id=recommendation.intervention_id,
            attempt_no=recommendation.attempt_no,
        )
        self._active = started
        return started
