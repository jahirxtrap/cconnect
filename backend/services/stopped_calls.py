import re
from typing import Optional

INTERRUPTED = "interrupted"
DENIED = "denied"

_REJECTED = re.compile(r"The user doesn't want to (?:proceed with this tool use|take this action right now)\.")
_SAID_WHY = "the user said:"
_CUT_SHORT = re.compile(r"Still running when the code stopped|\[Tool call interrupted|Interrupted\Z")
_REFUSED = re.compile(r"Permission (?:for|to use) [^\n]*?(?:denied|not settled)|Claude requested permissions ")


def cause(text: str) -> Optional[str]:
    text = text.strip()
    if _REJECTED.match(text):
        return DENIED if _SAID_WHY in text else INTERRUPTED
    if _CUT_SHORT.match(text):
        return INTERRUPTED
    return DENIED if _REFUSED.match(text) else None


def failure(stopped: Optional[str]) -> dict:
    return {"is_error": True, **({"stopped": stopped} if stopped else {})}
