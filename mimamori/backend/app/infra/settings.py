from functools import lru_cache
from typing import Annotated

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.infra.settings_meta import Ui


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: Annotated[str, Ui("base", tier="internal")] = "EOS Music PoC API"
    app_env: Annotated[str, Ui("base")] = "local"
    api_prefix: Annotated[str, Ui("base", tier="connection")] = "/poc/music"

    database_url: Annotated[str, Ui("base", tier="connection")] = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/eos_music"
    )
    redis_url: Annotated[str, Ui("base", tier="connection")] = "redis://localhost:6379/0"

    llm_base_url: Annotated[str | None, Ui("recommender", tier="connection")] = None
    spotify_base_url: Annotated[str, Ui("spotify", tier="connection")] = (
        "https://api.spotify.com/v1"
    )
    spotify_accounts_base_url: Annotated[str, Ui("spotify", tier="connection")] = (
        "https://accounts.spotify.com"
    )
    spotify_token: Annotated[str | None, Ui("spotify", tier="secret")] = None
    spotify_client_id: Annotated[str | None, Ui("spotify", tier="connection")] = None
    spotify_client_secret: Annotated[str | None, Ui("spotify", tier="secret")] = None
    spotify_default_driver_id: Annotated[str, Ui("spotify", tier="switch")] = "driver_001"
    spotify_scope: Annotated[str, Ui("spotify")] = (
        "streaming user-read-email user-read-private user-read-playback-state user-modify-playback-state "
        "user-read-recently-played user-library-read playlist-read-private "
        "playlist-read-collaborative user-top-read"
    )

    recommender_store_mode: Annotated[str, Ui("recommender")] = "memory_db_fallback"
    recommender_base_url: Annotated[str, Ui("recommender", tier="connection")] = (
        "http://127.0.0.1:18090"
    )
    recommender_timeout_ms: Annotated[int, Ui("recommender", tier="connection")] = 3000

    auto_observation_enabled: Annotated[bool, Ui("recommender", tier="switch")] = False

    # Playback observation (self-improving reranker, Phase 1).
    # Default off: enabling this starts a background loop that polls
    # TAN_tension and Spotify, and stores subject biometric traces.
    playback_observation_enabled: Annotated[bool, Ui("run_mode", tier="switch", risk="caution")] = (
        False
    )
    observation_poll_interval_sec: Annotated[float, Ui("observation")] = 5.0
    # Ring buffer depth, so a baseline can be backfilled once playback starts.
    observation_pre_roll_sec: Annotated[float, Ui("observation")] = 60.0
    observation_baseline_window_sec: Annotated[float, Ui("observation")] = 30.0
    # The first minute is physiological lag plus the previous track's
    # carry-over, so the effect window starts after it.
    observation_effect_start_sec: Annotated[float, Ui("observation")] = 60.0
    observation_min_baseline_samples: Annotated[int, Ui("observation")] = 3
    observation_min_effect_samples: Annotated[int, Ui("observation")] = 3
    observation_min_coverage_ratio: Annotated[float, Ui("observation")] = 0.6
    observation_early_skip_sec: Annotated[float, Ui("observation")] = 30.0
    observation_late_skip_completion: Annotated[float, Ui("observation")] = 0.5
    observation_pause_grace_sec: Annotated[float, Ui("observation")] = 20.0
    observation_lost_grace_sec: Annotated[float, Ui("observation")] = 30.0
    # Spotify can crossfade before the nominal duration, and a 5-second poll
    # may last observe the outgoing track several seconds before that. Ten
    # seconds prevents a natural queue transition from becoming a user skip.
    observation_completion_grace_ms: Annotated[int, Ui("observation")] = 10_000
    observation_grade_threshold: Annotated[float, Ui("observation")] = 0.5
    # Target Fusion band per effect. refresh_up is not a monotonic direction,
    # so "improvement" is distance to this band, not a plain difference.
    observation_target_level_calm_down: Annotated[
        float, Ui("observation", tier="switch", pending_signoff=True)
    ] = 2.0
    observation_target_level_refresh_up: Annotated[
        float, Ui("observation", tier="switch", pending_signoff=True)
    ] = 3.0
    observation_tension_base_url: Annotated[str, Ui("observation", tier="connection")] = (
        "http://127.0.0.1:18081"
    )
    observation_tension_timeout_ms: Annotated[int, Ui("observation", tier="connection")] = 2000
    observation_tension_max_age_sec: Annotated[float, Ui("observation")] = 15.0
    # How far back a played track may match a recommendation snapshot.
    observation_recommendation_lookup_window_min: Annotated[int, Ui("observation")] = 120
    # Off by default: storing biometric traces against personal listening that
    # can never be scored would be collection without purpose.
    observation_include_unrecommended: Annotated[
        bool, Ui("observation", tier="switch", risk="high")
    ] = False
    observation_sample_retention_days: Annotated[int, Ui("observation")] = 90

    # Delivery of outcomes to TAN_recommender (Phase 2). Separate switch so
    # Phase 1 can collect locally without a recommender in the loop.
    observation_forward_enabled: Annotated[
        bool, Ui("run_mode", tier="switch", requires=("playback_observation_enabled",))
    ] = False
    observation_forward_interval_sec: Annotated[float, Ui("forward")] = 60.0
    observation_forward_batch_size: Annotated[int, Ui("forward")] = 20
    # After this many failed attempts a row is given up on, so one undeliverable
    # measurement cannot block the oldest-first queue behind it.
    observation_forward_max_attempts: Annotated[int, Ui("forward")] = 5

    # Continuous intervention loop (Phase A: shadow evaluation only).
    # Default off. Phase A never issues a playback command; it evaluates the
    # goal on a rolling window and records the action it *would* have taken.
    intervention_loop_enabled: Annotated[
        bool, Ui("run_mode", tier="switch", requires=("playback_observation_enabled",))
    ] = False
    # Phase B. With this off the loop still evaluates and records what it would
    # do, exactly as in Phase A; with it on those decisions become real
    # playback commands. Separate from the loop switch so shadow data can be
    # collected on the same build that will later act on it.
    intervention_execute_enabled: Annotated[
        bool, Ui("run_mode", tier="switch", risk="high", requires=("intervention_loop_enabled",))
    ] = False
    # First evaluation is late enough that its window sits entirely inside the
    # effect window. See the invariant below.
    intervention_evaluation_first_sec: Annotated[float, Ui("intervention")] = 90.0
    intervention_evaluation_interval_sec: Annotated[float, Ui("intervention")] = 30.0
    intervention_evaluation_window_sec: Annotated[float, Ui("intervention")] = 30.0
    intervention_target_hold_sec: Annotated[float, Ui("intervention")] = 30.0
    intervention_min_valid_samples: Annotated[int, Ui("intervention")] = 3
    intervention_min_coverage_ratio: Annotated[float, Ui("intervention")] = 0.6
    intervention_progress_threshold: Annotated[float, Ui("intervention")] = 0.5
    # Fusion is a 1..5 discrete level, so a 30s window holds ~6 samples and a
    # 0.5 threshold turns on a single sample flipping. Requiring the same
    # direction twice stops one noisy window from causing a switch.
    intervention_confirm_evaluations: Annotated[int, Ui("intervention")] = 2
    intervention_min_switch_interval_sec: Annotated[float, Ui("intervention")] = 60.0
    # Sensors that stay unreadable must not let a session idle away its whole
    # duration budget in `playing`.
    intervention_max_consecutive_unknown: Annotated[int, Ui("intervention")] = 4
    intervention_max_verify_rebounds: Annotated[int, Ui("intervention")] = 2
    intervention_suspend_max_sec: Annotated[float, Ui("intervention")] = 180.0
    intervention_max_attempts: Annotated[int, Ui("intervention")] = 3
    intervention_max_duration_sec: Annotated[float, Ui("intervention")] = 900.0
    # D8 takeover. Observing a user-picked track means storing biometric traces
    # against personal listening, which the default above deliberately refuses.
    # Must stay false until the privacy review clears it.
    intervention_observe_takeover: Annotated[
        bool, Ui("intervention", tier="switch", risk="high", locked="privacy_review")
    ] = False
    # Frozen onto each session so a mid-run config change cannot make one
    # session use two different rules.
    intervention_target_rule_version: Annotated[str, Ui("intervention", tier="switch")] = "band-v1"
    # Goal bands for the achievement predicate. Deliberately NOT the same as
    # observation_target_level_*: those are the single points that
    # scoring.oriented_gain uses, and the two answer different questions.
    # See the design document section 6.1.
    intervention_calm_down_low: Annotated[
        float, Ui("intervention", tier="switch", pending_signoff=True)
    ] = 1.0
    intervention_calm_down_high: Annotated[
        float, Ui("intervention", tier="switch", pending_signoff=True)
    ] = 2.0
    intervention_refresh_up_low: Annotated[
        float, Ui("intervention", tier="switch", pending_signoff=True)
    ] = 2.5
    intervention_refresh_up_high: Annotated[
        float, Ui("intervention", tier="switch", pending_signoff=True)
    ] = 3.5

    # Context-aware re-recommendation (Phase C). Off by default: with it off
    # the loop plays the queue fixed when the intervention opened, which is
    # exactly Phase B.
    intervention_rerecommend_enabled: Annotated[
        bool, Ui("run_mode", tier="switch", requires=("intervention_execute_enabled",))
    ] = False
    # The hard budget for the whole re-recommendation, from the decision to
    # switch to fresh candidates being on the queue. The evaluation that
    # justified the switch describes a 30 s window, so waiting minutes for a
    # better candidate would act on a reading that expired long ago -- past
    # this the loop stops waiting and plays the local queue instead. Phase C is
    # an enhancement and must not become a new single point of failure.
    intervention_rerecommend_timeout_ms: Annotated[int, Ui("intervention")] = 10_000
    # How many candidates a re-recommendation asks for. Already-played tracks
    # are excluded server-side, so this is a fresh batch, not a re-ranking of
    # the queue.
    intervention_rerecommend_limit: Annotated[int, Ui("intervention")] = 3

    # Single-owner lease for the observation and intervention loops (Phase B).
    # Only the holder starts the background loops, and only the holder runs
    # close_stale_running_sessions -- an unconditional WHERE state='running'
    # that a second instance would otherwise use to discard the first one's
    # in-flight session without raising anything.
    loop_owner_lease_ttl_sec: Annotated[float, Ui("runtime")] = 60.0
    loop_owner_lease_heartbeat_sec: Annotated[float, Ui("runtime")] = 10.0

    @model_validator(mode="after")
    def _check_intervention_invariants(self) -> "Settings":
        """Fail at startup rather than mis-evaluating at runtime.

        The first evaluation window must sit entirely inside the effect window.
        A window that reaches back before ``observation_effect_start_sec`` reads
        the previous track's carry-over as the current track's effect, and a
        switch made that early leaves too few samples for the outcome to be
        graded at all.
        """

        earliest_window_start = (
            self.intervention_evaluation_first_sec - self.intervention_evaluation_window_sec
        )
        if earliest_window_start < self.observation_effect_start_sec:
            raise ValueError(
                "intervention_evaluation_first_sec - intervention_evaluation_window_sec "
                f"({earliest_window_start}) must be >= observation_effect_start_sec "
                f"({self.observation_effect_start_sec})"
            )

        for low, high, name in (
            (self.intervention_calm_down_low, self.intervention_calm_down_high, "calm_down"),
            (self.intervention_refresh_up_low, self.intervention_refresh_up_high, "refresh_up"),
        ):
            if low > high:
                raise ValueError(f"intervention {name} band is inverted: {low} > {high}")

        positive_counts = {
            "intervention_min_valid_samples": self.intervention_min_valid_samples,
            "intervention_confirm_evaluations": self.intervention_confirm_evaluations,
            "intervention_max_consecutive_unknown": self.intervention_max_consecutive_unknown,
            "intervention_max_attempts": self.intervention_max_attempts,
        }
        for name, value in positive_counts.items():
            if value < 1:
                raise ValueError(f"{name} must be >= 1, got {value}")

        if self.intervention_max_verify_rebounds < 0:
            raise ValueError("intervention_max_verify_rebounds must be >= 0")

        positive_durations = {
            "intervention_evaluation_interval_sec": self.intervention_evaluation_interval_sec,
            "intervention_evaluation_window_sec": self.intervention_evaluation_window_sec,
            "intervention_max_duration_sec": self.intervention_max_duration_sec,
            "intervention_suspend_max_sec": self.intervention_suspend_max_sec,
        }
        for name, duration in positive_durations.items():
            if duration <= 0:
                raise ValueError(f"{name} must be > 0, got {duration}")

        if self.intervention_evaluation_first_sec > self.intervention_max_duration_sec:
            raise ValueError(
                "intervention_evaluation_first_sec exceeds intervention_max_duration_sec; "
                "no session could ever be evaluated"
            )

        if self.intervention_execute_enabled and not self.intervention_loop_enabled:
            raise ValueError(
                "intervention_execute_enabled requires intervention_loop_enabled; "
                "there is no loop to execute the decisions of"
            )

        if self.loop_owner_lease_heartbeat_sec <= 0:
            raise ValueError("loop_owner_lease_heartbeat_sec must be > 0")
        # Several heartbeats have to fit inside the TTL, or one slow database
        # round trip looks like a dead owner and the lease starts flapping.
        if self.loop_owner_lease_ttl_sec < 3 * self.loop_owner_lease_heartbeat_sec:
            raise ValueError(
                "loop_owner_lease_ttl_sec must be at least 3x "
                f"loop_owner_lease_heartbeat_sec, got {self.loop_owner_lease_ttl_sec} "
                f"vs {self.loop_owner_lease_heartbeat_sec}"
            )

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
