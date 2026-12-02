"""A-U-07: InMemoryIdempotencyStore acquire / TTL semantics."""

from __future__ import annotations

import time

import pytest

from app.infra.idempotency import InMemoryIdempotencyStore


@pytest.mark.asyncio
async def test_first_acquire_succeeds() -> None:
    store = InMemoryIdempotencyStore()
    assert await store.acquire("k1", ttl_sec=120) is True


@pytest.mark.asyncio
async def test_second_acquire_with_same_key_fails() -> None:
    store = InMemoryIdempotencyStore()
    assert await store.acquire("k1", ttl_sec=120) is True
    assert await store.acquire("k1", ttl_sec=120) is False


@pytest.mark.asyncio
async def test_distinct_keys_do_not_collide() -> None:
    store = InMemoryIdempotencyStore()
    assert await store.acquire("k1") is True
    assert await store.acquire("k2") is True


@pytest.mark.asyncio
async def test_expired_key_can_be_reacquired() -> None:
    store = InMemoryIdempotencyStore()
    # Inject an already-expired entry deterministically (no sleep).
    store._seen["k1"] = time.time() - 1.0
    assert await store.acquire("k1", ttl_sec=120) is True
