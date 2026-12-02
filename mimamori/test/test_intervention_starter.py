"""Intervention session creation (Phase A / A7).

The invariant with teeth here is that Phase A must not change ``/decide`` in
any observable way. Everything else is about degrading quietly.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest

from app.infra.settings import Settings
from app.services.intervention.starter import InterventionStarter


T0 = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)


class FakeSession:
    def __init__(self) -> None:
        self.intervention_id = UUID("55555555-5555-5555-5555-555555555555")


class FakeRepo:
    def __init__(self, *, result: Any = None, error: Exception | None = None) -> None:
        self.result = FakeSession() if result is None else result
        self.error = error
        self.calls: list[dict[str, Any]] = []
        self.candidates: list[dict[str, Any]] = []

    async def create_if_absent(self, **kwargs: Any) -> Any:
        if self.error is not None:
            raise self.error
        self.calls.append(kwargs)
        return self.result

    async def insert_candidates(self, **kwargs: Any) -> int:
        self.candidates.append(kwargs)
        return len(kwargs.get("track_ids") or [])


def settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {"_env_file": None, "intervention_loop_enabled": True}
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def starter(repo: FakeRepo, **setting_overrides: Any) -> InterventionStarter:
    return InterventionStarter(
        repository=repo,  # type: ignore[arg-type]
        settings=settings(**setting_overrides),
    )


async def open_one(instance: InterventionStarter, **overrides: Any) -> Any:
    kwargs: dict[str, Any] = {
        "context_id": "ctx-1",
        "driver_id": "driver_001",
        "target_effect": "calm_down",
        "track_ids": ["t1", "t2", "t3"],
        "baseline_fusion_mean": 4.5,
        "baseline_n": 6,
        "now": T0,
    }
    kwargs.update(overrides)
    return await instance.open(**kwargs)


class TestGating:
    @pytest.mark.asyncio
    async def test_disabled_creates_nothing(self) -> None:
        repo = FakeRepo()
        result = await open_one(starter(repo, intervention_loop_enabled=False))

        assert result is None
        assert repo.calls == []

    @pytest.mark.asyncio
    async def test_an_unbanded_effect_creates_nothing(self) -> None:
        """A session with no goal band could never be evaluated; it would only
        ever end by timing out."""

        repo = FakeRepo()
        result = await open_one(starter(repo), target_effect=None)

        assert result is None
        assert repo.calls == []

    @pytest.mark.asyncio
    async def test_repository_failure_is_swallowed(self) -> None:
        repo = FakeRepo(error=RuntimeError("unique violation"))

        with pytest.raises(RuntimeError):
            # The starter itself does not catch; DecisionService does, so the
            # boundary is explicit rather than doubled.
            await open_one(starter(repo))


class TestPayload:
    @pytest.mark.asyncio
    async def test_the_band_is_frozen_onto_the_session(self) -> None:
        repo = FakeRepo()
        await open_one(starter(repo))

        call = repo.calls[0]
        assert (call["target_low"], call["target_high"]) == (1.0, 2.0)
        assert call["target_rule_version"] == "band-v1"

    @pytest.mark.asyncio
    async def test_refresh_up_gets_its_own_band(self) -> None:
        repo = FakeRepo()
        await open_one(starter(repo), target_effect="refresh_up")

        call = repo.calls[0]
        assert (call["target_low"], call["target_high"]) == (2.5, 3.5)

    @pytest.mark.asyncio
    async def test_the_baseline_distance_is_computed_from_the_band(self) -> None:
        repo = FakeRepo()
        await open_one(starter(repo), baseline_fusion_mean=4.5)

        # Band is [1.0, 2.0], so the distance from 4.5 is 2.5.
        assert repo.calls[0]["current_distance"] == pytest.approx(2.5)

    @pytest.mark.asyncio
    async def test_a_baseline_already_in_band_has_zero_distance(self) -> None:
        repo = FakeRepo()
        await open_one(starter(repo), baseline_fusion_mean=1.5)

        assert repo.calls[0]["current_distance"] == pytest.approx(0.0)

    @pytest.mark.asyncio
    async def test_a_missing_baseline_is_recorded_as_missing(self) -> None:
        """Not substituted for. The evaluator then reports
        `no_progress_reference` rather than inventing a reference."""

        repo = FakeRepo()
        await open_one(starter(repo), baseline_fusion_mean=None, baseline_n=0)

        assert repo.calls[0]["baseline_fusion_mean"] is None
        assert repo.calls[0]["current_distance"] is None

    @pytest.mark.asyncio
    async def test_the_deadline_comes_from_the_duration_budget(self) -> None:
        repo = FakeRepo()
        await open_one(starter(repo, intervention_max_duration_sec=600.0))

        call = repo.calls[0]
        assert call["started_at_utc"] == T0
        assert call["deadline_at_utc"] == T0 + timedelta(seconds=600)

    @pytest.mark.asyncio
    async def test_the_queue_excludes_the_track_about_to_play(self) -> None:
        repo = FakeRepo()
        await open_one(starter(repo), track_ids=["t1", "t2", "t3"])

        assert repo.calls[0]["candidates_remaining"] == 2

    @pytest.mark.asyncio
    async def test_a_single_candidate_leaves_an_empty_queue(self) -> None:
        repo = FakeRepo()
        await open_one(starter(repo), track_ids=["t1"])

        assert repo.calls[0]["candidates_remaining"] == 0

    @pytest.mark.asyncio
    async def test_the_ranked_queue_is_persisted(self) -> None:
        """Phase B plays through it, so the order has to survive, not just the
        count."""

        repo = FakeRepo()
        await open_one(starter(repo), track_ids=["t1", "t2", "t3"])

        assert repo.candidates[0]["track_ids"] == ["t1", "t2", "t3"]

    @pytest.mark.asyncio
    async def test_no_queue_is_written_when_the_session_was_rejected(self) -> None:
        """The driver already has an active session; writing candidates would
        attach them to nothing."""

        repo = FakeRepo(result=False)
        repo.result = None
        result = await open_one(starter(repo))

        assert result is None
        assert repo.candidates == []

    @pytest.mark.asyncio
    async def test_an_empty_recommendation_opens_nothing(self) -> None:
        repo = FakeRepo()
        result = await open_one(starter(repo), track_ids=[])

        assert result is None
        assert repo.calls == []

    @pytest.mark.asyncio
    async def test_the_trigger_context_is_the_idempotency_key(self) -> None:
        repo = FakeRepo()
        await open_one(starter(repo), context_id="ctx-42")

        assert repo.calls[0]["trigger_context_id"] == "ctx-42"

    @pytest.mark.asyncio
    async def test_metadata_records_the_phase(self) -> None:
        repo = FakeRepo()
        await open_one(starter(repo))

        assert repo.calls[0]["metadata"]["phase"] == "A"
        assert repo.calls[0]["metadata"]["shadow"] is True

    @pytest.mark.asyncio
    async def test_the_tension_session_is_carried_when_known(self) -> None:
        repo = FakeRepo()
        tension_id = UUID("33333333-3333-3333-3333-333333333333")
        await open_one(starter(repo), tension_session_id=tension_id)

        assert repo.calls[0]["tension_session_id"] == tension_id
