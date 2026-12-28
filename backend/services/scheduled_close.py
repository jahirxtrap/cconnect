"""The close a chat has pending: due after its delay, tried again each time the chat may be free."""

import asyncio
import time
from collections.abc import Callable


class ScheduledClose:
    def __init__(self, delay: float, stops_tasks: bool, attempt: Callable[[], object]):
        self.stops_tasks = stops_tasks
        self.due = False
        self._attempt = attempt
        self._at = time.monotonic() + delay
        self._timer = asyncio.get_running_loop().call_later(delay, self._ripen)

    @property
    def remaining(self) -> float:
        return max(self._at - time.monotonic(), 0.0)

    def _ripen(self) -> None:
        self.due = True
        self._attempt()

    def retry(self, delay: float) -> None:
        """Try once more after a wait, when nothing else tells the chat is free by then."""
        if self.due:
            self._timer.cancel()
            self._timer = asyncio.get_running_loop().call_later(delay, self._attempt)

    def cancel(self) -> None:
        self._timer.cancel()
