"""What a message says about its thinking: which blocks go on with it, and its tokens."""

from typing import Optional

THINKING = "thinking"


def reported_tokens(usage: Optional[dict]) -> Optional[int]:
    """The final thinking count the API reported, more exact than the live estimate."""
    tokens = ((usage or {}).get("output_tokens_details") or {}).get("thinking_tokens")
    return tokens if isinstance(tokens, int) and tokens > 0 else None


class Thoughts:
    """Tells a thinking block that goes on with the one right before it in its message."""

    def __init__(self) -> None:
        self._open: set[Optional[str]] = set()

    def goes_on(self, message_id: Optional[str], kind: Optional[str]) -> bool:
        if kind != THINKING:
            self._open.discard(message_id)
            return False
        goes_on = message_id in self._open
        self._open.add(message_id)
        return goes_on
