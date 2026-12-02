"""Per-stage wall-clock timing for one ``/decide`` call.

Phase C's blocking question is *where* the 173-193 s measured on the local
Qwen profile actually goes. The trace already carried a ``latency_ms`` field
for every tool call, but every one of them was written as a literal ``0``, so
the answer was not recoverable from a response or from a log -- only from a
debugger attached to a running server.

A collector is passed down into the stages rather than each stage timing
itself and stashing the result on ``self``. The orchestrator's collaborators
are long-lived singletons shared across concurrent requests, so per-instance
state would attribute one request's timings to another. This object is created
per call and never shared.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from time import perf_counter
from typing import Iterator


@dataclass(slots=True)
class StageTimings:
    """Elapsed milliseconds per named stage of a single request."""

    stages: dict[str, float] = field(default_factory=dict)

    @contextmanager
    def measure(self, name: str) -> Iterator[None]:
        """Time a block, recording it even when the block raises.

        A stage that failed still consumed wall clock, and a timeout is
        precisely the case Phase C needs the number for.
        """

        started = perf_counter()
        try:
            yield
        finally:
            self.record(name, (perf_counter() - started) * 1000.0)

    def record(self, name: str, elapsed_ms: float) -> None:
        # Repeated stages accumulate: retrieval may enrich metadata in more
        # than one call, and the sum is the number that matters.
        self.stages[name] = self.stages.get(name, 0.0) + elapsed_ms

    def ms(self, *names: str) -> int:
        """Rounded total for one or more stages; 0 when none were recorded."""

        total = sum(self.stages.get(name, 0.0) for name in names)
        return int(round(total))

    def as_log_fields(self) -> str:
        return " ".join(
            f"{name}_ms={int(round(value))}" for name, value in sorted(self.stages.items())
        )


# Stage names, kept in one place so the orchestrator, the log line and the
# acceptance checklist all refer to the same segments.
STAGE_LLM_REWRITE = "llm_rewrite"
STAGE_EMBEDDING = "embedding"
STAGE_VECTOR_QUERY = "vector_query"
STAGE_METADATA_ENRICHMENT = "metadata_enrichment"
STAGE_RERANK = "rerank"
STAGE_FILTER = "filter"
STAGE_CATALOG_PERSIST = "catalog_persist"
STAGE_SNAPSHOT_PERSIST = "snapshot_persist"
STAGE_TOTAL = "total"


__all__ = [
    "StageTimings",
    "STAGE_LLM_REWRITE",
    "STAGE_EMBEDDING",
    "STAGE_VECTOR_QUERY",
    "STAGE_METADATA_ENRICHMENT",
    "STAGE_RERANK",
    "STAGE_FILTER",
    "STAGE_CATALOG_PERSIST",
    "STAGE_SNAPSHOT_PERSIST",
    "STAGE_TOTAL",
]
