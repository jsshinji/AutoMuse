from __future__ import annotations

import time


class InMemoryIdempotencyStore:
    def __init__(self) -> None:
        self._seen: dict[str, float] = {}

    async def acquire(self, key: str, ttl_sec: int = 120) -> bool:
        now = time.time()
        expired = [k for k, exp in self._seen.items() if exp <= now]
        for k in expired:
            self._seen.pop(k, None)

        if key in self._seen:
            return False
        self._seen[key] = now + ttl_sec
        return True

