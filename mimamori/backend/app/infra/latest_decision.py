from __future__ import annotations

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
