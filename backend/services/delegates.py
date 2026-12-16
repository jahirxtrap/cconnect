"""What a chat can hand a task to: the agents and the accounts the user offers Claude."""

import re
from typing import Any, Optional

from services import accounts, agents

TOOL = "delegate"
TOOL_ID = f"mcp__cconnect__{TOOL}"
TASK_TOKEN = "{task}"
MODEL_TOKEN = "{model}"
ACCOUNT = "account"
ACCOUNT_PREFIX = "account:"

_NAME_GAPS = re.compile(r"[\W_]+")


def _agent(agent: dict) -> dict:
    return {**agent, "kind": agent["protocol"], "description": agent["purpose"] or agent["description"]}


def _account(account: dict) -> dict:
    return {
        "id": f"{ACCOUNT_PREFIX}{account['id']}",
        "name": account["label"],
        "kind": ACCOUNT,
        "account": account["id"],
        "provider": account["provider"] is not None,
        "description": account["purpose"],
    }


def destinations() -> list[dict]:
    return [
        *map(_agent, agents.enabled()),
        *(_account(account) for account in accounts.list_accounts() if account["delegate"]),
    ]


def _plain(name: str) -> str:
    return _NAME_GAPS.sub("", name).casefold()


def _pick(wanted: str, entries: list[dict]) -> Optional[dict]:
    """The entry with that id, or the only one that goes by that name."""
    exact = next((entry for entry in entries if entry["id"] == wanted), None)
    name = _plain(wanted)
    named = [entry for entry in entries if name and _plain(entry["name"]) == name]
    return exact or (named[0] if len(named) == 1 else None)


def find(wanted: str) -> Optional[dict]:
    return _pick(wanted, destinations())


def _known(wanted: str) -> Optional[dict]:
    return _pick(wanted, [*map(_agent, agents.load()), *map(_account, accounts.list_accounts())])


def names() -> tuple:
    return (
        tuple((agent["id"], agent.get("name")) for agent in agents.load()),
        tuple((item["id"], item["label"], item["provider"] is not None) for item in accounts.list_accounts()),
    )


def _destination(raw_input: Any) -> str:
    return str(raw_input.get("destination") or "") if isinstance(raw_input, dict) else ""


def label_of(raw_input: Any) -> tuple[Optional[str], Optional[str]]:
    if not isinstance(raw_input, dict):
        return None, None
    if raw_input.get("action") == "register":
        line = " ".join([str(raw_input.get("command") or ""), *map(str, raw_input.get("args") or [])]).strip()
        return raw_input.get("name") or None, line or None
    wanted = _destination(raw_input)
    found = _known(wanted)
    return (found["name"] if found else wanted) or None, raw_input.get("task")


def agent_of(raw_input: Any) -> Optional[str]:
    wanted = _destination(raw_input)
    found = _known(wanted)
    ident = found["id"] if found else wanted
    return ident if ident and not ident.startswith(ACCOUNT_PREFIX) else None


def account_of(raw_input: Any) -> Optional[dict]:
    found = _known(_destination(raw_input))
    return {"provider": found["provider"]} if found and found["kind"] == ACCOUNT else None
