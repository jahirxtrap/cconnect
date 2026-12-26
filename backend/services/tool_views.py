from typing import Any

from mcps import databases
from services import workflows

FINDINGS = "ReportFindings"
OWN_ROWS = frozenset({FINDINGS, workflows.TOOL})
_FINDING_TEXTS = ("file", "summary", "failure_scenario", "severity", "verdict", "outcome")


def _finding(raw: dict) -> dict:
    line = raw.get("line")
    return {
        **{key: raw[key] if isinstance(raw.get(key), str) and raw[key] else None for key in _FINDING_TEXTS},
        "line": line if isinstance(line, int) and line > 0 else None,
    }


def _findings(raw: Any) -> list[dict]:
    listed = raw.get("findings") if isinstance(raw, dict) else None
    return [_finding(item) for item in listed if isinstance(item, dict)] if isinstance(listed, list) else []


def of_call(name: str, raw: Any) -> dict:
    return {"findings": _findings(raw)} if name == FINDINGS else databases.query_view(name, raw)


def mode(name: str, wanted: str) -> str:
    return "full" if name == FINDINGS else databases.tool_mode(name, wanted)
