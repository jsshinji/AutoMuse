"""A-U-03: FeedbackEngine.map_action (FR-11 mapping on the orchestration side)."""

from __future__ import annotations

import pytest

from app.services.feedback_engine import FeedbackEngine


@pytest.fixture
def engine() -> FeedbackEngine:
    return FeedbackEngine()


def test_accept_maps_to_like(engine: FeedbackEngine) -> None:
    assert engine.map_action("accept") == "LIKE"


def test_manual_change_maps_to_dislike(engine: FeedbackEngine) -> None:
    assert engine.map_action("manual_change") == "DISLIKE"


def test_skip_maps_to_skip(engine: FeedbackEngine) -> None:
    assert engine.map_action("skip") == "SKIP"


def test_unknown_action_defaults_to_skip(engine: FeedbackEngine) -> None:
    # Anything that is neither accept nor manual_change is treated as SKIP.
    assert engine.map_action("something_else") == "SKIP"
