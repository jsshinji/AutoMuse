from __future__ import annotations

from app.infra.repositories.recommendation_repository import RecommendationRepository
from app.schemas.response_models import MusicDecisionResponse


class InMemoryLatestDecisionStore:
    def __init__(self) -> None:
        self._latest: MusicDecisionResponse | None = None

    def save(self, response: MusicDecisionResponse) -> None:
        self._latest = response

    def get(self) -> MusicDecisionResponse | None:
        return self._latest

    def clear(self) -> None:
        self._latest = None


latest_decision_store = InMemoryLatestDecisionStore()


async def find_decision_response(
    context_id: str | None = None,
    repository: RecommendationRepository | None = None,
) -> MusicDecisionResponse | None:
    """The stored decision for ``context_id``, or the newest one without it.

    The database snapshot wins; the in-memory copy covers a backend running
    without a database. With a context id the in-memory copy is only used when
    it is that very decision, so a lookup never answers with a different one.
    """

    repository = repository or RecommendationRepository()
    fallback = latest_decision_store.get()
    if context_id:
        latest = await repository.get_decision_response_by_context(context_id)
        if latest is None and fallback is not None and fallback.context_id == context_id:
            return fallback
        return latest

    latest = await repository.get_latest_decision_response()
    return latest if latest is not None else fallback
