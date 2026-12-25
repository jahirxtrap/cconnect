"""What a file is by its first bytes, told by the table the app is built with too."""

import json
import re
from pathlib import PurePath
from typing import Any, Optional

from core.paths import FILE_CONTENTS_FILE

HEAD_BYTES = 4096
ARCHIVE = "archive"

_TABLE: dict[str, Any] = json.loads(FILE_CONTENTS_FILE.read_text(encoding="utf-8"))
_AMBIGUOUS = frozenset(_TABLE["ambiguous"])
_SIGNATURES = [(sign["kind"], re.compile(sign["mark"]), sign.get("extension")) for sign in _TABLE["signatures"]]


def _extension(name: str) -> str:
    return PurePath(name).suffix[1:].lower()


def is_ambiguous(name: str) -> bool:
    """Whether several formats share the extension of a name."""
    return _extension(name) in _AMBIGUOUS


def told_by(head: bytes, name: str) -> Optional[str]:
    """What the first bytes of a file say it is, None when they say nothing."""
    signs = head[:HEAD_BYTES].decode("latin-1")
    extension = _extension(name)
    return next((kind for kind, mark, only in _SIGNATURES if only in (None, extension) and mark.match(signs)), None)
