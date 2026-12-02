"""B-U-04: OpenAIRagQueryBuilder context construction & LLM fallback."""

from __future__ import annotations

import pytest

from tan_recommender.application.recommendation_v2.rag_query_builder import OpenAIRagQueryBuilder
from builders import make_decide_request


def test_structured_context_contains_key_fields() -> None:
    builder = OpenAIRagQueryBuilder()
    text = builder._build_structured_context_text(
        make_decide_request(target_effect="calm_down", preferred_genres=["jazz"])
    )
    assert "target_effect=calm_down" in text
    assert "event_type=stress_high" in text
    assert "preferred_genres=jazz" in text
    assert "stress_score=0.7" in text
    assert "road_type=urban" in text


@pytest.mark.asyncio
async def test_build_returns_raw_context_when_llm_disabled() -> None:
    builder = OpenAIRagQueryBuilder()
    builder._enabled = False  # force no LLM rewrite
    result = await builder.build(make_decide_request())
    # Without rewrite the retrieval query equals the raw structured context.
    assert result.retrieval_query_text == result.raw_context_text
    assert "target_effect=calm_down" in result.retrieval_query_text


@pytest.mark.asyncio
async def test_build_returns_raw_context_when_api_key_missing() -> None:
    builder = OpenAIRagQueryBuilder()
    builder._enabled = True
    builder._api_key = ""  # no key -> no network call, fall back to raw
    result = await builder.build(make_decide_request())
    assert result.retrieval_query_text == result.raw_context_text


@pytest.mark.asyncio
async def test_rewrite_returns_empty_for_empty_input() -> None:
    # Guard clause: blank context never triggers a network call.
    builder = OpenAIRagQueryBuilder()
    builder._enabled = True
    builder._api_key = "sk-test"
    assert await builder._rewrite_to_scene("   ") == ""


@pytest.mark.asyncio
async def test_rewrite_returns_raw_when_disabled() -> None:
    builder = OpenAIRagQueryBuilder()
    builder._enabled = False
    builder._api_key = "sk-test"
    raw = "target_effect=calm_down"
    assert await builder._rewrite_to_scene(raw) == raw
