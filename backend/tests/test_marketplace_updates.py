import asyncio
import threading

from services import claude_manage, plugin_updates


async def _until(check, seconds: float = 5) -> None:
    async with asyncio.timeout(seconds):
        while not check():
            await asyncio.sleep(0.01)


def _status(updates: plugin_updates.Updates) -> dict[str, str]:
    return {name: state["status"] for name, state in updates.markets().items()}


async def test_a_refresh_shows_until_it_ends_and_overlapping_ones_combine(monkeypatch):
    updates = plugin_updates.Updates()
    monkeypatch.setattr(updates, "_announce", lambda finished=None: None)
    first_done, second_done = threading.Event(), threading.Event()
    first = asyncio.create_task(updates._refresh(["a", "b"], lambda: first_done.wait(5) and {"ok": True}))
    await _until(lambda: _status(updates) == {"a": "updating", "b": "updating"})
    second = asyncio.create_task(updates._refresh(["b", "c"], lambda: second_done.wait(5) and {"ok": True}))
    await _until(lambda: _status(updates) == {"a": "updating", "b": "updating", "c": "queued"})
    first_done.set()
    assert await first == {"ok": True}
    await _until(lambda: _status(updates) == {"b": "updating", "c": "updating"})
    second_done.set()
    assert await second == {"ok": True}
    assert updates.markets() == {}


async def test_a_failed_refresh_leaves_no_state(monkeypatch):
    updates = plugin_updates.Updates()
    monkeypatch.setattr(updates, "_announce", lambda finished=None: None)

    def broken() -> dict:
        raise OSError("gone")

    try:
        await updates._refresh(["a"], broken)
    except OSError:
        pass
    assert updates.markets() == {}


async def test_only_updating_a_marketplace_marks_it(monkeypatch):
    updates = plugin_updates.Updates()
    announced = []
    monkeypatch.setattr(updates, "_announce", lambda finished=None: announced.append(updates.markets()))
    monkeypatch.setattr(claude_manage, "marketplace_action", lambda action, target: {"ok": True, "message": ""})
    await updates.marketplace("update", "official")
    assert {"official": {"status": "updating", "message": ""}} in announced
    assert updates.markets() == {}
    announced.clear()
    await updates.marketplace("remove", "official")
    assert announced == []
