from __future__ import annotations

from datetime import UTC, datetime, timedelta
from itertools import count
from uuid import UUID

import pytest

from app.services.playback_observation.session_state import (
    PlaybackSessionTracker,
    PlayerObservation,
    RecommendationRef,
    TrackerParams,
)


T0 = datetime(2026, 8, 3, 12, 0, 0, tzinfo=UTC)
TRACK_A = "spotify:track:aaa"
TRACK_B = "spotify:track:bbb"
DURATION = 180_000


def _ids() -> object:
    counter = count(1)

    def factory() -> UUID:
        return UUID(int=next(counter))

    return factory


def _tracker(**overrides: object) -> PlaybackSessionTracker:
    params = TrackerParams(
        pause_grace_sec=overrides.pop("pause_grace_sec", 20.0),  # type: ignore[arg-type]
        lost_grace_sec=overrides.pop("lost_grace_sec", 30.0),  # type: ignore[arg-type]
        completion_grace_ms=overrides.pop("completion_grace_ms", 3000),  # type: ignore[arg-type]
    )
    return PlaybackSessionTracker(
        params=params,
        session_id_factory=_ids(),  # type: ignore[arg-type]
        observe_unrecommended=bool(overrides.pop("observe_unrecommended", False)),
    )


def _rec(*, is_recommended: bool = True) -> RecommendationRef:
    return RecommendationRef(
        context_id="ctx-1",
        driver_id="driver_001",
        is_recommended=is_recommended,
        recommendation_id="rec-ctx-1",
        target_effect="calm_down",
    )


def _playing(
    track_id: str = TRACK_A,
    progress_ms: int = 0,
    duration_ms: int | None = DURATION,
) -> PlayerObservation:
    return PlayerObservation(
        reachable=True,
        is_playing=True,
        track_id=track_id,
        progress_ms=progress_ms,
        duration_ms=duration_ms,
    )


def _paused(track_id: str = TRACK_A, progress_ms: int = 0) -> PlayerObservation:
    return PlayerObservation(
        reachable=True,
        is_playing=False,
        track_id=track_id,
        progress_ms=progress_ms,
        duration_ms=DURATION,
    )


UNREACHABLE = PlayerObservation(reachable=False)
IDLE = PlayerObservation(reachable=True, is_playing=False)
NO_ACTIVE_DEVICE = PlayerObservation(
    reachable=True,
    is_playing=False,
    device_available=False,
)


# --------------------------------------------------------------------------
# Starting
# --------------------------------------------------------------------------


def test_playback_of_a_recommended_track_opens_a_session() -> None:
    tracker = _tracker()

    decision = tracker.observe(player=_playing(), now=T0, recommendation=_rec())

    assert decision.started is not None
    assert decision.active is decision.started
    assert decision.started.track_id == TRACK_A
    assert decision.started.context_id == "ctx-1"
    assert decision.started.driver_id == "driver_001"
    assert decision.started.target_effect == "calm_down"
    assert decision.started.is_recommended is True
    assert decision.started.start_reason == "manual_play"


def test_unrecommended_playback_is_not_observed_by_default() -> None:
    """Recording biometrics against playbacks that can never be scored has no
    purpose, so the default is to leave them alone."""

    tracker = _tracker()

    decision = tracker.observe(player=_playing(), now=T0, recommendation=_rec(is_recommended=False))

    assert decision.started is None
    assert decision.active is None


def test_unrecommended_playback_can_be_observed_when_enabled() -> None:
    tracker = _tracker(observe_unrecommended=True)

    decision = tracker.observe(player=_playing(), now=T0, recommendation=_rec(is_recommended=False))

    assert decision.started is not None
    assert decision.started.is_recommended is False


def test_no_session_starts_without_a_recommendation_lookup() -> None:
    tracker = _tracker()

    decision = tracker.observe(player=_playing(), now=T0, recommendation=None)

    assert decision.started is None


def test_no_session_starts_while_paused_or_unreachable() -> None:
    tracker = _tracker()

    assert tracker.observe(player=_paused(), now=T0, recommendation=_rec()).started is None
    assert tracker.observe(player=UNREACHABLE, now=T0, recommendation=_rec()).started is None


def test_system_initiated_playback_is_labelled_autoplay() -> None:
    tracker = _tracker()
    tracker.note_system_playback(TRACK_A)

    decision = tracker.observe(player=_playing(), now=T0, recommendation=_rec())

    assert decision.started is not None
    assert decision.started.start_reason == "autoplay"


def test_the_first_session_has_no_previous_track() -> None:
    """prev_track_id must never point at the session's own track."""

    tracker = _tracker()

    decision = tracker.observe(player=_playing(), now=T0, recommendation=_rec())

    assert decision.started is not None
    assert decision.started.prev_track_id is None


def test_previous_track_can_come_from_unobserved_playback() -> None:
    """A track playing before the observed one is still the carry-over source,
    even when it never opened a session of its own."""

    tracker = _tracker()
    tracker.observe(
        player=_playing(TRACK_B),
        now=T0,
        recommendation=_rec(is_recommended=False),
    )

    decision = tracker.observe(
        player=_playing(TRACK_A),
        now=T0 + timedelta(seconds=5),
        recommendation=_rec(),
    )

    assert decision.started is not None
    assert decision.started.prev_track_id == TRACK_B


def test_session_records_the_previous_track_for_carry_over_control() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(TRACK_A, progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(TRACK_A, progress_ms=40_000),
        now=T0 + timedelta(seconds=40),
        recommendation=None,
    )

    decision = tracker.observe(
        player=_playing(TRACK_B, progress_ms=0),
        now=T0 + timedelta(seconds=45),
        recommendation=_rec(),
    )

    assert decision.started is not None
    assert decision.started.prev_track_id == TRACK_A


# --------------------------------------------------------------------------
# Continuing
# --------------------------------------------------------------------------


def test_same_track_keeps_the_session_and_tracks_progress() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())

    decision = tracker.observe(
        player=_playing(progress_ms=45_000),
        now=T0 + timedelta(seconds=45),
        recommendation=None,
    )

    assert decision.ended is None
    assert decision.started is None
    assert decision.active is not None
    assert decision.active.max_progress_ms == 45_000


def test_progress_high_water_mark_survives_a_backwards_report() -> None:
    """A seek backwards must not shrink how much was actually heard."""

    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(progress_ms=90_000),
        now=T0 + timedelta(seconds=90),
        recommendation=None,
    )

    decision = tracker.observe(
        player=_playing(progress_ms=10_000),
        now=T0 + timedelta(seconds=95),
        recommendation=None,
    )

    assert decision.active is not None
    assert decision.active.max_progress_ms == 90_000


def test_a_brief_pause_does_not_end_the_session() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())

    decision = tracker.observe(
        player=_paused(progress_ms=30_000),
        now=T0 + timedelta(seconds=30),
        recommendation=None,
    )

    assert decision.ended is None
    assert decision.active is not None


def test_resuming_clears_the_pause_timer() -> None:
    tracker = _tracker(pause_grace_sec=20.0)
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_paused(progress_ms=10_000),
        now=T0 + timedelta(seconds=10),
        recommendation=None,
    )
    tracker.observe(
        player=_playing(progress_ms=12_000),
        now=T0 + timedelta(seconds=12),
        recommendation=None,
    )

    # Well past the original pause grace, but the pause was interrupted.
    decision = tracker.observe(
        player=_playing(progress_ms=60_000),
        now=T0 + timedelta(seconds=60),
        recommendation=None,
    )

    assert decision.ended is None


def test_a_short_unreachable_blip_does_not_end_the_session() -> None:
    tracker = _tracker(lost_grace_sec=30.0)
    tracker.observe(player=_playing(), now=T0, recommendation=_rec())

    decision = tracker.observe(
        player=UNREACHABLE, now=T0 + timedelta(seconds=10), recommendation=None
    )

    assert decision.ended is None
    # Sampling continues: the driver may well still be listening.
    assert decision.active is not None


def test_recovering_from_unreachable_clears_the_timer() -> None:
    tracker = _tracker(lost_grace_sec=30.0)
    tracker.observe(player=_playing(), now=T0, recommendation=_rec())
    tracker.observe(player=UNREACHABLE, now=T0 + timedelta(seconds=10), recommendation=None)
    tracker.observe(
        player=_playing(progress_ms=20_000),
        now=T0 + timedelta(seconds=20),
        recommendation=None,
    )

    decision = tracker.observe(
        player=UNREACHABLE, now=T0 + timedelta(seconds=45), recommendation=None
    )

    assert decision.ended is None


# --------------------------------------------------------------------------
# Ending
# --------------------------------------------------------------------------


def test_track_change_early_is_a_user_skip() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(progress_ms=12_000),
        now=T0 + timedelta(seconds=12),
        recommendation=None,
    )

    decision = tracker.observe(
        player=_playing(TRACK_B, progress_ms=0),
        now=T0 + timedelta(seconds=15),
        recommendation=None,
    )

    assert decision.ended is not None
    assert decision.ended.end_reason == "user_skip"
    assert decision.ended.skip_at_ms == 12_000
    assert decision.ended.played_ms == 12_000
    assert decision.ended.completion_ratio == pytest.approx(12_000 / DURATION)


def test_track_change_near_the_end_is_completion_not_a_skip() -> None:
    tracker = _tracker(completion_grace_ms=3000)
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(progress_ms=DURATION - 1000),
        now=T0 + timedelta(seconds=179),
        recommendation=None,
    )

    decision = tracker.observe(
        player=_playing(TRACK_B, progress_ms=0),
        now=T0 + timedelta(seconds=181),
        recommendation=None,
    )

    assert decision.ended is not None
    assert decision.ended.end_reason == "completed"
    assert decision.ended.skip_at_ms is None


def test_natural_queue_transition_allows_for_polling_and_crossfade() -> None:
    tracker = _tracker(completion_grace_ms=10_000)
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(progress_ms=DURATION - 8000),
        now=T0 + timedelta(seconds=172),
        recommendation=None,
    )

    decision = tracker.observe(
        player=_playing(TRACK_B, progress_ms=0),
        now=T0 + timedelta(seconds=180),
        recommendation=None,
    )

    assert decision.ended is not None
    assert decision.ended.end_reason == "completed"
    assert decision.ended.skip_at_ms is None


def test_a_system_switch_is_replaced_not_a_user_skip() -> None:
    """The backend caused this change, so the outgoing track is not to blame."""

    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(progress_ms=10_000),
        now=T0 + timedelta(seconds=10),
        recommendation=None,
    )
    tracker.note_system_playback(TRACK_B)

    decision = tracker.observe(
        player=_playing(TRACK_B, progress_ms=0),
        now=T0 + timedelta(seconds=12),
        recommendation=_rec(),
    )

    assert decision.ended is not None
    assert decision.ended.end_reason == "replaced"
    assert decision.ended.skip_at_ms is None
    assert decision.started is not None
    assert decision.started.start_reason == "switch"


def test_a_system_marker_for_another_track_does_not_excuse_a_skip() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(progress_ms=10_000),
        now=T0 + timedelta(seconds=10),
        recommendation=None,
    )
    tracker.note_system_playback("spotify:track:zzz")

    decision = tracker.observe(
        player=_playing(TRACK_B, progress_ms=0),
        now=T0 + timedelta(seconds=12),
        recommendation=None,
    )

    assert decision.ended is not None
    assert decision.ended.end_reason == "user_skip"


def test_a_long_pause_ends_the_session_as_pause_timeout() -> None:
    tracker = _tracker(pause_grace_sec=20.0)
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_paused(progress_ms=10_000),
        now=T0 + timedelta(seconds=10),
        recommendation=None,
    )

    decision = tracker.observe(
        player=_paused(progress_ms=10_000),
        now=T0 + timedelta(seconds=35),
        recommendation=None,
    )

    assert decision.ended is not None
    assert decision.ended.end_reason == "pause_timeout"
    # Not a skip, so nothing to penalise.
    assert decision.ended.skip_at_ms is None


def test_stopping_at_the_end_of_a_track_is_completion() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(progress_ms=DURATION - 500),
        now=T0 + timedelta(seconds=179),
        recommendation=None,
    )

    decision = tracker.observe(player=IDLE, now=T0 + timedelta(seconds=182), recommendation=None)

    assert decision.ended is not None
    assert decision.ended.end_reason == "completed"
    assert decision.ended.completion_ratio == pytest.approx(1.0, abs=0.01)


def test_a_prolonged_unreachable_player_ends_the_session_as_lost() -> None:
    tracker = _tracker(lost_grace_sec=30.0)
    tracker.observe(player=_playing(), now=T0, recommendation=_rec())
    tracker.observe(player=UNREACHABLE, now=T0 + timedelta(seconds=5), recommendation=None)

    decision = tracker.observe(
        player=UNREACHABLE, now=T0 + timedelta(seconds=40), recommendation=None
    )

    assert decision.ended is not None
    assert decision.ended.end_reason == "session_lost"
    assert decision.ended.skip_at_ms is None


def test_a_prolonged_absence_of_an_active_device_ends_the_session_as_lost() -> None:
    tracker = _tracker(lost_grace_sec=30.0, pause_grace_sec=20.0)
    tracker.observe(player=_playing(), now=T0, recommendation=_rec())
    tracker.observe(
        player=NO_ACTIVE_DEVICE,
        now=T0 + timedelta(seconds=5),
        recommendation=None,
    )

    # This is past the shorter pause grace but not yet the lost grace. A 204
    # must not be mislabeled as pause_timeout.
    waiting = tracker.observe(
        player=NO_ACTIVE_DEVICE,
        now=T0 + timedelta(seconds=26),
        recommendation=None,
    )
    assert waiting.ended is None

    decision = tracker.observe(
        player=NO_ACTIVE_DEVICE,
        now=T0 + timedelta(seconds=40),
        recommendation=None,
    )

    assert decision.ended is not None
    assert decision.ended.end_reason == "session_lost"
    assert decision.ended.skip_at_ms is None


def test_completion_ratio_is_none_without_a_known_duration() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(duration_ms=None), now=T0, recommendation=_rec())

    decision = tracker.observe(
        player=PlayerObservation(reachable=True, is_playing=True, track_id=TRACK_B, progress_ms=0),
        now=T0 + timedelta(seconds=10),
        recommendation=None,
    )

    assert decision.ended is not None
    assert decision.ended.end_reason == "user_skip"
    assert decision.ended.completion_ratio is None


def test_completion_ratio_is_capped_at_one() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(progress_ms=DURATION + 5000),
        now=T0 + timedelta(seconds=185),
        recommendation=None,
    )

    decision = tracker.observe(player=IDLE, now=T0 + timedelta(seconds=190), recommendation=None)

    assert decision.ended is not None
    assert decision.ended.completion_ratio == 1.0


def test_a_new_recommended_track_starts_in_the_same_tick_it_ends_the_old_one() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(progress_ms=10_000),
        now=T0 + timedelta(seconds=10),
        recommendation=None,
    )

    decision = tracker.observe(
        player=_playing(TRACK_B, progress_ms=0),
        now=T0 + timedelta(seconds=12),
        recommendation=_rec(),
    )

    assert decision.ended is not None
    assert decision.started is not None
    # This tick's Fusion sample belongs to the new session.
    assert decision.active is decision.started
    assert decision.ended.session.play_session_id != decision.started.play_session_id


# --------------------------------------------------------------------------
# force_end
# --------------------------------------------------------------------------


def test_force_end_closes_the_active_session() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())

    ended = tracker.force_end(
        now=T0 + timedelta(seconds=8), end_reason="user_skip", position_ms=8_000
    )

    assert ended is not None
    assert ended.end_reason == "user_skip"
    # The precise client-reported position beats the last polled value.
    assert ended.skip_at_ms == 8_000
    assert tracker.active is None


def test_force_end_never_lowers_the_progress_high_water_mark() -> None:
    tracker = _tracker()
    tracker.observe(player=_playing(progress_ms=0), now=T0, recommendation=_rec())
    tracker.observe(
        player=_playing(progress_ms=50_000),
        now=T0 + timedelta(seconds=50),
        recommendation=None,
    )

    ended = tracker.force_end(
        now=T0 + timedelta(seconds=51), end_reason="user_skip", position_ms=100
    )

    assert ended is not None
    assert ended.skip_at_ms == 50_000


def test_force_end_without_an_active_session_returns_none() -> None:
    assert _tracker().force_end(now=T0, end_reason="user_skip") is None
