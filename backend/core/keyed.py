"""Answers of the routes behind the security key, with their services' failures told as reasons."""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi.responses import Response

from core.access import key_matches
from core.failures import Failure
from core.responses import api_response

MISSING = "missing"

Answer = Callable[[], Awaitable[Response]]


class KeyedAnswers:
    def __init__(self, *failures: type[Failure]):
        self._failures = failures

    async def guarded(self, key: str, answer: Answer) -> Response:
        if not key_matches(key):
            return api_response(status=403)
        try:
            return await answer()
        except self._failures as exc:
            return api_response(status=404 if exc.reason == MISSING else 422, data={"reason": exc.reason, "detail": exc.detail})

    async def data(self, key: str, work: Callable[[], Awaitable[Any]]) -> Response:
        async def answer() -> Response:
            return api_response(data=await work())

        return await self.guarded(key, answer)
