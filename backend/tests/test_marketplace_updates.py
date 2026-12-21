import asyncio
import threading

from services import claude_assets, claude_manage, plugin_updates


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


def _installed(monkeypatch) -> None:
    def refreshed() -> dict:
        raise AssertionError("update all must not refresh the marketplaces")

    plugins = [{"id": "a"}, {"id": "b", "latest": "2"}, {"id": "c"}, {"id": "own", "local": True}]
    monkeypatch.setattr(claude_assets, "list_plugins", lambda: plugins)
    monkeypatch.setattr(claude_assets, "plugin_id", lambda plugin: plugin["id"])
    monkeypatch.setattr(claude_manage, "update_marketplaces", refreshed)


async def test_update_all_queues_every_installed_plugin_but_local_ones(monkeypatch):
    updates = plugin_updates.Updates()
    monkeypatch.setattr(updates, "_announce", lambda finished=None: None)
    _installed(monkeypatch)
    queued: list[str] = []
    monkeypatch.setattr(updates, "enqueue", queued.append)
    summary = await updates.update_all()
    assert queued == ["a", "b", "c"]
    assert summary["plugins"] == ["a", "b", "c"]


async def test_a_batch_ends_once_saying_which_plugins_changed(monkeypatch):
    updates = plugin_updates.Updates()
    finished: list[list[dict]] = []
    monkeypatch.setattr(updates, "_announce", lambda done=None: done and finished.append(done))
    _installed(monkeypatch)
    monkeypatch.setattr(claude_manage, "plugin_action", lambda action, plugin: {"ok": plugin != "c", "changed": plugin == "a"})
    reloads: list[bool] = []

    async def reload(force: bool) -> dict:
        reloads.append(force)
        return {"held": 0}

    monkeypatch.setattr(claude_manage, "reload_plugins", reload)
    done = await updates.update_all(wait=True)
    assert finished == [[
        {"plugin": "a", "ok": True, "held": False, "changed": True},
        {"plugin": "b", "ok": True, "held": False, "changed": False},
        {"plugin": "c", "ok": False, "held": False, "changed": False},
    ]]
    assert reloads == [False]
    assert set(done["results"]) == {"a", "b", "c"}


async def test_refreshing_marketplaces_marks_each_one_until_it_ends(monkeypatch):
    updates = plugin_updates.Updates()
    monkeypatch.setattr(updates, "_announce", lambda finished=None: None)
    release = threading.Event()
    monkeypatch.setattr(claude_assets, "list_marketplaces", lambda: [{"name": "x"}, {"name": "y"}])
    monkeypatch.setattr(claude_manage, "update_marketplaces", lambda: release.wait(5) and {"ok": True})
    running = asyncio.create_task(updates.refresh_marketplaces())
    await _until(lambda: _status(updates) == {"x": "updating", "y": "updating"})
    release.set()
    assert await running == {"ok": True}
    assert updates.markets() == {}
