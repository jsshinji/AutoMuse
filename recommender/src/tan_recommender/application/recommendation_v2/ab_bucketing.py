"""Deterministic A/B assignment, shared by the reranker and audio retrieval.

Deterministic on a request-stable key so a retried ``/decide`` lands in the arm
it landed in the first time. Extracted from ``reranker`` when the audio branch
needed the same thing: two copies of a hash-to-bucket would drift, and an
experiment whose assignment quietly changed would invalidate its own results.

**Experiments must not share a namespace.** The same key hashed the same way
puts a request in the same arm in every experiment, so two layers running at
once would be perfectly correlated -- every audio-treatment request would also
be an effect-treatment request, and neither effect could be separated from the
other. That is strictly worse than independent assignment, and it is the
failure mode this module's ``namespace`` exists to prevent.

The empty namespace reproduces the reranker's original digest byte for byte,
so extracting this changed no existing assignment.
"""

from __future__ import annotations

import hashlib

from tan_recommender.schemas.recommender_service_models import InterventionContext


CONTROL = "control"
TREATMENT = "treatment"


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def bucket_key(
    *,
    context_id: str | None,
    driver_id: str | None,
    intervention: InterventionContext | None = None,
) -> str | None:
    """The identity an assignment is pinned to, or ``None`` if there is none.

    The intervention loop sends a fresh ``context_id`` per attempt --
    ``{intervention_id}:attempt:{n}`` -- so bucketing on that would scatter one
    intervention's attempts across both arms, and "which arm did this
    intervention use" would stop having an answer. So an intervention's id wins
    when there is one.
    """

    intervention_id = intervention.intervention_id if intervention is not None else None
    return intervention_id or context_id or driver_id


def assign_arm(
    *,
    key: str | None,
    treatment_ratio: float,
    namespace: str = "",
) -> str:
    """Bucket ``key`` into an arm, stably and without shared state.

    Returns ``CONTROL`` when there is nothing stable to bucket on: an
    unpredictable assignment is worse than a known-baseline one, because it
    pollutes both arms instead of neither.
    """

    if not key:
        return CONTROL
    material = f"{namespace}:{key}" if namespace else key
    digest = hashlib.sha256(material.encode("utf-8")).digest()
    bucket = int.from_bytes(digest[:4], "big") / 0xFFFFFFFF
    return TREATMENT if bucket < _clamp01(treatment_ratio) else CONTROL


__all__ = ["CONTROL", "TREATMENT", "assign_arm", "bucket_key"]
