"""The calls a live chat has in progress, followed from its own events."""

from collections.abc import Container

from services.sessions import AGENT_LAUNCHED

STARTS = frozenset({"tool_use", "file_change", "agent", "program"})
FOLLOWED = STARTS | {"tool_result", "agent_result", "done", "interrupted"}


class LiveCalls:
    """Each call the CLI runs or holds until its turn comes, with the call that made it."""

    def __init__(self):
        self._waiting: dict[str, bool] = {}
        self._parents: dict[str, str | None] = {}
        self._ended: set[str] = set()

    def event(self) -> dict:
        return {
            "type": "calls",
            "running": [call for call, waiting in self._waiting.items() if not waiting],
            "waiting": [call for call, waiting in self._waiting.items() if waiting],
        }

    def started(self, call: str) -> bool:
        """Records that a held call runs now, and whether it was held."""
        held = self._waiting.get(call, False)
        if held:
            self._waiting[call] = False
        return held

    def unanswered(self, call: str) -> bool:
        return call in self._waiting

    def follow(self, event: dict, waiting: bool, background: Container[str]) -> bool:
        """Takes in one event of the chat, and says whether the calls changed."""
        kind = event.get("type")
        if kind not in FOLLOWED:
            return False
        before = dict(self._waiting)
        if kind in STARTS:
            self._start(event.get("id"), event.get("parent"), waiting)
        elif kind == "tool_result":
            call = event.get("tool_use_id")
            self._end(call, keeps_working=call in background)
        elif kind == "agent_result":
            self._end(event.get("id"), keeps_working=event.get("status") == AGENT_LAUNCHED)
        else:
            self._end_turn(background)
        return self._waiting != before

    def _start(self, call: str | None, parent: str | None, waiting: bool) -> None:
        if call and call not in self._ended:
            self._waiting[call] = waiting
            self._parents[call] = parent

    def _end(self, call: str | None, keeps_working: bool) -> None:
        if not call:
            return
        self._ended.add(call)
        self._waiting.pop(call, None)
        if keeps_working:
            return
        gone = {call}
        for made, parent in self._parents.items():
            if parent in gone:
                gone.add(made)
                self._waiting.pop(made, None)

    def _end_turn(self, background: Container[str]) -> None:
        kept = {call for call in self._parents if call in background}
        for call, parent in self._parents.items():
            if parent in kept or parent in background:
                kept.add(call)
        self._waiting = {call: waiting for call, waiting in self._waiting.items() if call in kept}
        self._parents = {call: parent for call, parent in self._parents.items() if call in kept}
        self._ended &= kept
