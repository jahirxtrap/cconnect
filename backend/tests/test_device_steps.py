from types import SimpleNamespace

import pytest

from mcps import devices as device_tools_mcp
from services import adb, device_tools, devices, screen_elements
from services.screen_elements import Element


def _element(text: str, left: int = 0) -> Element:
    return Element("Button", text, "", "", left, 0, left + 10, 20, ("clickable",), 0)


@pytest.fixture
def phone(monkeypatch):
    state = SimpleNamespace(screens=[[_element("Wi-Fi")]], commands=[], read=0)

    async def ready():
        return None

    async def elements(serial):
        shown = state.screens[min(state.read, len(state.screens) - 1)]
        state.read += 1
        if isinstance(shown, Exception):
            raise shown
        return shown

    async def shell(serial, command, timeout=None):
        state.commands.append(command)
        return ""

    async def screenshot(serial):
        return b"picture"

    monkeypatch.setattr(device_tools_mcp.hub, "ready", ready)
    monkeypatch.setattr(device_tools_mcp.hub, "ready_device", lambda serial: {"serial": serial})
    monkeypatch.setattr(device_tools_mcp.iphones, "owns", lambda serial: False)
    monkeypatch.setattr(device_tools, "adb_path", lambda: "adb")
    monkeypatch.setattr(screen_elements, "elements", elements)
    monkeypatch.setattr(devices, "screenshot", screenshot)
    monkeypatch.setattr(adb, "shell", shell)
    return state


async def _input(steps: list[dict], **more) -> dict:
    tools = {tool.name: tool for tool in device_tools_mcp.make_tools({"capabilities": ["devices"]})}
    return await tools["device_input"].handler({"serial": "phone", "steps": steps, **more})


async def test_steps_run_in_order_and_the_screen_closes_the_answer(phone):
    phone.screens = [[_element("Wi-Fi", 100)], [_element("Loading")], [_element("Connected")]]
    done = await _input(
        [{"action": "tap", "target": "wi-fi"}, {"action": "wait", "target": "Connected"}, {"action": "text", "text": "two pears"}],
        ui=True, screenshot=True,
    )
    assert phone.commands == ["input tap 105 10", "input text two%spears"]
    text, picture = done["content"]
    assert text["text"].splitlines()[:3] == ["Tapped (105, 10).", "'Connected' is on the screen.", "Typed 'two pears'."]
    assert '"Connected"' in text["text"] and picture["type"] == "image"
    assert "is_error" not in done


async def test_a_step_that_cannot_be_done_stops_the_ones_after_it(phone):
    done = await _input([{"action": "key", "key": "home"}, {"action": "tap", "target": "Nowhere"}, {"action": "key", "key": "back"}])
    assert phone.commands == ["input keyevent KEYCODE_HOME"]
    assert done["is_error"] and "Step 2 of 3" in done["content"][0]["text"]
    alone = await _input([{"action": "tap", "target": "Nowhere"}])
    assert "Step" not in alone["content"][0]["text"]


async def test_waiting_ends_when_the_element_goes_or_the_time_does(phone):
    moving = devices.DeviceError(screen_elements.UI_FAILED, "could not get idle state")
    phone.screens = [moving, [_element("Loading")], []]
    assert "is_error" not in await _input([{"action": "wait", "target": "Loading"}])
    assert "gone" in (await _input([{"action": "wait", "target": "Loading", "gone": True}]))["content"][0]["text"]
    late = await _input([{"action": "wait", "target": "Loading", "seconds": 0.01}])
    assert late["is_error"] and "did not show" in late["content"][0]["text"]


def test_the_row_reads_as_what_is_done():
    steps = [{"action": "tap", "target": "Wi-Fi"}, {"action": "swipe", "x": 1, "y": 2, "x2": 3, "y2": 4}, {"action": "wait", "seconds": 2}]
    assert device_tools_mcp.DEVICE_INPUT.shown({"serial": "phone", "steps": steps}) == {
        "steps": "tap Wi-Fi, swipe 1,2 to 3,4, wait 2 s", "serial": "phone",
    }
    hidden = {"action": "text", "text": "what is typed", "target": "something else", "key": "home"}
    assert device_tools_mcp.DEVICE_INPUT.shown({"steps": [hidden]}) == {"steps": "text what is typed"}
