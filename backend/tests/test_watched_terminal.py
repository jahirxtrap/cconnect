import asyncio

import pytest

from services import terminal


class _Idle:
    pid = None

    def __init__(self):
        self.ended = asyncio.Event()
        self.loop = asyncio.get_running_loop()

    def read(self, *_):
        asyncio.run_coroutine_threadsafe(self.ended.wait(), self.loop).result()
        raise EOFError

    def terminate(self, force=False):
        self.ended.set()

    def wait(self):
        return 0


@pytest.fixture
def opened(monkeypatch):
    monkeypatch.setattr(terminal, "_FIRST_VIEWER_SECONDS", 0.05)
    return lambda show: show(terminal.remote("log", ["log"], _Idle()))["id"]


async def test_a_watched_terminal_stays_off_the_list_and_closes_with_its_viewer(opened):
    ident = opened(terminal.watched)
    assert ident not in [row["id"] for row in terminal.listing()]
    _, queue = terminal.get(ident).attach(80, 24)
    await asyncio.sleep(0.15)
    assert terminal.get(ident) is not None
    terminal.get(ident).detach(queue)
    await asyncio.sleep(0.05)
    assert terminal.get(ident) is None


async def test_a_watched_terminal_nobody_opens_closes_alone(opened):
    ident = opened(terminal.watched)
    await asyncio.sleep(0.15)
    assert terminal.get(ident) is None


async def test_a_listed_terminal_outlives_its_viewer(opened):
    ident = opened(terminal.listed)
    _, queue = terminal.get(ident).attach(80, 24)
    terminal.get(ident).detach(queue)
    await asyncio.sleep(0.15)
    assert ident in [row["id"] for row in terminal.listing()]
    assert terminal.close(ident)
