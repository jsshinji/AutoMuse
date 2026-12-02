"""A-U-02: candidate source tag normalization in DecisionService."""

from __future__ import annotations

from app.services.decision_service import _normalize_candidate_source_tag


def test_keeps_known_value() -> None:
    assert _normalize_candidate_source_tag("item_cf") == "item_cf"


def test_lowercases_and_sanitizes() -> None:
    assert _normalize_candidate_source_tag("Graph RAG/V2") == "graph_rag_v2"


def test_preserves_allowed_punctuation() -> None:
    assert _normalize_candidate_source_tag("chroma_rag.top-n:v1") == "chroma_rag.top-n:v1"


def test_blank_falls_back_to_none() -> None:
    assert _normalize_candidate_source_tag("   ") == "none"


def test_all_illegal_chars_collapse() -> None:
    # Non-allowed chars collapse to a single underscore separator.
    assert _normalize_candidate_source_tag("@@@") == "_"


def test_truncated_to_64_chars() -> None:
    result = _normalize_candidate_source_tag("a" * 200)
    assert len(result) == 64
