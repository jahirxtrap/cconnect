from pathlib import Path
from typing import Any, Optional

from mcps import databases
from services import project_files, workflows

FINDINGS = "ReportFindings"
OWN_ROWS = frozenset({FINDINGS, workflows.TOOL})
_FINDING_TEXTS = ("file", "summary", "failure_scenario", "severity", "verdict", "outcome")


def _finding(raw: dict) -> dict:
    line = raw.get("line")
    return {
        **{key: raw[key] if isinstance(raw.get(key), str) and raw[key] else None for key in _FINDING_TEXTS},
        "line": line if isinstance(line, int) and line > 0 else None,
    }


def _findings(raw: Any, cwd: Optional[str]) -> list[dict]:
    listed = raw.get("findings") if isinstance(raw, dict) else None
    findings = [_finding(item) for item in listed if isinstance(item, dict)] if isinstance(listed, list) else []
    relative = {item["file"] for item in findings if item["file"] and not Path(item["file"]).is_absolute()}
    base = project_files.base_holding(Path(cwd), sorted(relative)) if cwd and relative else None
    return [{**item, "file": str(base / item["file"])} if base and item["file"] in relative else item for item in findings]


def of_call(name: str, raw: Any, cwd: Optional[str]) -> dict:
    return {"findings": _findings(raw, cwd)} if name == FINDINGS else databases.query_view(name, raw)


def mode(name: str, wanted: str) -> str:
    return "full" if name == FINDINGS else databases.tool_mode(name, wanted)
