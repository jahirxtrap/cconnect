import asyncio
import json
import uuid
from typing import Any, AsyncIterator, Awaitable, Callable, Optional

from loguru import logger

Answer = Callable[[dict], Awaitable[dict]]
Answers = dict[str, Answer]

CONTROL_REQUEST = "control_request"
CONTROL_RESPONSE = "control_response"
CONTROL_CANCEL = "control_cancel_request"


async def _respond(write: Callable[[str], Awaitable[None]], request_id: Any, answer: Answer, data: dict) -> None:
    try:
        response = {"subtype": "success", "request_id": request_id, "response": await answer(data)}
    except Exception as exc:
        logger.warning(f"{data.get('subtype')} unanswered: {type(exc).__name__}: {exc}")
        response = {"subtype": "error", "request_id": request_id, "error": str(exc)}
    await write(json.dumps({"type": CONTROL_RESPONSE, "response": response}) + "\n")


def serve(client: Any, answers: Answers) -> None:
    query = getattr(client, "_query", None)
    if query is None or not answers:
        return
    handle = query._handle_control_request

    async def handled(request: dict) -> None:
        data = request.get("request") or {}
        answer = answers.get(data.get("subtype"))
        if answer is None:
            await handle(request)
            return
        await _respond(query.transport.write, request.get("request_id"), answer, data)

    query._handle_control_request = handled


class Answering:
    def __init__(self, transport: Any, answers: Answers):
        self._transport = transport
        self._answers = answers
        self._pending: dict[Any, asyncio.Task] = {}
        self._asked: dict[str, asyncio.Future] = {}

    def __getattr__(self, name: str) -> Any:
        return getattr(self._transport, name)

    async def read_messages(self) -> AsyncIterator[dict]:
        try:
            async for message in self._transport.read_messages():
                if not self._taken(message):
                    yield message
        finally:
            for task in list(self._pending.values()):
                task.cancel()

    async def ask(self, subtype: str, timeout: float) -> Optional[dict]:
        """A control request this host sends the CLI, and its answer; None on an error or no answer."""
        request_id = f"req_{subtype}_{uuid.uuid4().hex[:8]}"
        future = asyncio.get_running_loop().create_future()
        self._asked[request_id] = future
        try:
            await self._transport.write(json.dumps({"type": CONTROL_REQUEST, "request_id": request_id, "request": {"subtype": subtype}}) + "\n")
            return await asyncio.wait_for(future, timeout)
        except Exception:
            return None
        finally:
            self._asked.pop(request_id, None)

    def _taken(self, message: dict) -> bool:
        if message.get("type") == CONTROL_RESPONSE:
            response = message.get("response") or {}
            future = self._asked.get(response.get("request_id"))
            if future is None:
                return False
            if not future.done():
                future.set_result(response.get("response") if response.get("subtype") == "success" else None)
            return True
        request_id = message.get("request_id")
        if message.get("type") == CONTROL_CANCEL and request_id in self._pending:
            self._pending.pop(request_id).cancel()
            return True
        data = message.get("request") or {}
        answer = self._answers.get(data.get("subtype")) if message.get("type") == CONTROL_REQUEST else None
        if answer is None:
            return False
        task = asyncio.create_task(_respond(self._transport.write, request_id, answer, data))
        self._pending[request_id] = task
        task.add_done_callback(lambda _: self._pending.pop(request_id, None))
        return True
