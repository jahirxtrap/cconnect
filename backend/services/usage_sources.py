"""What the usage of this machine's chats went to, as the CLI adds it up from their transcripts."""

import asyncio
from collections.abc import Callable
from typing import Any

from loguru import logger

from core.config import DEFAULT_CWD
from services import accounts, claude_assets, control_requests

_TIMEOUT = 180.0
_SPANS = ("day", "week")
_KINDS = ("models", "mcp_servers", "plugins", "skills", "agents")

_reading: asyncio.Task | None = None


def _shares(rows: Any, label: Callable[[str], str]) -> list[dict]:
    return [
        {"key": row["name"], "label": label(row["name"]), "percent": float(row["pct"])}
        for row in (rows if isinstance(rows, list) else [])
        if isinstance(row, dict) and isinstance(row.get("name"), str) and isinstance(row.get("pct"), (int, float))
    ]


def _sources(span: Any) -> dict[str, list[dict]]:
    found = span if isinstance(span, dict) else {}
    return {kind: _shares(found.get(kind), claude_assets.mcp_label if kind == "mcp_servers" else str) for kind in _KINDS}


def _planned_account() -> str | None:
    """An account on a Claude plan, the only kind the CLI adds the sources up for."""
    planned = [item["id"] for item in accounts.list_accounts() if item["logged_in"] and not item["provider"]]
    default = accounts.default_account()
    return default if default in planned else next(iter(planned), None)


async def _read() -> dict | None:
    account = _planned_account()
    if account is None:
        return None
    try:
        answer = await control_requests.ask_once(DEFAULT_CWD, {"subtype": "get_usage"}, _TIMEOUT, env=accounts.env_for(account))
    except Exception as exc:
        logger.warning(f"usage sources unavailable: {type(exc).__name__}: {exc}")
        return None
    spans = answer.get("behaviors")
    return {span: _sources(spans.get(span)) for span in _SPANS} if isinstance(spans, dict) else None


async def read() -> dict | None:
    """The sources over the last day and week, one CLI adding them up however many ask at once."""
    global _reading
    if _reading is None or _reading.done():
        _reading = asyncio.create_task(_read())
    return await asyncio.shield(_reading)
