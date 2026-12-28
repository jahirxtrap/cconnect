import asyncio
import base64
import shlex
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from core.failures import Failure
from mcps.definition import Definition, reply
from services import adb, attachments, device_tools, devices, emulator_catalog, screen_elements, wda
from services.devices import hub
from services.iphones import CONTROL, DEVELOPER, TOOLS, UNTRUSTED, NotIphone, iphones
from services.work_claims import DEVICE, claims, in_use, quoted

CAPABILITY = "devices"
GROUP = "devices"
GROUP_SUMMARY = "See and drive the Android devices, emulators and iPhones of the app's Devices panel."
PREFIX = "device_"
LIST = "device_list"
SCREENSHOT = "device_screenshot"
UI = "device_ui"
LOGCAT = "device_logcat"
INPUT = "device_input"
INSTALL = "device_install"
MANAGE = "device_manage"

TAP = "tap"
SWIPE = "swipe"
TEXT = "text"
KEY = "key"
WAIT = "wait"
INPUT_ACTIONS = [TAP, SWIPE, TEXT, KEY, WAIT]

PAIR = "pair"
CONNECT = "connect"
DISCONNECT = "disconnect"
FORGET = "forget"
RENAME = "rename"
START = "start"
STOP = "stop"
DUPLICATE = "duplicate"
DELETE = "delete"
INSTALL_TOOLS = "install_tools"
CATALOG = "catalog"
CREATE = "create"
ACTIONS = [PAIR, CONNECT, DISCONNECT, FORGET, RENAME, START, STOP, DUPLICATE, DELETE, CATALOG, CREATE, INSTALL_TOOLS]
LICENSE_TERMS = "https://developer.android.com/studio/terms"
GIGABYTE = 1024 ** 3

DEFAULT_LINES = 200
MAX_LINES = 2000
OUTPUT_TAIL = 8000
SHOT_SIDE = 1280
SWIPE_MILLIS = 300
WAIT_SECONDS = 10
MAX_WAIT = 120
KEYCODE_PREFIX = "KEYCODE_"
KEYS = {
    "back": "BACK",
    "home": "HOME",
    "recents": "APP_SWITCH",
    "power": "POWER",
    "volume_up": "VOLUME_UP",
    "volume_down": "VOLUME_DOWN",
    "enter": "ENTER",
    "tab": "TAB",
    "delete": "DEL",
    "escape": "ESCAPE",
}
STATES = {
    devices.READY: "authorized",
    devices.UNAUTHORIZED: "unauthorized, waiting for the prompt on the device to be accepted",
    devices.BOOTING: "still booting",
    UNTRUSTED: "waiting for Trust to be tapped on the iPhone",
    DEVELOPER: "Developer Mode is off on the iPhone (Settings, Privacy & Security)",
    CONTROL: "WebDriverAgent is not installed on the iPhone",
    TOOLS: f"the server lacks the iPhone tools; {MANAGE} with {INSTALL_TOOLS} downloads them",
}
PLATFORMS = {devices.ANDROID: "Android", devices.IOS: "iOS"}
IOS_KEYS = {"enter": "\n", "delete": "\b", "tab": "\t"}
IOS_BUTTONS = {"volume_up": wda.VOLUME_UP, "volume_down": wda.VOLUME_DOWN}


class InUse(Exception):
    """Other chats are working with the device this call would change."""


class NotDone(Exception):
    pass


FAILURES = (devices.DeviceError, device_tools.ToolsError, adb.AdbError, emulator_catalog.CatalogError)
INDENT = "  "

SERIAL = {"type": "string", "description": f"The device's serial, from {LIST}; left out when exactly one authorized device is connected."}

DEVICE_LIST = Definition(
    LIST,
    "The devices of the user's Devices panel, where they watch and drive each screen beside the chat; the same adb"
    " is on the PATH of your shell for anything else. A device holds the user's own apps and accounts, so touch"
    " only what the task needs, and never wipe, reset or lock one.\n\n"
    "It lists the Android phones, tablets and emulators adb sees from the server and the iPhones plugged into it or"
    " reached by address, each with its serial, name, system version, how it is connected, whether it is ready and"
    " which other chat is working with it, then the devices remembered from before that are not connected, and the"
    " emulators of the machine's SDK that are not running. Call it first, to know which serial to pass. To know"
    f" what a screen holds and where, read it with {UI}, which costs far less than a {SCREENSHOT}; take a picture"
    " when how it looks matters.",
    guide=True,
)

DEVICE_SCREENSHOT = Definition(
    SCREENSHOT,
    "A picture of a device's screen right now. Use it to check a layout or find out why something looks wrong; to"
    f" know what the screen says and where to touch, {UI} costs far less, and for logs {LOGCAT}.",
    {"type": "object", "properties": {"serial": SERIAL}},
    standalone=True,
)

DEVICE_UI = Definition(
    UI,
    "What a device's screen holds now, one line per element a person sees or can touch: its kind, text, content"
    " description and id, the point at its centre and its size in pixels of the screen, and its state (clickable,"
    " checked, focused, disabled…), indented under the element holding it; empty containers are left out. Use it"
    f" before {INPUT} to know what to touch, and to check what an action did. match keeps only the elements whose"
    " text, description or id holds it.",
    {
        "type": "object",
        "properties": {
            "serial": SERIAL,
            "match": {"type": "string", "description": "A text, description or id the elements must hold, in any case."},
        },
    },
)

DEVICE_LOGCAT = Definition(
    LOGCAT,
    "The latest lines of a device's log: logcat on Android, the system log on an iPhone plugged into the server,"
    " where only what it prints in the next seconds is read. Use it to see why an app crashed or what it printed;"
    " filter keeps only the lines holding a text.",
    {
        "type": "object",
        "properties": {
            "serial": SERIAL,
            "lines": {"type": "integer", "description": f"Lines from the end, {DEFAULT_LINES} by default and at most {MAX_LINES}."},
            "filter": {"type": "string", "description": "A text or regular expression the lines must hold, such as a tag or a package name."},
        },
    },
)

STEP = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": INPUT_ACTIONS},
        "target": {
            "type": "string",
            "description": "tap and swipe: instead of x and y, the centre of the element with this text, description or id;"
            " an exact one first, else one that holds it. wait: the element to wait for.",
        },
        "x": {"type": "integer", "description": "tap and swipe: where the touch starts, from the left."},
        "y": {"type": "integer", "description": "tap and swipe: where the touch starts, from the top."},
        "x2": {"type": "integer", "description": "swipe: where the drag ends, from the left."},
        "y2": {"type": "integer", "description": "swipe: where the drag ends, from the top."},
        "duration": {"type": "integer", "description": f"swipe: how long the drag takes, in milliseconds; {SWIPE_MILLIS} by default."},
        "text": {"type": "string", "description": "text: what to type, ASCII only."},
        "key": {"type": "string", "description": "key: the key's name."},
        "gone": {"type": "boolean", "description": "wait: until target is no longer there."},
        "seconds": {
            "type": "number",
            "description": f"wait: how long at most, {WAIT_SECONDS} by default and up to {MAX_WAIT}; without target, how long to pause.",
        },
    },
    "required": ["action"],
}


def _shown_step(step: object) -> str:
    if not isinstance(step, dict):
        return str(step)
    action, target = step.get("action"), step.get("target")
    point = target or f"{step.get('x', 0)},{step.get('y', 0)}"
    shown = {
        TAP: point,
        SWIPE: f"{point} to {step.get('x2', 0)},{step.get('y2', 0)}",
        TEXT: step.get("text"),
        KEY: step.get("key"),
        WAIT: f"{target}{' gone' if step.get('gone') else ''}" if target else f"{step.get('seconds', WAIT_SECONDS)} s",
    }
    return f"{action} {shown.get(action, step)}"


def _shown_input(args: dict) -> dict:
    steps = args.get("steps")
    return {"steps": ", ".join(map(_shown_step, steps)), **{key: value for key, value in args.items() if key != "steps"}} if isinstance(steps, list) else args


DEVICE_INPUT = Definition(
    INPUT,
    "Touch and type on a device as a user would, one step or several in a row. tap presses a point, swipe drags from"
    " one point to another, text types into the focused field, key presses a key by name (back, home, recents, power,"
    " volume_up, volume_down, enter, tab, delete, escape or any Android KEYCODE name; an iPhone takes home, power,"
    " which locks or unlocks it, volume_up, volume_down, enter, tab and delete) and wait holds the next step until an"
    f" element shows. A touch goes to target, an element {UI} lists, or to x and y, pixels of the screen; when several"
    " elements answer to target nothing is touched and the answer lists them. A step that cannot be done stops the ones"
    f" after it. ui and screenshot add what the screen holds at the end, as {UI} reads it and as a picture.",
    {
        "type": "object",
        "properties": {
            "serial": SERIAL,
            "steps": {"type": "array", "items": STEP, "minItems": 1, "description": "What to do, in order."},
            "ui": {"type": "boolean", "description": f"Also answer with the screen's elements at the end, as {UI} does."},
            "screenshot": {"type": "boolean", "description": f"Also answer with a picture of the screen at the end, as {SCREENSHOT} does."},
        },
        "required": ["steps"],
    },
    shown=_shown_input,
)

DEVICE_INSTALL = Definition(
    INSTALL,
    "Install an app on a device, replacing it when it is already there: an APK on Android, a signed IPA on an iPhone"
    " plugged into the server. Use it after building an app to try it on the user's phone or on an emulator.",
    {
        "type": "object",
        "properties": {"serial": SERIAL, "path": {"type": "string", "description": "The APK or IPA on the server, absolute or from the chat's folder."}},
        "required": ["path"],
    },
)

DEVICE_MANAGE = Definition(
    MANAGE,
    "Manage the user's Devices panel: its paired devices, the saved ones and the emulators. pair pairs an Android"
    " phone over Wi-Fi with the address and code its Wireless debugging screen shows, or an iPhone another server"
    " offers on the network with the address and code that server's Devices panel shows; connect connects by its"
    " address a device already paired, needed where the server cannot find it by itself, such as over Tailscale;"
    " disconnect drops a Wi-Fi device or an iPhone reached by"
    " address, or shuts an emulator down; forget removes a saved device and rename gives it the name the panel shows;"
    " start boots an emulator by name and stop shuts it down, ending its process when it no longer answers;"
    " duplicate copies an emulator, for another chat to work in while this one is busy: temporary makes one that"
    " starts at once and is deleted when it shuts down, otherwise the copy stays until delete removes it. A running"
    " emulator is copied without its apps and data. A copy takes space on the server's disk, so duplicate first"
    " answers how much: tell the user, and call again with confirmed only once they agree. delete removes an"
    " emulator that is not running and everything it holds, the user's own ones too, so only when they ask;"
    " catalog lists the Android versions an emulator can be created from, the ones already on the server first;"
    " create makes one on a device profile from an image of that list, or from a system image archive on the server"
    " given by path; when that downloads something or accepts a license, it first answers what: tell the user, and"
    " call again with confirmed only once they agree. It runs in"
    " the background, its progress shows in the panel and the emulator appears in the list when it is ready;"
    " install_tools downloads adb, scrcpy's server and go-ios when the server lacks them.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ACTIONS},
            "serial": {"type": "string", "description": "disconnect: the device."},
            "address": {"type": "string", "description": "pair and connect: the device's address and port, as host:port."},
            "code": {"type": "string", "description": "pair: the six-digit pairing code the phone, or the panel offering the iPhone, shows."},
            "device": {"type": "string", "description": f"forget and rename: the saved device's id, from {LIST}."},
            "name": {"type": "string", "description": "rename and create: the name the panel shows."},
            "image": {"type": "string", "description": f"create: the image's id, from {CATALOG}."},
            "path": {"type": "string", "description": "create: a system image archive (.zip) on the server, absolute or from the chat's folder, instead of image."},
            "profile": {"type": "string", "description": f"create: the device profile's id, from {CATALOG}."},
            "emulator": {"type": "string", "description": f"start, stop, duplicate and delete: the emulator's name, from {LIST}."},
            "temporary": {"type": "boolean", "description": "duplicate: a copy deleted when it shuts down."},
            "confirmed": {"type": "boolean", "description": "duplicate and create: the user agreed to what it takes."},
        },
        "required": ["action"],
    },
)


def needs_key(name: str, args: dict) -> bool:
    return name.startswith(PREFIX)


def _failure(exc: Failure) -> str:
    if exc.reason == device_tools.MISSING:
        return f"The server lacks {' and '.join(device_tools.missing())}; {MANAGE} with {INSTALL_TOOLS} downloads them."
    return f"Failed ({exc.reason}){f': {exc.detail}' if exc.detail else ''}"


async def _answer(work: Callable[[], Awaitable[str | dict]]) -> dict:
    try:
        await hub.ready()
        done = await work()
        return done if isinstance(done, dict) else reply(done)
    except InUse as exc:
        return reply(str(exc))
    except FAILURES as exc:
        return reply(_failure(exc), error=True)


def _serial(args: dict) -> str:
    given = str(args.get("serial") or "")
    if given:
        return hub.ready_device(given)["serial"]
    ready = [row for row in hub.snapshot()["devices"] if row["state"] == devices.READY]
    if len(ready) == 1:
        return ready[0]["serial"]
    choices = ", ".join(row["serial"] for row in ready)
    raise devices.DeviceError(devices.INVALID, f"pass serial: {choices}" if choices else "no device is connected")


def _android(serial: str) -> str:
    if device_tools.adb_path() is None:
        raise device_tools.ToolsError(device_tools.MISSING)
    return serial


def _copy_trait(item: dict | None) -> str:
    if not item or not item.get("copy_of"):
        return ""
    return f"{'temporary ' if item['temporary'] else ''}copy of {item['copy_of']}"


def _device_line(row: dict, session: str, emulators: dict[str, dict]) -> str:
    system = f"{PLATFORMS[row['platform']]} {row['version']}" if row["version"] else PLATFORMS[row["platform"]]
    offered = row.get("share_address") and f"offered at {row['share_address']}"
    locked = offered and not row.get("share_code") and "pairing locked after wrong codes until sharing is turned off and on"
    users = claims.titles(DEVICE, row["serial"], session)
    used = users and f"another chat is working with it: {quoted(users)}"
    emulator = row.get("avd") and f"emulator {row['avd']}"
    copied = _copy_trait(emulators.get(row.get("avd") or ""))
    traits = [system, row["kind"], emulator, copied, STATES.get(row["state"], row["state"]), offered, locked, used]
    return f"{row['serial']}: {row['name']}, {', '.join(trait for trait in traits if trait)}"


def _saved_line(entry: dict) -> str:
    where = f"last at {entry['address']}" if entry["address"] else "only over USB so far"
    return f"{entry['id']}: {entry['name']}, {entry['model']}, {where}"


def _emulator_line(item: dict) -> str:
    traits = [item["device"], f"API {item['api']}" if item["api"] else "", _copy_trait(item)]
    return f"{item['name']}: {', '.join(trait for trait in traits if trait) or item['label']}"


def _creating_line(creating: dict) -> str:
    if creating["failure"]:
        return f"Creating emulator {creating['name']} failed: {creating['failure']}"
    return f"Creating emulator {creating['name']}: {creating['stage'] or 'starting'}, {round(creating['progress'] * 100)}%"


def _catalog_text(data: dict) -> str:
    lines = []
    if data["failure"]:
        lines.append(f"Google's repository could not be read ({data['failure']}); only the images on the server are listed.")
    accel = data["acceleration"]
    if accel and not accel["ok"]:
        lines.append(f"The server cannot accelerate emulators, so they would run very slowly: {accel['detail']}")
    for image in data["images"]:
        if image["installed"]:
            where = f"on the server, takes {image['size'] / GIGABYTE:.1f} GB" if image["size"] else "on the server"
        else:
            where = f"from Google, downloads {image['download'] / GIGABYTE:.1f} GB"
        lines.append(f"{image['id']}: API {image['api']}, {image['label']}, {where}")
    lines.append("Device profiles: " + ", ".join(f"{profile['id']} ({profile['name']})" for profile in data["profiles"]))
    return "\n".join(lines)


def _list_text(session: str) -> str:
    snapshot = hub.snapshot()
    lines = []
    if snapshot["tools"]["missing"]:
        lines.append(f"The server lacks {' and '.join(snapshot['tools']['missing'])}; {MANAGE} with {INSTALL_TOOLS} downloads them.")
    if snapshot["failure"]:
        lines.append(f"adb: {snapshot['failure']}")
    if snapshot["ios_failure"]:
        lines.append(f"iPhones by cable are unavailable: {snapshot['ios_failure']}")
    emulators = {item["name"]: item for item in snapshot["emulators"]}
    connected = [_device_line(row, session, emulators) for row in snapshot["devices"]]
    lines.append("Connected:\n" + "\n".join(connected) if connected else "No device is connected.")
    saved = [_saved_line(entry) for entry in snapshot["saved"] if not entry["connected"]]
    if saved:
        lines.append("Saved, not connected:\n" + "\n".join(saved))
    stopped = [_emulator_line(item) for item in snapshot["emulators"] if not item["serial"]]
    if stopped:
        lines.append("Emulators not running:\n" + "\n".join(stopped))
    if snapshot["creating"]:
        lines.append(_creating_line(snapshot["creating"]))
    return "\n\n".join(lines)


def _tail(text: str) -> str:
    body = text.strip()
    return f"…(-{len(body) - OUTPUT_TAIL}){body[-OUTPUT_TAIL:]}" if len(body) > OUTPUT_TAIL else body or "(no output)"


def _keycode(name: str) -> str:
    plain = name.strip()
    code = KEYS.get(plain.lower(), plain.upper())
    return code if code.startswith(KEYCODE_PREFIX) else f"{KEYCODE_PREFIX}{code}"


def _plain(text: str) -> str:
    return " ".join(text.split())


def _element_line(element: screen_elements.Element, indented: bool) -> str:
    x, y = element.centre
    traits = [
        element.kind or "element",
        element.text and f'"{_plain(element.text)}"',
        element.desc and element.desc != element.text and f'desc="{_plain(element.desc)}"',
        element.id and f"id={element.short_id}",
        f"at {x},{y}",
        f"{element.right - element.left}x{element.bottom - element.top}",
        *element.states,
    ]
    return INDENT * element.depth * indented + " ".join(trait for trait in traits if trait)


def _ui_text(found: list[screen_elements.Element], match: str = "") -> str:
    shown = screen_elements.matching(found, match) if match else found
    if shown:
        return "\n".join(_element_line(element, not match) for element in shown)
    if match:
        return f"Nothing on the screen holds {match!r}."
    return "The screen shows nothing to read: it may be off or locked, or the app draws without accessibility."


def _answering(target: str, found: list[screen_elements.Element]) -> str:
    if not found:
        return f"Nothing on the screen answers to {target!r}, so nothing was touched; {UI} lists what is there."
    lines = "\n".join(_element_line(element, False) for element in found)
    return f"{len(found)} elements answer to {target!r}, so nothing was touched; touch one by its x and y:\n{lines}"


async def _iphone_input(serial: str, args: dict) -> str:
    action = args.get("action")

    async def work(control: wda.Wda, scale: float) -> str:
        x, y = int(args.get("x") or 0), int(args.get("y") or 0)
        start = wda.TouchPoint(0, x / scale, y / scale)
        if action == TAP:
            await control.perform([[start, wda.TouchPoint(0, x / scale, y / scale)]])
            return f"Tapped ({x}, {y})."
        if action == SWIPE:
            x2, y2 = int(args.get("x2") or 0), int(args.get("y2") or 0)
            await control.perform([[start, wda.TouchPoint(int(args.get("duration") or SWIPE_MILLIS), x2 / scale, y2 / scale)]])
            return f"Swiped from ({x}, {y}) to ({x2}, {y2})."
        if action == TEXT:
            typed = str(args.get("text") or "")
            await control.type_text(typed)
            return f"Typed {typed!r}."
        name = str(args.get("key") or "").strip().lower()
        if action != KEY:
            raise devices.DeviceError(devices.INVALID, f"action is one of {', '.join(INPUT_ACTIONS)}")
        if name == "home":
            await control.home()
        elif name == "power":
            await (control.unlock() if await control.locked() else control.lock())
        elif name in IOS_BUTTONS:
            await control.press_button(IOS_BUTTONS[name])
        elif name in IOS_KEYS:
            await control.type_text(IOS_KEYS[name])
        else:
            raise devices.DeviceError(devices.INVALID, f"an iPhone takes {', '.join(['home', 'power', *IOS_BUTTONS, *IOS_KEYS])}")
        return f"Pressed {name}."

    return await iphones.drive(serial, work)


def _input_command(args: dict) -> tuple[str, str]:
    action = args.get("action")
    x, y = int(args.get("x") or 0), int(args.get("y") or 0)
    if action == TAP:
        return f"input tap {x} {y}", f"Tapped ({x}, {y})."
    if action == SWIPE:
        x2, y2 = int(args.get("x2") or 0), int(args.get("y2") or 0)
        millis = int(args.get("duration") or SWIPE_MILLIS)
        return f"input swipe {x} {y} {x2} {y2} {millis}", f"Swiped from ({x}, {y}) to ({x2}, {y2})."
    if action == TEXT:
        typed = str(args.get("text") or "")
        return f"input text {shlex.quote(typed.replace(' ', '%s'))}", f"Typed {typed!r}."
    if action == KEY:
        code = _keycode(str(args.get("key") or ""))
        return f"input keyevent {code}", f"Pressed {code}."
    raise devices.DeviceError(devices.INVALID, f"action is one of {', '.join(INPUT_ACTIONS)}")


def make_tools(context: dict) -> list:
    if CAPABILITY not in (context.get("capabilities") or ()):
        return []

    session_info = context.get("session_info")

    def cwd() -> str:
        return ((session_info() or {}).get("cwd") if session_info else None) or ""

    def session() -> str:
        return ((session_info() or {}).get("session_id") if session_info else None) or ""

    def taken(serial: str) -> None:
        users = claims.take(DEVICE, serial, session())
        if users:
            raise InUse(in_use(users, "device", f"Look at it with {UI} or {SCREENSHOT}"))

    def located(raw: str) -> Path:
        path = Path(raw).expanduser()
        return path if path.is_absolute() or not cwd() else Path(cwd()) / path

    async def listed() -> str:
        return _list_text(session())

    async def picture(serial: str) -> dict:
        image = await (iphones.screenshot(serial) if iphones.owns(serial) else devices.screenshot(_android(serial)))
        encoded = await asyncio.to_thread(attachments.shrunk, image, SHOT_SIDE) or ("image/png", image)
        return {"type": "image", "data": base64.b64encode(encoded[1]).decode("ascii"), "mimeType": encoded[0]}

    async def shot(args: dict) -> dict:
        return {"content": [await picture(_serial(args))]}

    async def read_log(args: dict) -> str:
        count = min(max(int(args.get("lines") or DEFAULT_LINES), 1), MAX_LINES)
        pattern = str(args.get("filter") or "")
        serial = _serial(args)
        if iphones.owns(serial):
            return _tail("\n".join(await iphones.log_lines(serial, count, pattern)))
        command = f"logcat -d -t {count}" + (f" -e {shlex.quote(pattern)}" if pattern else "")
        return _tail(await adb.shell(_android(serial), command))

    async def screen(serial: str) -> list[screen_elements.Element]:
        return await screen_elements.elements(serial if iphones.owns(serial) else _android(serial))

    async def read_screen(args: dict) -> str:
        return _ui_text(await screen(_serial(args)), str(args.get("match") or ""))

    async def shows(serial: str, target: str) -> bool:
        try:
            return bool(screen_elements.matching(await screen(serial), target))
        except devices.DeviceError as exc:
            if exc.reason != screen_elements.UI_FAILED:
                raise
            return False

    async def hold(serial: str, step: dict) -> str:
        target, gone = str(step.get("target") or ""), step.get("gone") is True
        seconds = min(max(float(step.get("seconds") or WAIT_SECONDS), 0), MAX_WAIT)
        if not target:
            await asyncio.sleep(seconds)
            return f"Waited {seconds:g} s."
        ends = time.monotonic() + seconds
        while await shows(serial, target) == gone:
            if time.monotonic() >= ends:
                raise NotDone(f"{target!r} {'was still on the screen' if gone else 'did not show'} after {seconds:g} s.")
        return f"{target!r} is {'gone' if gone else 'on the screen'}."

    async def act(serial: str, step: dict) -> str:
        action, target = step.get("action"), str(step.get("target") or "")
        if action == WAIT:
            return await hold(serial, step)
        if target and action in (TAP, SWIPE):
            found = screen_elements.matching(await screen(serial), target)
            if len(found) != 1:
                raise NotDone(_answering(target, found))
            x, y = found[0].centre
            step = {**step, "x": x, "y": y}
        if iphones.owns(serial):
            return await _iphone_input(serial, step)
        command, done = _input_command(step)
        output = (await adb.shell(_android(serial), command)).strip()
        return f"{done} {output}" if output else done

    async def inject(args: dict) -> dict:
        serial, steps = _serial(args), args.get("steps") or []
        if not steps:
            raise devices.DeviceError(devices.INVALID, "pass at least one step")
        taken(serial)
        lines, failed = [], ""
        for number, step in enumerate(steps, 1):
            try:
                lines.append(await act(serial, step))
            except (NotDone, *FAILURES) as exc:
                failed = str(exc) if isinstance(exc, NotDone) else _failure(exc)
                lines.append(f"Step {number} of {len(steps)} was not done, nor any after it. {failed}" if len(steps) > 1 else failed)
                break
        if args.get("ui"):
            lines.append(f"\n{_ui_text(await screen(serial))}")
        answer = reply("\n".join(lines), error=bool(failed))
        if args.get("screenshot"):
            answer["content"].append(await picture(serial))
        return answer

    async def install_app(args: dict) -> str:
        serial = _serial(args)
        path = located(str(args.get("path") or ""))
        if not path.is_file():
            raise devices.DeviceError(devices.MISSING, str(path))
        taken(serial)
        if iphones.owns(serial):
            return await iphones.install(serial, str(path)) or f"Installed {path.name}."
        return (await adb.install(_android(serial), str(path))).strip() or f"Installed {path.name}."

    async def saved_change(work: Callable[[], object], done: str) -> str:
        await asyncio.to_thread(work)
        hub.reload_saved()
        return done

    async def create(args: dict) -> str:
        name = str(args.get("name") or "")
        path = str(args.get("path") or "")
        if path:
            found = await asyncio.to_thread(emulator_catalog.local_plan, located(path))
        else:
            found = await asyncio.to_thread(emulator_catalog.plan, str(args.get("image") or ""))
        if not args.get("confirmed") and (found.download or found.pending_licenses):
            download = found.download and f"downloads {found.download / GIGABYTE:.1f} GB to the server"
            terms = found.pending_licenses and f"accepts the Android SDK license ({LICENSE_TERMS})"
            return f"Creating {name} {' and '.join(part for part in (download, terms) if part)}. Ask the user, then call again with confirmed."
        hub.start_creation(found, str(args.get("profile") or ""), name, list(found.pending_licenses))
        return f"Creating {name}; its progress shows in the Devices panel and it appears in {LIST} once ready."

    async def manage(args: dict) -> str:
        action = args.get("action")
        address = str(args.get("address") or "")
        device_id = str(args.get("device") or "")
        emulator = str(args.get("emulator") or "")
        if action == PAIR:
            code = str(args.get("code") or "")
            try:
                await iphones.pair(address, code)
                return f"Paired and connected the iPhone at {address}."
            except NotIphone:
                return await devices.pair(address, code)
        if action == CONNECT:
            try:
                await iphones.connect(address)
                return f"Connected the iPhone at {address}."
            except NotIphone:
                return await devices.connect(address)
        if action == DISCONNECT:
            serial = str(args.get("serial") or "")
            taken(serial)
            await (iphones.disconnect(serial) if iphones.owns(serial) else devices.disconnect(serial))
            return f"Disconnected {serial}."
        if action == FORGET:
            return await saved_change(lambda: devices.forget(device_id), f"Forgot {device_id}; pair it again to use it over Wi-Fi.")
        if action == RENAME:
            name = str(args.get("name") or "")
            return await saved_change(lambda: devices.rename(device_id, name), f"Renamed {device_id} to {name}.")
        if action == START:
            await asyncio.to_thread(devices.start_emulator, emulator)
            return f"Starting {emulator}; it appears in {LIST} once booted."
        if action == STOP:
            running = next((item["serial"] for item in hub.snapshot()["emulators"] if item["name"] == emulator and item["serial"]), None)
            if running:
                taken(running)
            await devices.stop_emulator(emulator)
            return f"Stopped {emulator}."
        if action == DUPLICATE:
            measured = await asyncio.to_thread(devices.copy_size, emulator)
            size = f"{measured['size'] / GIGABYTE:.1f} GB"
            grows = f", and its data can grow up to {measured['limit'] / GIGABYTE:.1f} GB as it is used" if measured["limit"] else ""
            clean = " It is running, so the copy starts without its apps and data." if measured["running"] else ""
            if not args.get("confirmed"):
                return f"A copy of {emulator} takes {size} on the server's disk{grows}.{clean} Ask the user, then call again with confirmed."
            copy = await asyncio.to_thread(devices.copy_emulator, emulator, bool(args.get("temporary")))
            if args.get("temporary"):
                return f"Copied {emulator} into {copy}, which is starting and is deleted when it shuts down; it appears in {LIST} once booted."
            return f"Copied {emulator} into {copy}; start it with start, and delete removes it."
        if action == DELETE:
            await asyncio.to_thread(devices.delete_emulator, emulator)
            return f"Deleted {emulator} and everything it held."
        if action == CATALOG:
            return _catalog_text(await asyncio.to_thread(emulator_catalog.catalog))
        if action == CREATE:
            return await create(args)
        if action == INSTALL_TOOLS:
            await hub.install_tools()
            return "Installed the device tools on the server." if not device_tools.missing() else f"Still missing {' and '.join(device_tools.missing())}."
        return f"action is one of {', '.join(ACTIONS)}."

    @DEVICE_LIST
    async def device_list(args):
        return await _answer(listed)

    @DEVICE_SCREENSHOT
    async def device_screenshot(args):
        try:
            await hub.ready()
            return await shot(args)
        except FAILURES as exc:
            return reply(_failure(exc), error=True)

    @DEVICE_UI
    async def device_ui(args):
        return await _answer(lambda: read_screen(args))

    @DEVICE_LOGCAT
    async def device_logcat(args):
        return await _answer(lambda: read_log(args))

    @DEVICE_INPUT
    async def device_input(args):
        return await _answer(lambda: inject(args))

    @DEVICE_INSTALL
    async def device_install(args):
        return await _answer(lambda: install_app(args))

    @DEVICE_MANAGE
    async def device_manage(args):
        return await _answer(lambda: manage(args))

    return [device_list, device_screenshot, device_ui, device_logcat, device_input, device_install, device_manage]
