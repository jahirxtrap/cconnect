from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

from claude_agent_sdk import SdkMcpTool, tool

from services import tool_calls

SERVER = "cconnect"
TOOL_PREFIX = f"mcp__{SERVER}__"
_CALL_SECONDS = 10.0


@dataclass(frozen=True)
class Definition:
    name: str
    description: str
    schema: dict = field(default_factory=dict)
    eager: bool = False
    guide: bool = False
    configurable: bool = True
    terminal: Optional[Callable[[dict, str, str], Optional[str]]] = None
    files: Optional[Callable[[dict, str, str], list[dict]]] = None
    files_only: bool = False
    standalone: bool = False
    row: Optional[str] = None
    shown: Optional[Callable[[dict], dict]] = None

    def __call__(self, handler: Callable[[dict], Awaitable[dict]]) -> SdkMcpTool:
        return tool(self.name, self.description, self.schema)(handler)

    async def call_id(self, args: dict) -> Optional[str]:
        return await tool_calls.claim(f"{TOOL_PREFIX}{self.name}", args, _CALL_SECONDS)


def reply(text: str, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], **({"is_error": True} if error else {})}
