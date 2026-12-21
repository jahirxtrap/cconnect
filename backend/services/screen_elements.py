"""What a device's screen holds, as the elements a person sees and can touch."""

import re
from typing import Any, NamedTuple
from xml.etree import ElementTree

from services import adb, wda
from services.devices import DeviceError
from services.iphones import iphones

UI_FAILED = "ui"

_DUMP = "uiautomator dump /dev/tty"
_END = b"</hierarchy>"
_BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
_ANDROID_STATES = ("checked", "selected", "focused", "scrollable", "clickable", "long-clickable", "password")
_TOUCHABLE = frozenset({"clickable", "long-clickable", "scrollable", "checkable"})
_ID_MARK = ":id/"
_IOS_PREFIX = "XCUIElementType"
_IOS_TOUCHABLE = frozenset({"Button", "Cell", "Link", "Switch", "Slider", "TextField", "SecureTextField", "SearchField", "TextView", "Key", "Tab"})
_IOS_STATES = {"isSelected": "selected", "hasFocus": "focused"}
_SOURCE_FORMAT = "json"


class Element(NamedTuple):
    kind: str
    text: str
    desc: str
    id: str
    left: int
    top: int
    right: int
    bottom: int
    states: tuple[str, ...]
    depth: int

    @property
    def centre(self) -> tuple[int, int]:
        return (self.left + self.right) // 2, (self.top + self.bottom) // 2

    @property
    def short_id(self) -> str:
        return self.id.split(_ID_MARK, 1)[-1]

    def names(self) -> tuple[str, ...]:
        return tuple(name.lower() for name in (self.text, self.desc, self.id, self.short_id) if name)


def _android(raw: bytes) -> list[Element]:
    end = raw.rfind(_END)
    if end < 0:
        raise DeviceError(UI_FAILED, raw.decode("utf-8", "replace").strip()[-500:] or "uiautomator answered nothing")
    found: list[Element] = []

    def visit(node: ElementTree.Element, depth: int) -> None:
        attrs = node.attrib
        bounds = _BOUNDS.fullmatch(attrs.get("bounds", ""))
        flags = {name for name in (*_ANDROID_STATES, "checkable") if attrs.get(name) == "true"}
        text, desc = attrs.get("text", "").strip(), attrs.get("content-desc", "").strip()
        shown = bounds is not None and int(bounds[3]) > int(bounds[1]) and int(bounds[4]) > int(bounds[2])
        useful = shown and bool(text or desc or flags & _TOUCHABLE)
        if useful:
            states = tuple(name for name in _ANDROID_STATES if name in flags) + (("disabled",) if attrs.get("enabled") == "false" else ())
            found.append(Element(
                attrs.get("class", "").rsplit(".", 1)[-1], text, desc, attrs.get("resource-id", ""),
                *(int(bounds[index]) for index in range(1, 5)), states, depth,
            ))
        for child in node:
            visit(child, depth + useful)

    visit(ElementTree.fromstring(raw[:end + len(_END)]), 0)
    return found


def _iphone(source: Any, scale: float) -> list[Element]:
    found: list[Element] = []

    def visit(node: Any, depth: int) -> None:
        if not isinstance(node, dict):
            return
        kind = str(node.get("type") or "").removeprefix(_IOS_PREFIX)
        rect = node.get("rect") if isinstance(node.get("rect"), dict) else {}
        left, top = round(float(rect.get("x") or 0) * scale), round(float(rect.get("y") or 0) * scale)
        right, bottom = left + round(float(rect.get("width") or 0) * scale), top + round(float(rect.get("height") or 0) * scale)
        label, value, name = (str(node.get(key) or "").strip() for key in ("label", "value", "name"))
        shown = right > left and bottom > top and node.get("isVisible") not in (False, "0")
        useful = shown and bool(label or value or kind in _IOS_TOUCHABLE)
        if useful:
            states = tuple(state for key, state in _IOS_STATES.items() if node.get(key) in (True, "1"))
            disabled = ("disabled",) if node.get("isEnabled") in (False, "0") else ()
            found.append(Element(kind, value or label, label if value else "", name if name != label else "", left, top, right, bottom, states + disabled, depth))
        for child in node.get("children") or []:
            visit(child, depth + useful)

    visit(source, 0)
    return found


async def elements(serial: str) -> list[Element]:
    """The elements on a device's screen now, in pixels of its screenshot."""
    if not iphones.owns(serial):
        return _android(await adb.exec_out(serial, _DUMP))

    async def read(control: wda.Wda, scale: float) -> list[Element]:
        return _iphone(await control.source(_SOURCE_FORMAT), scale)

    return await iphones.drive(serial, read)


def matching(found: list[Element], wanted: str) -> list[Element]:
    """The elements a text, content description or id names: the exact ones, else those that hold it."""
    needle = wanted.strip().lower()
    exact = [element for element in found if needle in element.names()]
    return exact or [element for element in found if any(needle in name for name in element.names())]
