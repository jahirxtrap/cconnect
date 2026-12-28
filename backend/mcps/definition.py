import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from claude_agent_sdk import SdkMcpTool, tool

from services import tool_calls

SERVER = "cconnect"
TOOL_PREFIX = f"mcp__{SERVER}__"
ASKS_FIRST = "asks_first"
ANSWER = "answer"
_CALL_SECONDS = 10.0
_answers: dict[str, dict] = {}


@dataclass(frozen=True)
class Definition:
    name: str
    description: str
    schema: dict = field(default_factory=dict)
    eager: bool = False
    guide: bool = False
    configurable: bool = True
    terminal: Callable[[dict, str, str], str | None] | None = None
    files: Callable[[dict, str, str], list[dict]] | None = None
    files_only: bool = False
    standalone: bool = False
    row: str | None = None
    shown: Callable[[dict], dict] | None = None
    asks: Callable[[dict], dict] | None = None

    def __call__(self, handler: Callable[[dict], Awaitable[dict]]) -> SdkMcpTool:
        return tool(self.name, self.description, self.schema)(handler)

    async def call_id(self, args: dict) -> str | None:
        return await tool_calls.claim(f"{TOOL_PREFIX}{self.name}", args, _CALL_SECONDS)


def with_answer(args: dict, answer: dict) -> dict:
    token = uuid.uuid4().hex
    _answers[token] = answer
    return {**args, ANSWER: token}


def answer_of(args: dict) -> dict | None:
    token = args.get(ANSWER)
    return _answers.pop(token, None) if isinstance(token, str) else None


def reply(text: str, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], **({"is_error": True} if error else {})}
