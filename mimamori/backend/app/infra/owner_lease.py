"""Single-owner lease for the observation and intervention loops (Phase B, B1).

Phase A relied on a convention -- "start one process, no ``--workers``". Phase B
sends real playback commands, so a second process means two of them steering one
driver's player. And the way that goes wrong first is silent:
``close_stale_running_sessions`` is an unconditional ``WHERE state = 'running'``,
so a second instance starting up discards the first one's in-flight session
while the first still holds it in memory. No exception, no warning, wrong data.

Three properties this is built around:

* **The database arbitrates, not the processes.** Acquisition is one statement
  whose ``ON CONFLICT ... WHERE`` clause only lets an expired lease change
  hands, so two simultaneous starts cannot both win.

* **Losing the lease stops the work.** A holder that cannot renew for a full TTL
  must assume someone else took over and shut its loops down. Without that,
  a network partition produces exactly the two-owner state the lease exists to
  prevent.

* **A standby keeps trying.** An instance that loses the race, or that starts
  while the database is still coming up, retries and promotes itself when the
  lease frees up. Failing permanently on a transient error at boot would turn a
  slow database into an outage.

A single failed renewal is *not* treated as loss. Renewals run every
``heartbeat_sec`` against a TTL several times longer, so a blip is absorbed and
only a sustained inability to reach the database gives up ownership.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import text

from app.infra.db import get_engine


logger = logging.getLogger(__name__)

DEFAULT_LEASE_NAME = "loop_owner"

Callback = Callable[[], Awaitable[None]]
ClockCallable = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def build_owner_id() -> str:
    """Unique per process start.

    The uuid suffix matters: a crashed process whose pid is reused must not
    look like the same owner and inherit a lease it never acquired.
    """

    return f"{socket.gethostname()}:{os.getpid()}:{uuid4().hex[:8]}"


@dataclass(frozen=True, slots=True)
class LeaseConfig:
    name: str = DEFAULT_LEASE_NAME
    ttl_sec: float = 60.0
    heartbeat_sec: float = 10.0


class OwnerLeaseRepository:
    """Lease storage. Unlike most repositories here, failures are reported.

    A read error that looked like "no lease" would hand ownership to a second
    process, which is the outcome this whole module exists to prevent.
    """

    async def acquire(
        self,
        *,
        name: str,
        owner_id: str,
        ttl_sec: float,
    ) -> bool:
        """Take the lease, or return False if a live owner holds it.

        The ``WHERE`` on the conflict branch is what makes this safe under a
        race: an unexpired lease held by someone else updates no row, so
        ``RETURNING`` yields nothing and only one caller can win.
        """

        sql = text(
            """
            INSERT INTO music_loop_owner_lease (
                lease_name, owner_id, acquired_at_utc, heartbeat_at_utc,
                expires_at_utc, hostname, pid
            )
            VALUES (
                :name, :owner_id, NOW(), NOW(),
                NOW() + make_interval(secs => :ttl_sec), :hostname, :pid
            )
            ON CONFLICT (lease_name) DO UPDATE
            SET owner_id = EXCLUDED.owner_id,
                acquired_at_utc = NOW(),
                heartbeat_at_utc = NOW(),
                expires_at_utc = EXCLUDED.expires_at_utc,
                hostname = EXCLUDED.hostname,
                pid = EXCLUDED.pid
            WHERE music_loop_owner_lease.expires_at_utc < NOW()
               OR music_loop_owner_lease.owner_id = EXCLUDED.owner_id
            RETURNING owner_id
            """
        )
        params: dict[str, Any] = {
            "name": name,
            "owner_id": owner_id,
            "ttl_sec": ttl_sec,
            "hostname": socket.gethostname(),
            "pid": os.getpid(),
        }
        async with get_engine().begin() as conn:
            row = (await conn.execute(sql, params)).first()
        return row is not None

    async def renew(self, *, name: str, owner_id: str, ttl_sec: float) -> bool:
        """Extend the lease. False means it is no longer ours."""

        sql = text(
            """
            UPDATE music_loop_owner_lease
            SET heartbeat_at_utc = NOW(),
                expires_at_utc = NOW() + make_interval(secs => :ttl_sec)
            WHERE lease_name = :name AND owner_id = :owner_id
            RETURNING owner_id
            """
        )
        async with get_engine().begin() as conn:
            row = (
                await conn.execute(
                    sql, {"name": name, "owner_id": owner_id, "ttl_sec": ttl_sec}
                )
            ).first()
        return row is not None

    async def release(self, *, name: str, owner_id: str) -> None:
        """Give the lease up on a clean shutdown.

        Best effort: if it fails the lease simply expires on its own, which is
        slower but not wrong.
        """

        sql = text(
            "DELETE FROM music_loop_owner_lease "
            "WHERE lease_name = :name AND owner_id = :owner_id"
        )
        try:
            async with get_engine().begin() as conn:
                await conn.execute(sql, {"name": name, "owner_id": owner_id})
        except Exception as exc:  # pragma: no cover - shutdown is best effort
            logger.warning("failed to release owner lease %s: %s", name, exc)


class OwnerLease:
    """Acquires, holds and gives up the loop ownership lease.

    One background task does both jobs: it retries acquisition while standby,
    and heartbeats while holding. ``on_acquired`` starts the loops and
    ``on_lost`` stops them, so the caller never has to reason about which state
    it is in.
    """

    def __init__(
        self,
        *,
        repository: OwnerLeaseRepository | None = None,
        config: LeaseConfig | None = None,
        owner_id: str | None = None,
        clock: ClockCallable | None = None,
    ) -> None:
        self._repo = repository or OwnerLeaseRepository()
        self._config = config or LeaseConfig()
        self._owner_id = owner_id or build_owner_id()
        self._clock = clock or utc_now
        self._held = False
        self._last_renewed_at: datetime | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._on_acquired: Callback | None = None
        self._on_lost: Callback | None = None
        self._renew_failures = 0

    @property
    def held(self) -> bool:
        return self._held

    async def start(self, *, on_acquired: Callback, on_lost: Callback) -> None:
        """Try once, then keep trying in the background.

        The first attempt is awaited so a normal single-instance start has its
        loops running before the application finishes booting, rather than a
        heartbeat later.
        """

        self._on_acquired = on_acquired
        self._on_lost = on_lost
        self._stop.clear()

        await self._try_acquire()
        if not self._held:
            logger.warning(
                "loop owner lease held elsewhere; this instance is standby "
                "(owner_id=%s). Background loops are not started and "
                "close_stale_running_sessions will not run here.",
                self._owner_id,
            )

        self._task = asyncio.create_task(self.run())

    async def run(self) -> None:
        while not self._stop.is_set():
            try:
                if self._held:
                    await self._renew()
                else:
                    await self._try_acquire()
            except Exception:  # pragma: no cover - the loop must survive
                logger.exception("owner lease tick failed")
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(
                    self._stop.wait(), timeout=self._config.heartbeat_sec
                )

    async def stop(self) -> None:
        self._stop.set()
        task, self._task = self._task, None
        if task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        if self._held:
            await self._repo.release(name=self._config.name, owner_id=self._owner_id)
            self._held = False

    # ------------------------------------------------------------------ internals

    async def _try_acquire(self) -> None:
        try:
            acquired = await self._repo.acquire(
                name=self._config.name,
                owner_id=self._owner_id,
                ttl_sec=self._config.ttl_sec,
            )
        except Exception as exc:
            # Never assume the lease is free because the database was
            # unreachable. Staying standby is the safe reading.
            logger.warning("owner lease acquisition failed: %s", exc)
            return

        if not acquired:
            return

        self._held = True
        self._last_renewed_at = self._clock()
        self._renew_failures = 0
        logger.info("acquired loop owner lease owner_id=%s", self._owner_id)
        if self._on_acquired is not None:
            await self._on_acquired()

    async def _renew(self) -> None:
        now = self._clock()
        try:
            renewed = await self._repo.renew(
                name=self._config.name,
                owner_id=self._owner_id,
                ttl_sec=self._config.ttl_sec,
            )
        except Exception as exc:
            self._renew_failures += 1
            logger.warning(
                "owner lease renewal failed (%s consecutive): %s",
                self._renew_failures,
                exc,
            )
            await self._give_up_if_stale(now)
            return

        if renewed:
            self._last_renewed_at = now
            self._renew_failures = 0
            return

        # The row says someone else owns it. That is unambiguous, so there is
        # nothing to wait out.
        logger.warning("loop owner lease was taken over; stopping local loops")
        await self._release_locally()

    async def _give_up_if_stale(self, now: datetime) -> None:
        """Stop only once the lease could actually have expired.

        A single failed renewal is a blip. Being unable to renew for a whole TTL
        means another instance may already have taken over, and continuing would
        create the two-owner state this module exists to prevent.
        """

        last = self._last_renewed_at
        if last is None:
            return
        if now - last < timedelta(seconds=self._config.ttl_sec):
            return
        logger.warning(
            "loop owner lease not renewed for %.0fs (>= ttl); stopping local loops",
            (now - last).total_seconds(),
        )
        await self._release_locally()

    async def _release_locally(self) -> None:
        self._held = False
        self._last_renewed_at = None
        if self._on_lost is not None:
            await self._on_lost()

    def status(self) -> dict[str, Any]:
        return {
            "owner_id": self._owner_id,
            "held": self._held,
            "lease_name": self._config.name,
            "ttl_sec": self._config.ttl_sec,
            "heartbeat_sec": self._config.heartbeat_sec,
            "renew_failures": self._renew_failures,
            "last_renewed_at_utc": (
                self._last_renewed_at.isoformat().replace("+00:00", "Z")
                if self._last_renewed_at is not None
                else None
            ),
        }


# --------------------------------------------------------------------------
# Process-wide handle, so the status endpoint can tell a standby instance from
# a disabled one. Mirrors the pattern the observation service already uses.
# --------------------------------------------------------------------------

_lease: OwnerLease | None = None


def get_owner_lease() -> OwnerLease | None:
    return _lease


def set_owner_lease(lease: OwnerLease | None) -> None:
    global _lease
    _lease = lease
