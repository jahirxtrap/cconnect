"""Which chats are working with a shared device or terminal, for as long as they keep working."""

from collections.abc import Callable

from services.chat_list import BUSY_ACTIVITIES
from services.chat_list import hub as chats

DEVICE = "device"
TERMINAL = "terminal"
BROWSER = "browser"


def quoted(titles: list[str]) -> str:
    return ", ".join(f'"{title}"' for title in titles)


def in_use(titles: list[str], thing: str, check: str) -> str:
    """What a tool answers instead of acting while other chats work with the same thing."""
    who = f"Another chat, {quoted(titles)}, is" if len(titles) == 1 else f"Other chats, {quoted(titles)}, are"
    return (
        f"{who} working with this {thing} right now, so this was not done. {check} first, to be sure you won't undo"
        " what that chat is doing; if it is free, run this again and it goes ahead."
    )


class Claims:
    def __init__(self) -> None:
        self._holders: dict[tuple[str, str], dict[str, None]] = {}
        self._told: set[tuple[str, str, str, str]] = set()
        self._watchers: dict[str, list[Callable[[], None]]] = {}

    def watch(self, kind: str, callback: Callable[[], None]) -> None:
        self._watchers.setdefault(kind, []).append(callback)

    def _changed(self, kinds: set[str]) -> None:
        for kind in kinds:
            for callback in self._watchers.get(kind, ()):
                callback()

    def holders(self, kind: str, target: str, besides: str | None = None) -> list[str]:
        """The chats working with it right now, the one asking left out."""
        return [
            session
            for session in self._holders.get((kind, target), {})
            if session != besides and chats.activity_of(session) in BUSY_ACTIVITIES
        ]

    def titles(self, kind: str, target: str, besides: str | None = None) -> list[str]:
        return [chats.label_of(session) for session in self.holders(kind, target, besides)]

    def take(self, kind: str, target: str, session: str | None) -> list[str]:
        """Joins this chat to it, unless other chats it was not yet told about are working with it."""
        if not session:
            return []
        fresh = [other for other in self.holders(kind, target, session) if (kind, target, session, other) not in self._told]
        if fresh:
            self._told.update((kind, target, session, other) for other in fresh)
            return [chats.label_of(other) for other in fresh]
        holders = self._holders.setdefault((kind, target), {})
        if session not in holders:
            holders[session] = None
            self._changed({kind})
        return []

    def rested(self, session: str) -> None:
        """Lets go of everything a chat was working with, once it stops working."""
        held = [key for key, holders in self._holders.items() if session in holders]
        for key in held:
            del self._holders[key][session]
        self._holders = {key: holders for key, holders in self._holders.items() if holders}
        kinds = {kind for kind, _target in held}
        self._told = {told for told in self._told if session not in told[2:]}
        self._changed(kinds)


claims = Claims()
