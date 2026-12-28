import asyncio
from collections.abc import Coroutine
from typing import Any

_kept: set[asyncio.Task] = set()


def spawn(work: Coroutine[Any, Any, Any], kept: set[asyncio.Task] = _kept) -> asyncio.Task:
    task = asyncio.create_task(work)
    kept.add(task)
    task.add_done_callback(kept.discard)
    return task
