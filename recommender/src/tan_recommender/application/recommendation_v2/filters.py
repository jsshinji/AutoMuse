from __future__ import annotations

import logging

from tan_recommender.infrastructure.settings import get_settings

from tan_recommender.application.recommendation_v2.effect_scoring import artist_key
from tan_recommender.application.recommendation_v2.models import RetrievedCandidate


logger = logging.getLogger(__name__)


class CandidateFilter:
    def __init__(self) -> None:
        self._settings = get_settings()

    def exclude_tracks(
        self,
        candidates: list[RetrievedCandidate],
        exclude_track_ids: list[str] | None,
    ) -> list[RetrievedCandidate]:
        """Drop tracks this intervention has already played.

        Applied straight after retrieval rather than at the end: a track that
        cannot be returned should not consume a per-artist slot, and should not
        cost an effect-score lookup in the reranker either.

        Empty or absent exclusions return the input unchanged, which is the
        entire non-intervention path.
        """

        if not exclude_track_ids:
            return candidates
        excluded = set(exclude_track_ids)
        return [item for item in candidates if item.track_id not in excluded]

    def apply(
        self,
        candidates: list[RetrievedCandidate],
        *,
        intervention_diversity: bool = False,
        limit: int | None = None,
    ) -> list[RetrievedCandidate]:
        """Cap how much of the result one artist -- and one style -- may take.

        ``intervention_diversity`` tightens both caps for a re-recommendation
        inside a single intervention: three attempts by the same artist are not
        a change of track in any sense the driver notices. It is off by
        default, so the ordinary path keeps exactly the behaviour it had --
        including reusing ``artist_key`` from the effect ledger, which is the
        same normalisation this filter always applied inline.
        """

        max_per_artist = max(1, int(self._settings.recommender_max_per_artist))
        max_per_genre: int | None = None
        if intervention_diversity:
            max_per_artist = min(
                max_per_artist,
                max(1, int(self._settings.recommender_intervention_max_per_artist)),
            )
            max_per_genre = max(
                1, int(self._settings.recommender_intervention_max_per_genre)
            )

        filtered = self._cap(
            candidates, max_per_artist=max_per_artist, max_per_genre=max_per_genre
        )

        # A catalogue small enough that the tightened caps starve the response
        # is a real case, and silence is worse than a repeated artist. Relax in
        # one step back to the ordinary caps, and say so.
        if intervention_diversity and limit is not None and len(filtered) < limit:
            relaxed = self._cap(
                candidates,
                max_per_artist=max(1, int(self._settings.recommender_max_per_artist)),
                max_per_genre=None,
            )
            if len(relaxed) > len(filtered):
                logger.info(
                    "intervention diversity relaxed: strict=%s relaxed=%s limit=%s",
                    len(filtered),
                    len(relaxed),
                    limit,
                )
                return relaxed

        return filtered

    @staticmethod
    def _cap(
        candidates: list[RetrievedCandidate],
        *,
        max_per_artist: int,
        max_per_genre: int | None,
    ) -> list[RetrievedCandidate]:
        artist_counts: dict[str, int] = {}
        genre_counts: dict[str, int] = {}
        filtered: list[RetrievedCandidate] = []

        for item in candidates:
            key = artist_key(item.artist)
            if artist_counts.get(key, 0) >= max_per_artist:
                continue
            # A track with no style information is never blocked by the style
            # cap: an unknown genre is not evidence of repetition. A track is
            # blocked only when *every* one of its genres is already full,
            # since one fresh genre is still a change of style.
            if max_per_genre is not None and item.genres:
                if all(
                    genre_counts.get(genre, 0) >= max_per_genre for genre in item.genres
                ):
                    continue
            artist_counts[key] = artist_counts.get(key, 0) + 1
            for genre in item.genres:
                genre_counts[genre] = genre_counts.get(genre, 0) + 1
            filtered.append(item)

        return filtered
