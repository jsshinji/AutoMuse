"""B-U-02: CandidateFilter artist-diversity filtering (FR-09)."""

from __future__ import annotations

from tan_recommender.application.recommendation_v2.filters import CandidateFilter
from builders import make_retrieved_candidate


def test_empty_input_returns_empty() -> None:
    assert CandidateFilter().apply([]) == []


def test_distinct_artists_all_kept() -> None:
    items = [
        make_retrieved_candidate(track_id="t1", artist="artist_a"),
        make_retrieved_candidate(track_id="t2", artist="artist_b"),
        make_retrieved_candidate(track_id="t3", artist="artist_c"),
    ]
    assert len(CandidateFilter().apply(items)) == 3


def test_same_artist_capped_at_max_per_artist() -> None:
    # Default RECOMMENDER_MAX_PER_ARTIST = 2.
    items = [
        make_retrieved_candidate(track_id=f"t{i}", artist="artist_a") for i in range(4)
    ]
    filtered = CandidateFilter().apply(items)
    assert len(filtered) == 2


def test_artist_key_uses_first_artist_and_is_case_insensitive() -> None:
    items = [
        make_retrieved_candidate(track_id="t1", artist="Artist_A, feat. X"),
        make_retrieved_candidate(track_id="t2", artist="artist_a, feat. Y"),
        make_retrieved_candidate(track_id="t3", artist="artist_a"),
    ]
    # All three collapse to the same primary artist key -> capped at 2.
    assert len(CandidateFilter().apply(items)) == 2


def test_blank_artist_is_grouped_under_unknown() -> None:
    items = [
        make_retrieved_candidate(track_id="t1", artist=""),
        make_retrieved_candidate(track_id="t2", artist=""),
        make_retrieved_candidate(track_id="t3", artist=""),
    ]
    assert len(CandidateFilter().apply(items)) == 2


# --- C3: exclusion -----------------------------------------------------------

def test_no_exclusions_returns_the_input_untouched() -> None:
    items = [make_retrieved_candidate(track_id="t1")]
    assert CandidateFilter().exclude_tracks(items, []) is items
    assert CandidateFilter().exclude_tracks(items, None) is items


def test_already_played_tracks_are_excluded() -> None:
    items = [
        make_retrieved_candidate(track_id="t1", artist="artist_a"),
        make_retrieved_candidate(track_id="t2", artist="artist_b"),
        make_retrieved_candidate(track_id="t3", artist="artist_c"),
    ]
    filtered = CandidateFilter().exclude_tracks(items, ["t1", "t3"])
    assert [item.track_id for item in filtered] == ["t2"]


def test_excluding_an_id_that_was_not_retrieved_changes_nothing() -> None:
    items = [make_retrieved_candidate(track_id="t1")]
    assert CandidateFilter().exclude_tracks(items, ["t9"]) == items


# --- C6: diversity inside one intervention -----------------------------------

def test_intervention_diversity_allows_one_track_per_artist() -> None:
    items = [
        make_retrieved_candidate(track_id=f"t{i}", artist="artist_a") for i in range(4)
    ]
    # Without the flag the ordinary cap of 2 applies; with it, one.
    assert len(CandidateFilter().apply(items)) == 2
    assert len(CandidateFilter().apply(items, intervention_diversity=True)) == 1


def test_intervention_diversity_caps_repeated_styles() -> None:
    items = [
        make_retrieved_candidate(
            track_id=f"t{i}", artist=f"artist_{i}", genres=("shoegaze",)
        )
        for i in range(4)
    ]
    # Default RECOMMENDER_INTERVENTION_MAX_PER_GENRE = 2.
    filtered = CandidateFilter().apply(items, intervention_diversity=True)
    assert [item.track_id for item in filtered] == ["t0", "t1"]


def test_a_candidate_with_one_fresh_style_survives_the_style_cap() -> None:
    items = [
        make_retrieved_candidate(track_id="t0", artist="artist_0", genres=("shoegaze",)),
        make_retrieved_candidate(track_id="t1", artist="artist_1", genres=("shoegaze",)),
        make_retrieved_candidate(
            track_id="t2", artist="artist_2", genres=("shoegaze", "ambient")
        ),
    ]
    filtered = CandidateFilter().apply(items, intervention_diversity=True)
    assert [item.track_id for item in filtered] == ["t0", "t1", "t2"]


def test_a_candidate_without_styles_is_never_blocked_by_the_style_cap() -> None:
    items = [
        make_retrieved_candidate(track_id="t0", artist="artist_0", genres=("shoegaze",)),
        make_retrieved_candidate(track_id="t1", artist="artist_1", genres=("shoegaze",)),
        make_retrieved_candidate(track_id="t2", artist="artist_2"),
    ]
    filtered = CandidateFilter().apply(items, intervention_diversity=True)
    assert [item.track_id for item in filtered] == ["t0", "t1", "t2"]


def test_diversity_relaxes_rather_than_starving_a_small_catalogue() -> None:
    # Three attempts and only two artists available: silence would be worse
    # than a repeated artist, so the tightened cap gives way.
    items = [
        make_retrieved_candidate(track_id="t0", artist="artist_a"),
        make_retrieved_candidate(track_id="t1", artist="artist_a"),
        make_retrieved_candidate(track_id="t2", artist="artist_b"),
    ]
    strict = CandidateFilter().apply(items, intervention_diversity=True)
    assert len(strict) == 2
    relaxed = CandidateFilter().apply(items, intervention_diversity=True, limit=3)
    assert len(relaxed) == 3


def test_diversity_does_not_relax_when_the_limit_is_already_met() -> None:
    items = [
        make_retrieved_candidate(track_id="t0", artist="artist_a"),
        make_retrieved_candidate(track_id="t1", artist="artist_a"),
        make_retrieved_candidate(track_id="t2", artist="artist_b"),
    ]
    filtered = CandidateFilter().apply(items, intervention_diversity=True, limit=2)
    assert [item.track_id for item in filtered] == ["t0", "t2"]


def test_without_the_flag_styles_are_not_capped_at_all() -> None:
    # The ordinary path must keep exactly the behaviour it had.
    items = [
        make_retrieved_candidate(
            track_id=f"t{i}", artist=f"artist_{i}", genres=("shoegaze",)
        )
        for i in range(4)
    ]
    assert len(CandidateFilter().apply(items)) == 4
