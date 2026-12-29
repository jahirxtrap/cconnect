"""References to files outside the shared folder: a sidecar with the real path, never a copy."""

import json
import re
import time
from pathlib import Path

SUFFIX = ".ccref"
_MARK = re.compile(re.escape(SUFFIX), re.IGNORECASE)


def is_link(name: str) -> bool:
    return name.lower().endswith(SUFFIX) and bool(name[: -len(SUFFIX)].strip(" ."))


def visible_name(name: str) -> str:
    return name[: -len(SUFFIX)] if is_link(name) else name


def plain_name(name: str) -> str:
    """A name that came from outside without the mark of a reference anywhere in it."""
    while _MARK.search(name):
        name = _MARK.sub("", name)
    return name or "_"


def link_name(name: str) -> str:
    return f"{name}{SUFFIX}"


def target_of(path: Path) -> Path | None:
    """The file a reference points at, straight from its own text."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    target = data.get("target") if isinstance(data, dict) else None
    return Path(target) if isinstance(target, str) and target.strip() else None


def write(path: Path, target: Path) -> None:
    body = {"target": str(target), "created": int(time.time())}
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
