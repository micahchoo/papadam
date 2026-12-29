"""Long work of the worker: beside the short work, in a thread of its own.

Every job asks the database in one shared thread, that of ``sync_to_async``. Work of
an hour in that thread would let all conversions wait for an hour.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from asgiref.sync import sync_to_async
from django.db import connections

if TYPE_CHECKING:
    from collections.abc import Callable


def _closing[**P, R](
    work: Callable[P, R], *args: P.args, **kwargs: P.kwargs
) -> Callable[[], R]:
    """Nobody else looks after the connections of such a thread: one that a restart of
    the database has cut would make all later work in it fail."""

    def whole() -> R:
        try:
            return work(*args, **kwargs)
        finally:
            connections.close_all()

    return whole


async def in_thread[**P, R](
    work: Callable[P, R], *args: P.args, **kwargs: P.kwargs
) -> R:
    """At once, also beside other work of its kind."""
    return await asyncio.to_thread(_closing(work, *args, **kwargs))


class Line:
    """One thread, so one at a time; the next one waits."""

    def __init__(self, name: str) -> None:
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix=name)

    async def run[**P, R](
        self, work: Callable[P, R], *args: P.args, **kwargs: P.kwargs
    ) -> R:
        whole = _closing(work, *args, **kwargs)
        alone = sync_to_async(whole, thread_sensitive=False, executor=self._thread)
        return await alone()


# A file that is erased during the backup or the proof would be missing there. And
# after a backup that had no more time, its thread goes on: the next one must wait.
NIGHT = Line("night")
# Each takes a whole film or sound to the disk, and ffmpeg the memory for it
MEDIA = Line("media")
