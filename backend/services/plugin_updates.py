"""The plugin updates in flight: one CLI command at a time, each plugin's state pushed to every client."""

import asyncio
from collections.abc import Callable

from services import claude_assets, claude_manage

QUEUED = "queued"
UPDATING = "updating"
FAILED = "failed"
UPDATE = claude_manage.UPDATE
_PENDING = (QUEUED, UPDATING)


def _finished(plugin: str, result: dict, held: bool) -> dict:
    done = bool(result.get("ok"))
    return {"plugin": plugin, "ok": done, "held": held and done, "changed": done and bool(result.get("changed", True))}


class Updates:
    def __init__(self) -> None:
        self._states: dict[str, dict] = {}
        self._waiting: list[str] = []
        self._outcomes: dict[str, list[asyncio.Future]] = {}
        self._worker: asyncio.Task | None = None
        self._batch: set[str] = set()
        self._batched: list[tuple[str, dict]] = []
        self._batch_changed = False
        self._closings: list[asyncio.Future] = []
        self._refreshes: dict[object, tuple[list[str], str]] = {}
        self.lock = asyncio.Lock()

    def snapshot(self) -> dict[str, dict]:
        return {plugin: dict(state) for plugin, state in self._states.items()}

    def markets(self) -> dict[str, dict]:
        states: dict[str, dict] = {}
        for names, status in self._refreshes.values():
            for name in names:
                if states.get(name, {}).get("status") != UPDATING:
                    states[name] = {"status": status, "message": ""}
        return states

    def _announce(self, finished: list[dict] | None = None) -> None:
        from services import chat_list

        chat_list.hub.publish([{
            "type": "plugin_updates",
            "updates": self.snapshot(),
            "marketplace_updates": self.markets(),
            "finished": finished or [],
        }])

    async def _refresh(self, names: list[str], run: Callable[[], dict]) -> dict:
        call = object()
        self._refreshes[call] = (names, QUEUED)
        self._announce()
        try:
            async with self.lock:
                self._refreshes[call] = (names, UPDATING)
                self._announce()
                return await asyncio.to_thread(run)
        finally:
            del self._refreshes[call]
            self._announce()

    def enqueue(self, plugin: str) -> dict[str, dict]:
        if self._states.get(plugin, {}).get("status") not in _PENDING:
            self._states[plugin] = {"status": QUEUED, "message": ""}
            self._waiting.append(plugin)
            if self._worker is None or self._worker.done():
                self._worker = asyncio.create_task(self._drain())
            self._announce()
        return self.snapshot()

    def _awaited(self, plugins: list[str]) -> dict[str, asyncio.Future]:
        loop = asyncio.get_running_loop()
        waits = {plugin: loop.create_future() for plugin in plugins}
        for plugin, outcome in waits.items():
            self._outcomes.setdefault(plugin, []).append(outcome)
        return waits

    async def run(self, plugins: list[str]) -> dict[str, dict]:
        waits = self._awaited(plugins)
        for plugin in plugins:
            self.enqueue(plugin)
        return {plugin: await outcome for plugin, outcome in waits.items()}

    async def update_all(self, wait: bool = False) -> dict:
        """Update every installed plugin as its own update would, in one batch; chats reload once."""
        installed = await asyncio.to_thread(claude_assets.list_plugins)
        plugins = [claude_assets.plugin_id(plugin) for plugin in installed if not plugin.get("local")]
        fresh = [plugin for plugin in plugins if self._states.get(plugin, {}).get("status") not in _PENDING]
        waits = self._awaited(plugins) if wait else {}
        closing = asyncio.get_running_loop().create_future() if wait and fresh else None
        if closing is not None:
            self._closings.append(closing)
        self._batch.update(fresh)
        for plugin in fresh:
            self.enqueue(plugin)
        summary = {"ok": True, "message": "", "plugins": fresh, "updates": self.snapshot()}
        if not wait:
            return summary
        results = {plugin: await outcome for plugin, outcome in waits.items()}
        held = await closing if closing is not None else 0
        return {**summary, "results": results, "held": held > 0}

    async def refresh_marketplaces(self) -> dict:
        names = [market["name"] for market in claude_assets.list_marketplaces()]
        return await self._refresh(names, claude_manage.update_marketplaces)

    def forget(self, plugin: str) -> None:
        if self._states.get(plugin, {}).get("status") == FAILED:
            del self._states[plugin]
            self._announce()

    async def act(self, action: str, plugin: str) -> dict:
        self.forget(plugin)
        async with self.lock:
            result = await asyncio.to_thread(claude_manage.plugin_action, action, plugin)
        return await claude_manage.after_plugin_action(action, plugin, result)

    async def marketplace(self, action: str, target: str) -> dict:
        if action == UPDATE:
            return await self._refresh([target], lambda: claude_manage.marketplace_action(action, target))
        async with self.lock:
            return await asyncio.to_thread(claude_manage.marketplace_action, action, target)

    async def _close_batch(self) -> None:
        held = (await claude_manage.reload_plugins(False))["held"] if self._batch_changed else 0
        finished = [_finished(plugin, result, held > 0) for plugin, result in self._batched]
        self._batched = []
        self._batch_changed = False
        self._announce(finished)
        closings, self._closings = self._closings, []
        for closing in closings:
            closing.set_result(held)

    async def _drain(self) -> None:
        while self._waiting:
            plugin = self._waiting.pop(0)
            batched = plugin in self._batch
            self._states[plugin] = {"status": UPDATING, "message": ""}
            self._announce()
            async with self.lock:
                result = await asyncio.to_thread(claude_manage.plugin_action, UPDATE, plugin)
            if batched:
                self._batch_changed |= bool(result.get("ok") and result.get("changed", True))
            else:
                result = await claude_manage.after_plugin_action(UPDATE, plugin, result)
            for outcome in self._outcomes.pop(plugin, []):
                outcome.set_result(result)
            if result.get("ok"):
                del self._states[plugin]
            else:
                self._states[plugin] = {"status": FAILED, "message": result.get("message") or ""}
            if not batched:
                self._announce([_finished(plugin, result, bool(result.get("held")))] if result.get("ok") else None)
                continue
            self._batch.discard(plugin)
            self._batched.append((plugin, result))
            if self._batch:
                self._announce()
            else:
                await self._close_batch()


updates = Updates()
