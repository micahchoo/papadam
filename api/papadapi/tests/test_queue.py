"""Regression test for the arq enqueue pool / event-loop bug.

``papadapi.queue`` drives each synchronous enqueue with a fresh
``asyncio.run()`` loop (closed on return). A previously-cached module-level
pool kept its Redis connections bound to the *first* loop; once that loop
closed, the 2nd+ enqueue raised ``RuntimeError: Event loop is closed``.

The fix creates a short-lived pool inside each call's loop. This test
reproduces the failure mechanism hermetically (no Redis) with a loop-bound fake
pool that — like a real Redis connection — only works on the loop it was
created on. It fails against the cached-pool implementation and passes against
the per-call one.
"""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import patch

from papadapi import queue as queue_mod


class _LoopBoundPool:
    """Fake arq pool tied to the event loop it was created on.

    Mimics a real Redis connection: using it from a different (closed) loop
    raises ``Event loop is closed`` — exactly the original bug's symptom.
    """

    def __init__(self) -> None:
        self._loop = asyncio.get_running_loop()
        self.closed = False

    async def enqueue_job(
        self, function: str, *args: Any, _defer_by: Any = None
    ) -> Any:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("Event loop is closed")

        class _Job:
            job_id = f"job-{function}"

        return _Job()

    async def aclose(self) -> None:
        self.closed = True


def test_repeated_enqueues_survive_fresh_event_loops() -> None:
    """Sequential enqueues from a sync context must all succeed.

    Each call runs on its own ``asyncio.run`` loop; a pool cached across calls
    would be bound to an already-closed loop and fail on the 2nd call.
    """
    pools: list[_LoopBoundPool] = []

    async def _fake_create_pool(_settings: Any) -> _LoopBoundPool:
        pool = _LoopBoundPool()
        pools.append(pool)
        return pool

    with patch("papadapi.queue.create_pool", _fake_create_pool):
        job_ids = [queue_mod.enqueue("some_task", i) for i in range(3)]

    # All three succeeded (no "Event loop is closed"), each on a fresh pool that
    # was closed afterwards — proving pools are per-call, not cached-and-stale.
    assert job_ids == ["job-some_task"] * 3
    assert len(pools) == 3
    assert all(p.closed for p in pools)


def test_enqueue_after_passes_defer_by() -> None:
    """enqueue_after must forward its delay as a timedelta _defer_by."""
    from datetime import timedelta

    captured: dict[str, Any] = {}

    class _RecordingPool(_LoopBoundPool):
        async def enqueue_job(
            self, function: str, *args: Any, _defer_by: Any = None
        ) -> Any:
            captured["defer_by"] = _defer_by
            return await super().enqueue_job(function, *args, _defer_by=_defer_by)

    async def _fake_create_pool(_settings: Any) -> _RecordingPool:
        return _RecordingPool()

    with patch("papadapi.queue.create_pool", _fake_create_pool):
        queue_mod.enqueue_after("some_task", 1, delay=42)

    assert captured["defer_by"] == timedelta(seconds=42)
