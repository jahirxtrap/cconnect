import asyncio
from contextlib import asynccontextmanager

import pytest

from services import network

HOME = {"wifi_radio": True, "wifi_ssid": "home", "interfaces": []}


class Wifi:
    def __init__(self, radio: bool, joins_alone: bool):
        self.radio, self.joins_alone = radio, joins_alone
        self.loop = asyncio.get_running_loop()
        self.ssid: str | None = None
        self.asked: list[str] = []
        self.changes: asyncio.Queue = asyncio.Queue()

    def turn_on(self, _enabled: bool) -> dict:
        self.radio = True
        if self.joins_alone:
            self.loop.call_soon_threadsafe(self.join)
        return {"ok": True}

    def join(self) -> None:
        self.ssid = "home"
        self.changes.put_nowait(None)

    def connect(self, ssid: str) -> dict:
        self.asked.append(ssid)
        return {"ok": True}

    @asynccontextmanager
    async def follow(self):
        yield self.changes


@pytest.mark.parametrize(("radio", "joins_alone", "asked"), [(False, True, []), (False, False, ["home"]), (True, False, ["home"])])
async def test_the_wifi_is_joined_by_hand_only_when_it_does_not_come_back(monkeypatch, radio, joins_alone, asked):
    wifi = Wifi(radio, joins_alone)
    monkeypatch.setattr(network, "wifi_radio_state", lambda: wifi.radio)
    monkeypatch.setattr(network, "wifi_set_radio", wifi.turn_on)
    monkeypatch.setattr(network, "wifi_current", lambda: wifi.ssid)
    monkeypatch.setattr(network, "wifi_connect", wifi.connect)
    monkeypatch.setattr(network, "connectivity_changes", wifi.follow)
    monkeypatch.setattr(network, "_AUTOCONNECT_TIMEOUT", 0.2)
    await network._restore_state(HOME)
    assert (wifi.radio, wifi.asked) == (True, asked)
