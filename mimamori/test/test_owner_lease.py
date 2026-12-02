"""Owner lease tests (Phase B / B1).

The property worth the most here is negative: a standby instance must not run
``close_stale_running_sessions``. That call is an unconditional
``WHERE state = 'running'``, so a second instance doing it would discard the
real owner's in-flight playback session without raising anything.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.infra.owner_lease import (
    LeaseConfig,
    OwnerLease,
    build_owner_id,
    get_owner_lease,
    set_owner_lease,
)
from app.infra.settings import Settings
from app.services.loop_runtime import LoopRuntime


T0 = datetime(2026, 9, 2, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self, start: datetime = T0) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


class FakeLeaseRepo:
    """One shared row, so two OwnerLease instances really contend."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.owner_id: str | None = None
        self.expires_at: datetime | None = None
        self.acquire_error: Exception | None = None
        self.renew_error: Exception | None = None
        self.released: list[str] = []

    async def acquire(self, *, name: str, owner_id: str, ttl_sec: float) -> bool:
        if self.acquire_error is not None:
            raise self.acquire_error
        now = self.clock()
        held_by_other = (
            self.owner_id is not None
            and self.owner_id != owner_id
            and self.expires_at is not None
            and self.expires_at > now
        )
        if held_by_other:
            return False
        self.owner_id = owner_id
        self.expires_at = now + timedelta(seconds=ttl_sec)
        return True

    async def renew(self, *, name: str, owner_id: str, ttl_sec: float) -> bool:
        if self.renew_error is not None:
            raise self.renew_error
        if self.owner_id != owner_id:
            return False
        self.expires_at = self.clock() + timedelta(seconds=ttl_sec)
        return True

    async def release(self, *, name: str, owner_id: str) -> None:
        self.released.append(owner_id)
        if self.owner_id == owner_id:
            self.owner_id = None
            self.expires_at = None


def lease(
    repo: FakeLeaseRepo,
    clock: Clock,
    *,
    owner_id: str,
    ttl_sec: float = 60.0,
) -> OwnerLease:
    return OwnerLease(
        repository=repo,  # type: ignore[arg-type]
        config=LeaseConfig(ttl_sec=ttl_sec, heartbeat_sec=10.0),
        owner_id=owner_id,
        clock=clock,
    )


class Recorder:
    def __init__(self) -> None:
        self.events: list[str] = []

    async def acquired(self) -> None:
        self.events.append("start")

    async def lost(self) -> None:
        self.events.append("stop")


# --------------------------------------------------------------------------
# Owner identity
# --------------------------------------------------------------------------


def test_owner_ids_are_unique_per_process_start() -> None:
    """A crashed process whose pid is reused must not look like the same owner
    and inherit a lease it never acquired."""

    assert build_owner_id() != build_owner_id()


# --------------------------------------------------------------------------
# Contention
# --------------------------------------------------------------------------


class TestContention:
    @pytest.mark.asyncio
    async def test_the_first_instance_wins_and_starts_the_loops(self) -> None:
        clock = Clock()
        repo = FakeLeaseRepo(clock)
        first = Recorder()
        one = lease(repo, clock, owner_id="one")

        await one.start(on_acquired=first.acquired, on_lost=first.lost)
        try:
            assert one.held is True
            assert first.events == ["start"]
        finally:
            await one.stop()

    @pytest.mark.asyncio
    async def test_the_second_instance_stays_standby(self) -> None:
        clock = Clock()
        repo = FakeLeaseRepo(clock)
        one, two = Recorder(), Recorder()
        first = lease(repo, clock, owner_id="one")
        second = lease(repo, clock, owner_id="two")

        await first.start(on_acquired=one.acquired, on_lost=one.lost)
        await second.start(on_acquired=two.acquired, on_lost=two.lost)
        try:
            assert first.held is True
            assert second.held is False
            # The critical assertion: standby never ran its start callback, so
            # close_stale_running_sessions never ran there.
            assert two.events == []
        finally:
            await first.stop()
            await second.stop()

    @pytest.mark.asyncio
    async def test_a_standby_promotes_itself_once_the_lease_frees_up(self) -> None:
        clock = Clock()
        repo = FakeLeaseRepo(clock)
        one, two = Recorder(), Recorder()
        first = lease(repo, clock, owner_id="one")
        second = lease(repo, clock, owner_id="two")

        await first.start(on_acquired=one.acquired, on_lost=one.lost)
        await second.start(on_acquired=two.acquired, on_lost=two.lost)
        try:
            await first.stop()
            # Standby retries on its own schedule; drive one tick directly
            # rather than waiting out a real heartbeat.
            await second._try_acquire()

            assert second.held is True
            assert two.events == ["start"]
        finally:
            await second.stop()

    @pytest.mark.asyncio
    async def test_an_expired_lease_can_be_taken_over(self) -> None:
        clock = Clock()
        repo = FakeLeaseRepo(clock)
        dead = lease(repo, clock, owner_id="dead")
        await dead._try_acquire()
        assert dead.held is True

        clock.advance(61)
        taker = Recorder()
        successor = lease(repo, clock, owner_id="successor")
        await successor.start(on_acquired=taker.acquired, on_lost=taker.lost)
        try:
            assert successor.held is True
            assert taker.events == ["start"]
        finally:
            await successor.stop()

    @pytest.mark.asyncio
    async def test_reacquiring_our_own_lease_does_not_restart_the_loops(self) -> None:
        clock = Clock()
        repo = FakeLeaseRepo(clock)
        recorder = Recorder()
        held = lease(repo, clock, owner_id="one")

        await held.start(on_acquired=recorder.acquired, on_lost=recorder.lost)
        try:
            await held._renew()
            await held._renew()
            assert recorder.events == ["start"]
        finally:
            await held.stop()


# --------------------------------------------------------------------------
# Losing the lease
# --------------------------------------------------------------------------


class TestLoss:
    @pytest.mark.asyncio
    async def test_a_takeover_stops_the_local_loops_immediately(self) -> None:
        """The row saying someone else owns it is unambiguous; there is nothing
        to wait out."""

        clock = Clock()
        repo = FakeLeaseRepo(clock)
        recorder = Recorder()
        held = lease(repo, clock, owner_id="one")
        await held.start(on_acquired=recorder.acquired, on_lost=recorder.lost)

        try:
            repo.owner_id = "someone_else"
            await held._renew()

            assert held.held is False
            assert recorder.events == ["start", "stop"]
        finally:
            await held.stop()

    @pytest.mark.asyncio
    async def test_one_failed_renewal_is_absorbed(self) -> None:
        """Renewals run several times per TTL, so a blip must not flap the
        lease."""

        clock = Clock()
        repo = FakeLeaseRepo(clock)
        recorder = Recorder()
        held = lease(repo, clock, owner_id="one")
        await held.start(on_acquired=recorder.acquired, on_lost=recorder.lost)

        try:
            repo.renew_error = RuntimeError("connection reset")
            clock.advance(10)
            await held._renew()

            assert held.held is True
            assert recorder.events == ["start"]
        finally:
            await held.stop()

    @pytest.mark.asyncio
    async def test_failing_to_renew_for_a_whole_ttl_gives_up_ownership(self) -> None:
        """Past the TTL another instance may already have taken over, so
        continuing would create the two-owner state the lease prevents."""

        clock = Clock()
        repo = FakeLeaseRepo(clock)
        recorder = Recorder()
        held = lease(repo, clock, owner_id="one")
        await held.start(on_acquired=recorder.acquired, on_lost=recorder.lost)

        try:
            repo.renew_error = RuntimeError("database unreachable")
            for _ in range(6):
                clock.advance(10)
                await held._renew()

            assert held.held is False
            assert recorder.events == ["start", "stop"]
        finally:
            await held.stop()

    @pytest.mark.asyncio
    async def test_an_unreachable_database_at_boot_leaves_us_standby(self) -> None:
        """Never read a failed query as "the lease is free"."""

        clock = Clock()
        repo = FakeLeaseRepo(clock)
        repo.acquire_error = RuntimeError("database unreachable")
        recorder = Recorder()
        standby = lease(repo, clock, owner_id="one")

        await standby.start(on_acquired=recorder.acquired, on_lost=recorder.lost)
        try:
            assert standby.held is False
            assert recorder.events == []
        finally:
            await standby.stop()

    @pytest.mark.asyncio
    async def test_stopping_releases_the_lease(self) -> None:
        clock = Clock()
        repo = FakeLeaseRepo(clock)
        recorder = Recorder()
        held = lease(repo, clock, owner_id="one")
        await held.start(on_acquired=recorder.acquired, on_lost=recorder.lost)

        await held.stop()

        assert repo.released == ["one"]
        assert repo.owner_id is None

    @pytest.mark.asyncio
    async def test_a_standby_releases_nothing_on_shutdown(self) -> None:
        """It never owned the lease; deleting the row would evict the real
        owner."""

        clock = Clock()
        repo = FakeLeaseRepo(clock)
        first = lease(repo, clock, owner_id="one")
        second = lease(repo, clock, owner_id="two")
        await first.start(on_acquired=Recorder().acquired, on_lost=Recorder().lost)
        await second.start(on_acquired=Recorder().acquired, on_lost=Recorder().lost)

        try:
            await second.stop()
            assert repo.released == []
            assert repo.owner_id == "one"
        finally:
            await first.stop()


# --------------------------------------------------------------------------
# The runtime the lease drives
# --------------------------------------------------------------------------


class TestLoopRuntime:
    @pytest.mark.asyncio
    async def test_stop_before_start_is_harmless(self) -> None:
        runtime = LoopRuntime(Settings(_env_file=None))  # type: ignore[call-arg]
        await runtime.stop()
        assert runtime.running is False

    @pytest.mark.asyncio
    async def test_start_is_idempotent(self, monkeypatch: Any) -> None:
        starts: list[int] = []

        class FakeService:
            async def start(self) -> None:
                starts.append(1)

            async def stop(self) -> None:
                return None

            def status(self) -> dict[str, Any]:
                return {}

        import app.services.loop_runtime as module

        monkeypatch.setattr(module, "build_default_service", lambda *a, **k: FakeService())
        runtime = LoopRuntime(Settings(_env_file=None))  # type: ignore[call-arg]

        await runtime.start()
        await runtime.start()

        assert starts == [1]
        await runtime.stop()

    @pytest.mark.asyncio
    async def test_a_failed_start_clears_the_process_wide_handles(
        self, monkeypatch: Any
    ) -> None:
        """A half-started service left in the global handle would be used by
        the endpoints as if it were live."""

        class ExplodingService:
            async def start(self) -> None:
                raise RuntimeError("no database")

            async def stop(self) -> None:
                return None

        import app.services.loop_runtime as module
        from app.services.playback_observation.service import get_observation_service

        monkeypatch.setattr(
            module, "build_default_service", lambda *a, **k: ExplodingService()
        )
        runtime = LoopRuntime(Settings(_env_file=None))  # type: ignore[call-arg]

        await runtime.start()

        assert runtime.running is False
        assert get_observation_service() is None


# --------------------------------------------------------------------------
# Process-wide handle
# --------------------------------------------------------------------------


def test_the_lease_handle_round_trips() -> None:
    assert get_owner_lease() is None
    marker = OwnerLease(repository=object(), owner_id="x")  # type: ignore[arg-type]
    set_owner_lease(marker)
    try:
        assert get_owner_lease() is marker
    finally:
        set_owner_lease(None)
    assert get_owner_lease() is None


@pytest.mark.asyncio
async def test_the_heartbeat_task_shuts_down_cleanly() -> None:
    clock = Clock()
    repo = FakeLeaseRepo(clock)
    held = lease(repo, clock, owner_id="one")
    recorder = Recorder()

    await held.start(on_acquired=recorder.acquired, on_lost=recorder.lost)
    await asyncio.sleep(0)
    await held.stop()

    assert held.held is False


# --------------------------------------------------------------------------
# Configuration guards
# --------------------------------------------------------------------------


class TestLeaseSettings:
    def test_defaults_leave_room_for_several_heartbeats(self) -> None:
        settings = Settings(_env_file=None)  # type: ignore[call-arg]
        assert settings.loop_owner_lease_ttl_sec == 60.0
        assert settings.loop_owner_lease_heartbeat_sec == 10.0

    def test_a_ttl_too_close_to_the_heartbeat_is_rejected(self) -> None:
        """One slow database round trip would otherwise look like a dead owner
        and start the lease flapping between instances."""

        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="at least 3x"):
            Settings(  # type: ignore[call-arg]
                _env_file=None,
                loop_owner_lease_ttl_sec=20.0,
                loop_owner_lease_heartbeat_sec=10.0,
            )

    def test_exactly_three_heartbeats_is_accepted(self) -> None:
        settings = Settings(  # type: ignore[call-arg]
            _env_file=None,
            loop_owner_lease_ttl_sec=30.0,
            loop_owner_lease_heartbeat_sec=10.0,
        )
        assert settings.loop_owner_lease_ttl_sec == 30.0

    def test_a_zero_heartbeat_is_rejected(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="loop_owner_lease_heartbeat_sec"):
            Settings(_env_file=None, loop_owner_lease_heartbeat_sec=0.0)  # type: ignore[call-arg]
