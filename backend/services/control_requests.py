import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress
from typing import Any

from loguru import logger
lazy from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient
lazy from claude_agent_sdk._internal.message_parser import parse_message
lazy from claude_agent_sdk._internal.query import Query

from core import cli_manager

Answer = Callable[[dict], Awaitable[dict]]
Answers = dict[str, Answer]

CONTROL_REQUEST = "control_request"
CONTROL_RESPONSE = "control_response"
CONTROL_CANCEL = "control_cancel_request"
LIFECYCLE = "command_lifecycle"
JOINED = "joined"
SYSTEM = "system"
INITIALIZE = "initialize"
SHELL_TOOLS = "Bash|PowerShell"
SHELL_FRAME = "shell_cwd"
PEER_HOLD = "peer_message_hold"
PEER_DECISION = "decide_held_peer_message"
PEER_DELIVERY = "set_peer_delivery"
PEER_HELD = "held"
PEER_RELEASED = "released"
PEER_DENIED = "denied"
EXPORT = "export_conversation"
_HOST_DECLARES = {"rapidFollowupPreempt": True, "perTaskStopAffordance": True}


def declare_host() -> None:
    """Send every CLI started here what CConnect handles itself, as it initializes."""
    sent = Query._send_control_request
    if getattr(sent, "declares_host", False):
        return

    async def declaring(self: Any, request: dict, timeout: float = 60.0) -> dict:
        return await sent(self, _declared(request) if request.get("subtype") == INITIALIZE else request, timeout)

    declaring.declares_host = True
    Query._send_control_request = declaring


def _declared(request: dict) -> dict:
    hooks = request.get("hooks")
    ended = (hooks or {}).get("PostToolUse")
    if ended:
        shell = [{**matcher, "replacedByFrame": SHELL_FRAME} if matcher.get("matcher") == SHELL_TOOLS else matcher for matcher in ended]
        hooks = {**hooks, "PostToolUse": shell}
    return {**request, **_HOST_DECLARES, "hooks": hooks}


async def send(client: Any, request: dict, timeout: float = 60.0) -> dict:
    response = await client._query._send_control_request(request, timeout)
    return response if isinstance(response, dict) else {}


async def ask_once(cwd: str, request: dict, timeout: float = 60.0, **options: Any) -> dict:
    """A control request to a short-lived CLI with no settings or MCP servers loaded."""
    bare = ClaudeAgentOptions(
        cwd=cwd,
        cli_path=cli_manager.resolve_cli_path(),
        max_turns=1,
        setting_sources=[],
        strict_mcp_config=True,
        extra_args={"no-session-persistence": None},
        **options,
    )
    async with ClaudeSDKClient(bare) as client:
        return await send(client, request, timeout)


async def on_session(cwd: str, session_id: str, request: dict, **options: Any) -> dict:
    """A control request to a short-lived CLI that resumes a chat."""
    return await ask_once(cwd, request, resume=session_id, **options)


def lifted(frame: dict) -> dict:
    """What the CLI tells of a message, joined to the next when its echo has no time, as a system one."""
    if frame.get("type") == LIFECYCLE:
        return {**frame, "type": SYSTEM, "subtype": LIFECYCLE}
    if frame.get("type") == "user" and frame.get("isReplay") and not frame.get("timestamp"):
        return {"type": SYSTEM, "subtype": LIFECYCLE, "command_uuid": frame.get("uuid"), "state": JOINED, "session_id": frame.get("session_id")}
    return frame


async def messages(client: Any) -> AsyncIterator[Any]:
    """A standing client's messages, as `receive_messages` parses them, with the lifecycle frames kept."""
    async for data in client._query.receive_messages():
        message = parse_message(lifted(data))
        if message is not None:
            yield message


async def _respond(write: Callable[[str], Awaitable[None]], request_id: Any, answer: Answer, data: dict) -> None:
    try:
        response = {"subtype": "success", "request_id": request_id, "response": await answer(data)}
    except Exception as exc:
        logger.warning(f"{data.get('subtype')} unanswered: {type(exc).__name__}: {exc}")
        response = {"subtype": "error", "request_id": request_id, "error": str(exc)}
    await write(json.dumps({"type": CONTROL_RESPONSE, "response": response}) + "\n")


async def ask(client: Any, subtype: str, /, **payload) -> dict:
    """A control request to a standing client's CLI, cancelled there when the caller stops waiting."""
    query = client._query
    request_id = f"req_{subtype}_{uuid.uuid4().hex[:8]}"
    answered = asyncio.Event()
    query.pending_control_responses[request_id] = answered
    try:
        await query.transport.write(json.dumps({"type": CONTROL_REQUEST, "request_id": request_id, "request": {"subtype": subtype, **payload}}) + "\n")
        try:
            await answered.wait()
        except asyncio.CancelledError:
            with suppress(Exception):
                await asyncio.shield(query.transport.write(json.dumps({"type": CONTROL_CANCEL, "request_id": request_id}) + "\n"))
            raise
        result = query.pending_control_results.get(request_id)
        if isinstance(result, Exception):
            raise result
        response = (result or {}).get("response")
        return response if isinstance(response, dict) else {}
    finally:
        query.pending_control_responses.pop(request_id, None)
        query.pending_control_results.pop(request_id, None)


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
                    yield lifted(message)
        finally:
            for task in list(self._pending.values()):
                task.cancel()

    async def ask(self, subtype: str, timeout: float, **payload) -> dict | None:
        """A control request this host sends the CLI, and its answer; None on an error or no answer."""
        request_id = f"req_{subtype}_{uuid.uuid4().hex[:8]}"
        future = asyncio.get_running_loop().create_future()
        self._asked[request_id] = future
        request = {"subtype": subtype, **payload}
        try:
            await self._transport.write(json.dumps({"type": CONTROL_REQUEST, "request_id": request_id, "request": request}) + "\n")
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
