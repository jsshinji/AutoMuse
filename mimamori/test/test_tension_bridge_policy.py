from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from app.integrations.tension_config import TensionTriggerPolicy
from app.schemas.tension_models import TensionDriverState
from app.services.tension_bridge_policy import (
    TensionSnapshotTracker,
    TensionTriggerEvaluator,
    is_actionable,
)


_EXAMPLES = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "contracts"
    / "tension"
    / "v1"
    / "examples"
)


def _payload(name: str) -> dict:
    return json.loads(
        (_EXAMPLES / f"tension_driver_state_v1.{name}.json").read_text(encoding="utf-8")
    )


def _state(name: str = "valid", **updates: object) -> TensionDriverState:
    payload = _payload(name)
    payload.update(updates)
    return TensionDriverState.model_validate(payload)


def _state_with_level(
    level: int,
    *,
    sequence: int,
    name: str = "valid",
) -> TensionDriverState:
    payload = _payload(name)
    payload["sequence"] = sequence
    payload["measurement"]["fusion"]["level"] = level
    return TensionDriverState.model_validate(payload)


def _evaluate(
    *,
    tracker: TensionSnapshotTracker,
    evaluator: TensionTriggerEvaluator,
    snapshot: TensionDriverState,
    now: datetime,
):
    actionable = is_actionable(snapshot, max_acceptable_age_sec=15)
    observation = tracker.observe(snapshot, actionable)
    return evaluator.evaluate(
        snapshot=snapshot,
        actionable=actionable,
        observation=observation,
        now=now,
    )


@pytest.mark.parametrize(
    ("example", "expected_reason"),
    [
        ("analysis", "not_realtime"),
        ("waiting", "status_not_valid"),
        ("degraded", "status_not_valid"),
        ("stale", "status_not_valid"),
        ("stopped", "status_not_valid"),
    ],
)
def test_non_actionable_contract_examples_are_skipped(
    example: str,
    expected_reason: str,
) -> None:
    result = is_actionable(
        _state(example),
        max_acceptable_age_sec=15,
    )

    assert result.actionable is False
    assert result.reason == expected_reason


def test_valid_realtime_snapshot_is_actionable() -> None:
    result = is_actionable(_state(), max_acceptable_age_sec=15)

    assert result.actionable is True
    assert result.reason == "actionable"


def test_local_age_limit_can_be_stricter_than_upstream() -> None:
    payload = _payload("valid")
    payload["freshness"]["age_sec"] = 12.0
    payload["freshness"]["stale_after_sec"] = 30
    state = TensionDriverState.model_validate(payload)

    result = is_actionable(state, max_acceptable_age_sec=10)

    assert result.actionable is False
    assert result.reason == "snapshot_stale"


def test_invalid_local_age_limit_is_rejected() -> None:
    with pytest.raises(ValueError, match="greater than zero"):
        is_actionable(_state(), max_acceptable_age_sec=0)


def test_first_snapshot_is_baseline_even_when_actionable() -> None:
    state = _state()
    actionable = is_actionable(state, max_acceptable_age_sec=15)
    tracker = TensionSnapshotTracker()

    result = tracker.observe(state, actionable)

    assert result.should_process is False
    assert result.reason == "startup_baseline"
    assert tracker.state.last_session_id == state.session_id
    assert tracker.state.last_seen_sequence == state.sequence


def test_newer_actionable_sequence_is_processed_after_baseline() -> None:
    first = _state()
    second = _state(sequence=43)
    tracker = TensionSnapshotTracker()

    tracker.observe(first, is_actionable(first, max_acceptable_age_sec=15))
    result = tracker.observe(second, is_actionable(second, max_acceptable_age_sec=15))

    assert result.should_process is True
    assert result.reason == "actionable"
    assert tracker.state.last_seen_sequence == 43


def test_duplicate_and_out_of_order_sequences_are_ignored() -> None:
    first = _state()
    duplicate = _state()
    older = _state(sequence=41)
    tracker = TensionSnapshotTracker()
    actionable = is_actionable(first, max_acceptable_age_sec=15)

    tracker.observe(first, actionable)
    duplicate_result = tracker.observe(duplicate, actionable)
    older_result = tracker.observe(older, is_actionable(older, max_acceptable_age_sec=15))

    assert duplicate_result.reason == "duplicate"
    assert older_result.reason == "out_of_order"
    assert tracker.state.last_seen_sequence == 42


def test_new_session_is_baselined_and_resets_emission_state() -> None:
    first = _state()
    new_session = _state(session_id=str(uuid4()), sequence=0)
    tracker = TensionSnapshotTracker()
    tracker.state.last_emitted_sequence = 42
    tracker.state.last_emitted_fusion_level = 3
    tracker.state.was_high_stress = True

    tracker.observe(first, is_actionable(first, max_acceptable_age_sec=15))
    result = tracker.observe(
        new_session,
        is_actionable(new_session, max_acceptable_age_sec=15),
    )

    assert result.should_process is False
    assert result.reason == "new_session_baseline"
    assert result.session_changed is True
    assert tracker.state.last_emitted_sequence is None
    assert tracker.state.last_emitted_fusion_level is None
    assert tracker.state.was_high_stress is False


def test_new_non_actionable_sequence_advances_watermark_without_processing() -> None:
    first = _state()
    waiting_payload = _payload("waiting")
    waiting_payload["session_id"] = str(first.session_id)
    waiting_payload["sequence"] = 43
    waiting = TensionDriverState.model_validate(waiting_payload)
    tracker = TensionSnapshotTracker()

    tracker.observe(first, is_actionable(first, max_acceptable_age_sec=15))
    result = tracker.observe(
        waiting,
        is_actionable(waiting, max_acceptable_age_sec=15),
    )

    assert result.should_process is False
    assert result.reason == "status_not_valid"
    assert tracker.state.last_seen_sequence == 43


def test_trigger_requires_consecutive_high_samples_and_honors_cooldown() -> None:
    now = datetime(2026, 7, 25, tzinfo=UTC)
    tracker = TensionSnapshotTracker()
    evaluator = TensionTriggerEvaluator(
        policy=TensionTriggerPolicy(
            enter_fusion_level=4,
            exit_fusion_level=2,
            consecutive_samples=2,
            cooldown_sec=60,
        ),
        state=tracker.state,
    )

    baseline = _state_with_level(2, sequence=42)
    first_high = _state_with_level(4, sequence=43)
    confirmed_high = _state_with_level(4, sequence=44)
    escalation = _state_with_level(5, sequence=45)
    sustained_escalation = _state_with_level(5, sequence=46)

    assert (
        _evaluate(
            tracker=tracker,
            evaluator=evaluator,
            snapshot=baseline,
            now=now,
        ).reason
        == "below_entry"
    )
    assert (
        _evaluate(
            tracker=tracker,
            evaluator=evaluator,
            snapshot=first_high,
            now=now + timedelta(seconds=5),
        ).reason
        == "awaiting_high_confirmation"
    )

    entry = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=confirmed_high,
        now=now + timedelta(seconds=10),
    )
    assert entry.should_emit is True
    assert entry.reason == "entered_high"
    evaluator.commit_attempt(
        snapshot=confirmed_high,
        trigger=entry,
        attempted_at=now + timedelta(seconds=10),
        delivered=True,
    )

    cooling = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=escalation,
        now=now + timedelta(seconds=20),
    )
    assert cooling.should_emit is False
    assert cooling.reason == "cooldown"

    escalated = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=sustained_escalation,
        now=now + timedelta(seconds=71),
    )
    assert escalated.should_emit is True
    assert escalated.reason == "escalated"
    assert escalated.fusion_level == 5


def test_recovery_and_hysteresis_allow_a_later_new_entry() -> None:
    now = datetime(2026, 7, 25, tzinfo=UTC)
    tracker = TensionSnapshotTracker()
    evaluator = TensionTriggerEvaluator(
        policy=TensionTriggerPolicy(
            enter_fusion_level=4,
            exit_fusion_level=2,
            consecutive_samples=2,
            cooldown_sec=10,
        ),
        state=tracker.state,
    )

    _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(2, sequence=42),
        now=now,
    )
    _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(4, sequence=43),
        now=now + timedelta(seconds=1),
    )
    entered_snapshot = _state_with_level(4, sequence=44)
    entered = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=entered_snapshot,
        now=now + timedelta(seconds=2),
    )
    evaluator.commit_attempt(
        snapshot=entered_snapshot,
        trigger=entered,
        attempted_at=now + timedelta(seconds=2),
        delivered=False,
    )

    hold = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(3, sequence=45),
        now=now + timedelta(seconds=3),
    )
    assert hold.reason == "hysteresis_hold"
    assert tracker.state.was_high_stress is True

    first_recovery = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(2, sequence=46),
        now=now + timedelta(seconds=4),
    )
    recovered = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(2, sequence=47),
        now=now + timedelta(seconds=5),
    )
    assert first_recovery.reason == "below_entry"
    assert recovered.reason == "recovered"

    _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(4, sequence=48),
        now=now + timedelta(seconds=13),
    )
    reentered = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(4, sequence=49),
        now=now + timedelta(seconds=14),
    )
    assert reentered.should_emit is True
    assert reentered.reason == "entered_high"


def test_startup_high_is_suppressed_but_later_escalation_can_emit() -> None:
    now = datetime(2026, 7, 25, tzinfo=UTC)
    tracker = TensionSnapshotTracker()
    evaluator = TensionTriggerEvaluator(
        policy=TensionTriggerPolicy(
            enter_fusion_level=4,
            exit_fusion_level=2,
            consecutive_samples=1,
            cooldown_sec=60,
            emit_on_startup_high=False,
            emit_on_escalation=True,
        ),
        state=tracker.state,
    )

    baseline = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(4, sequence=42),
        now=now,
    )
    steady = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(4, sequence=43),
        now=now + timedelta(seconds=5),
    )
    escalation = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(5, sequence=44),
        now=now + timedelta(seconds=10),
    )

    assert baseline.reason == "startup_high_suppressed"
    assert steady.reason == "high_steady"
    assert escalation.should_emit is True
    assert escalation.reason == "escalated"


def test_pending_escalation_is_cancelled_when_level_drops() -> None:
    now = datetime(2026, 7, 25, tzinfo=UTC)
    tracker = TensionSnapshotTracker()
    evaluator = TensionTriggerEvaluator(
        policy=TensionTriggerPolicy(
            enter_fusion_level=4,
            exit_fusion_level=2,
            consecutive_samples=1,
            cooldown_sec=60,
        ),
        state=tracker.state,
    )

    _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(2, sequence=42),
        now=now,
    )
    entered_snapshot = _state_with_level(4, sequence=43)
    entered = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=entered_snapshot,
        now=now + timedelta(seconds=1),
    )
    evaluator.commit_attempt(
        snapshot=entered_snapshot,
        trigger=entered,
        attempted_at=now + timedelta(seconds=1),
        delivered=True,
    )
    cooling = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(5, sequence=44),
        now=now + timedelta(seconds=2),
    )
    dropped = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(4, sequence=45),
        now=now + timedelta(seconds=70),
    )

    assert cooling.reason == "cooldown"
    assert dropped.should_emit is False
    assert dropped.reason == "high_steady"
    assert tracker.state.pending_trigger_reason is None


def test_startup_high_can_be_enabled_explicitly() -> None:
    now = datetime(2026, 7, 25, tzinfo=UTC)
    tracker = TensionSnapshotTracker()
    evaluator = TensionTriggerEvaluator(
        policy=TensionTriggerPolicy(
            enter_fusion_level=4,
            exit_fusion_level=2,
            consecutive_samples=1,
            emit_on_startup_high=True,
        ),
        state=tracker.state,
    )

    result = _evaluate(
        tracker=tracker,
        evaluator=evaluator,
        snapshot=_state_with_level(4, sequence=42),
        now=now,
    )

    assert result.should_emit is True
    assert result.reason == "entered_high"
