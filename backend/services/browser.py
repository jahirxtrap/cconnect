"""A real Chromium driven over CDP and streamed as frames.

Targets are discovered, not owned: a page opened by another CDP client attached to the
same browser shows up in the pane as one more tab.
"""

import asyncio
import base64
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
from collections.abc import AsyncIterator
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote_to_bytes

import httpx2
from loguru import logger
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from core import paths, process_job, process_tree
from core.background import spawn
from core.config import (
    BROWSER_DEBUG_PORT,
    BROWSER_EXECUTABLE,
    BROWSER_HEADLESS,
    BROWSER_QUALITY,
    PORT,
)
from services import frames
from services.remote_files import RemoteFile

FEED_PATH = "/api/browser/feed"
_LOOPBACK = ("127.0.0.1", "::1")
_VIDEO_MOTION_QUANTIZER = 30
_VIDEO_STILL_QUANTIZER = 6
_VIDEO_BACKLOG = 30
_FRAME_ALIGN = 16
_CAPTURER_TIMEOUT = 5.0
_FIT_ATTEMPTS = 3
_FIT_SETTLE_MS = 150
_LAUNCH_TIMEOUT = 20.0
_CLOSE_TIMEOUT = 5.0
_LOAD_TIMEOUT = 20.0
_UNANSWERED_MOUSE = ("mouseMoved", "mouseWheel")
_DEFAULT_WIDTH = 1024
_DEFAULT_HEIGHT = 768
_MIN_WIDTH = 320
_MIN_HEIGHT = 240
_MAX_SCALE = 3.0
_HOME = "about:blank"
_PAGE_EVENTS = ("Page.frameNavigated", "Page.navigatedWithinDocument", "Page.loadEventFired")
_ICON_BYTES = 64 * 1024
_ICON_TIMEOUT = 5.0
_DEBUG_TIMEOUT = 1.0
_ICON_BINDING = "cconnectIcon"
_ICON_WATCH = f"({(paths.SCRIPTS_DIR / 'page_icon.js').read_text(encoding='utf-8')})((icon) => window.{_ICON_BINDING}(icon))"
_HOLD_BINDING = "cconnectHold"
_HOLD_WATCH = (
    f"({(paths.SCRIPTS_DIR / 'page_hold.js').read_text(encoding='utf-8')})"
    f"((target) => window.{_HOLD_BINDING}(JSON.stringify(target)))"
)
_BLOBS_KEEP = (paths.SCRIPTS_DIR / "page_blobs.js").read_text(encoding="utf-8")
_BLOB_WORLD = "cconnect"
_BLOB_KEPT = "window[Symbol.for('cconnect.pageBlobs')]?.get({url}) ?? null"
_BLOB_READ = "fetch({url}).then((response) => response.blob())"
_BLOB_FACTS = "function() { return [this.type, this.size]; }"
_GENERIC_TYPE = "application/octet-stream"
_STREAM_CHUNK = 256 * 1024
_SERVED_HEADERS = ("content-type", "content-length")
_UNCLAIMED_SECONDS = 60.0
_PAUSED_DOCUMENTS = {"patterns": [{"resourceType": "Document", "requestStage": "Response"}]}
_FRAME_ATTACH = {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True, "filter": [{"type": "iframe"}]}
_WAITING_EVENTS = ("Fetch.requestPaused", "Target.attachedToTarget")
_REFETCHED_METHODS = ("GET", "HEAD")
_SHOWN_PREFIXES = ("text/", "image/", "audio/", "video/")
_SHOWN_SUFFIXES = ("+xml", "+json")
_SHOWN_TYPES = frozenset({"application/xhtml+xml", "application/xml", "application/json", "application/pdf"})
_SAVED_TEXT_TYPES = frozenset(
    {
        "text/csv",
        "text/x-csv",
        "text/comma-separated-values",
        "text/tab-separated-values",
        "text/tsv",
        "text/calendar",
        "text/vcard",
        "text/x-vcard",
        "text/rtf",
    }
)

_ANDROID = "14"
_FALLBACK_MAJOR = "141"
_MAJOR = re.compile(r"Chrome/(\d+)")
_ANNOUNCED = re.compile(r"DevTools listening on (ws://\S+)")
_DESCRIBE = """function() {
  const parts = [];
  let node = this;
  while (node && node.nodeType === 1 && parts.length < 6) {
    if (node.id) { parts.unshift('#' + CSS.escape(node.id)); break; }
    let part = node.tagName.toLowerCase();
    part += [...node.classList].slice(0, 2).map((name) => '.' + CSS.escape(name)).join('');
    const parent = node.parentElement;
    if (parent) {
      const same = [...parent.children].filter((item) => item.tagName === node.tagName);
      if (same.length > 1) part += ':nth-of-type(' + (same.indexOf(node) + 1) + ')';
    }
    parts.unshift(part);
    node = node.parentElement;
  }
  const box = this.getBoundingClientRect();
  return JSON.stringify({
    selector: parts.join(' > '),
    text: (this.innerText || '').trim().slice(0, 200),
    html: this.outerHTML.slice(0, 2000),
    width: Math.round(box.width),
    height: Math.round(box.height)
  });
}"""

_CURSOR_BINDING = "cconnectCursor"

_CURSOR_SCRIPT = """(() => {
  if (window.__cconnectCursor) return;
  window.__cconnectCursor = true;
  let last = '';
  const report = (event) => {
    const node = event.target instanceof Element ? event.target : document.body;
    if (!node) return;
    let shape = getComputedStyle(node).cursor || 'auto';
    if (shape === 'auto') {
      const typing = node.isContentEditable || /^(input|textarea)$/i.test(node.tagName);
      const words = Array.prototype.some.call(
        node.childNodes || [],
        (child) => child.nodeType === 3 && child.textContent.trim()
      );
      shape = typing || words ? 'text' : 'default';
    }
    if (shape === last) return;
    last = shape;
    if (window.cconnectCursor) window.cconnectCursor(shape);
  };
  addEventListener('mousemove', report, true);
  addEventListener('mouseover', report, true);
})();"""

_EDITING_BINDING = "cconnectEditing"

_EDITING_SCRIPT = """(() => {
  if (window.__cconnectEditing) return;
  window.__cconnectEditing = true;
  const NOT_TYPED = /^(button|checkbox|color|file|hidden|image|radio|range|reset|submit)$/i;
  const focused = () => {
    let node = document.activeElement;
    while (node && node.shadowRoot && node.shadowRoot.activeElement) node = node.shadowRoot.activeElement;
    return node;
  };
  const editable = (node) =>
    !!node && !node.disabled && !node.readOnly &&
    (node.isContentEditable || node.tagName === 'TEXTAREA' || (node.tagName === 'INPUT' && !NOT_TYPED.test(node.type)));
  const report = (tapped) => {
    const node = focused();
    if (node && /^(IFRAME|FRAME)$/.test(node.tagName)) return;
    if (window.cconnectEditing) window.cconnectEditing(JSON.stringify({ active: editable(node), tapped }));
  };
  addEventListener('focusin', () => report(false), true);
  addEventListener('focusout', () => setTimeout(() => report(false), 0), true);
  addEventListener('mouseup', () => { if (editable(focused())) report(true); }, true);
})();"""

_HIGHLIGHT = {
    "showInfo": True,
    "contentColor": {"r": 111, "g": 168, "b": 220, "a": 0.45},
    "paddingColor": {"r": 147, "g": 196, "b": 125, "a": 0.35},
    "marginColor": {"r": 246, "g": 178, "b": 107, "a": 0.35},
}

_DEVICES: dict[str, dict[str, Any]] = {
    "mobile": {"width": 390, "height": 844, "scale": 3, "model": "Pixel 8", "phone": True},
    "tablet": {"width": 820, "height": 1180, "scale": 2, "model": "Pixel Tablet", "phone": False},
}


def _agent_of(device: dict, major: str) -> dict:
    """The user agent and client hints of an Android Chrome on that device."""
    brands = [
        {"brand": "Chromium", "version": major},
        {"brand": "Google Chrome", "version": major},
        {"brand": "Not?A_Brand", "version": "99"},
    ]
    mobile = "Mobile " if device["phone"] else ""
    return {
        "userAgent": (
            f"Mozilla/5.0 (Linux; Android {_ANDROID}; {device['model']}) AppleWebKit/537.36"
            f" (KHTML, like Gecko) Chrome/{major}.0.0.0 {mobile}Safari/537.36"
        ),
        "platform": "Linux armv8l",
        "userAgentMetadata": {
            "brands": brands,
            "fullVersionList": [{**brand, "version": f"{brand['version']}.0.0.0"} for brand in brands],
            "platform": "Android",
            "platformVersion": f"{_ANDROID}.0.0",
            "architecture": "",
            "model": device["model"],
            "mobile": device["phone"],
        },
    }

_WINDOWS_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)
_MACOS_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)
_LINUX_CANDIDATES = ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")


def executable() -> str | None:
    if BROWSER_EXECUTABLE and Path(BROWSER_EXECUTABLE).is_file():
        return BROWSER_EXECUTABLE
    if os.name == "nt":
        return next((path for path in _WINDOWS_CANDIDATES if Path(path).is_file()), None)
    if sys.platform == "darwin":
        return next((path for path in _MACOS_CANDIDATES if Path(path).is_file()), None)
    return next((found for name in _LINUX_CANDIDATES if (found := shutil.which(name))), None)


async def endpoint() -> str:
    return await _endpoint(BROWSER_DEBUG_PORT) or ""


def http_endpoint() -> str:
    return f"http://127.0.0.1:{BROWSER_DEBUG_PORT}"


async def ready_endpoint() -> str:
    if not session.running:
        try:
            await session.ensure(_DEFAULT_WIDTH, _DEFAULT_HEIGHT, 1.0)
        except (RuntimeError, OSError) as exc:
            logger.info(f"browser: not available for playwright ({exc})")
            return ""
    return await endpoint()


def _settle(announced: asyncio.Future, target: str | None) -> None:
    if not announced.done():
        announced.set_result(target)


def _watch_stderr(stream: Any, loop: asyncio.AbstractEventLoop, announced: asyncio.Future) -> None:
    """Hands over the endpoint Chromium announces and keeps draining the pipe until it closes."""
    for line in stream:
        match = _ANNOUNCED.search(line)
        if match:
            loop.call_soon_threadsafe(_settle, announced, match.group(1))
    loop.call_soon_threadsafe(_settle, announced, None)


async def _endpoint(port: int) -> str | None:
    try:
        async with httpx2.AsyncClient(timeout=_DEBUG_TIMEOUT, trust_env=False) as client:
            response = await client.get(f"http://127.0.0.1:{port}/json/version")
        return response.raise_for_status().json().get("webSocketDebuggerUrl")
    except (httpx2.HTTPError, ValueError):
        return None


def _aligned(size: float) -> int:
    return max(_FRAME_ALIGN, -(-round(size) // _FRAME_ALIGN) * _FRAME_ALIGN)


async def _close_stale(port: int) -> None:
    target = await _endpoint(port)
    if not target:
        return
    with suppress(OSError, ConnectionClosed, TimeoutError):
        async with asyncio.timeout(_CLOSE_TIMEOUT), connect(target, max_size=None, ping_interval=None, compression=None) as socket:
            await socket.send(json.dumps({"id": 1, "method": "Browser.close"}))
            await socket.wait_closed()


def _settled_size(width: int, height: int) -> str:
    return f"""new Promise((done) => {{
  const told = () => done([innerWidth, innerHeight]);
  const fits = () => innerWidth === {width} && innerHeight === {height};
  if (fits()) return told();
  addEventListener("resize", () => fits() && told());
  setTimeout(told, {_FIT_SETTLE_MS});
}})"""


def _extension_id() -> str:
    manifest = json.loads((paths.CAPTURE_DIR / "manifest.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(base64.b64decode(manifest["key"])).hexdigest()[:32]
    return "".join(chr(ord("a") + int(char, 16)) for char in digest)


_EXTENSION_ID = _extension_id()


def _fetch_icon(url: str, agent: str) -> str:
    if url.startswith("data:image/"):
        return url if len(url) <= _ICON_BYTES else ""
    if not url.startswith(("http://", "https://")):
        return ""
    body = b""
    try:
        with httpx2.stream("GET", url, headers={"User-Agent": agent} if agent else {}, timeout=_ICON_TIMEOUT, follow_redirects=True) as response:
            response.raise_for_status()
            kind = response.headers.get("content-type", "").partition(";")[0].strip().lower()
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > _ICON_BYTES:
                    break
    except (httpx2.HTTPError, httpx2.InvalidURL, ValueError):
        return ""
    if not kind.startswith("image/"):
        kind = mimetypes.guess_type(url.split("?", 1)[0])[0] or ""
    if not body or len(body) > _ICON_BYTES or not kind.startswith("image/"):
        return ""
    return f"data:{kind};base64,{base64.b64encode(body).decode('ascii')}"


def _editing(payload: str) -> dict:
    try:
        reported = json.loads(payload)
    except ValueError:
        reported = {}
    if not isinstance(reported, dict):
        reported = {}
    return {"active": reported.get("active") is True, "tapped": reported.get("tapped") is True}


def _saved_as_file(status: int, headers: dict[str, str]) -> bool:
    if not 200 <= status < 300:
        return False
    if headers.get("content-disposition", "").strip().lower().startswith("attachment"):
        return True
    kind = headers.get("content-type", "").split(";")[0].strip().lower()
    if not kind or kind in _SAVED_TEXT_TYPES:
        return bool(kind)
    return not (kind.startswith(_SHOWN_PREFIXES) or kind.endswith(_SHOWN_SUFFIXES) or kind in _SHOWN_TYPES)


@dataclass
class _Stream:
    handle: str
    session: str
    url: str
    headers: dict[str, str]
    paused: str = ""
    data: bytes | None = None


def _data_stream(url: str) -> _Stream | None:
    header, separator, payload = url.removeprefix("data:").partition(",")
    if not separator:
        return None
    try:
        body = unquote_to_bytes(payload)
        if header.lower().endswith(";base64"):
            body = base64.b64decode(body)
    except ValueError:
        return None
    kind = header.split(";")[0].strip() or "text/plain"
    return _Stream(
        handle="", session="", url="data:", headers={"content-type": kind, "content-length": str(len(body))}, data=body
    )


@dataclass
class _Tab:
    id: str
    target: str
    session: str
    url: str = ""
    title: str = ""
    icon: str = ""
    favicon: str = ""
    opener: str = ""
    blank: bool = False
    left: str = ""


def _with_opener(tabs: dict[str, _Tab], tab: _Tab, opener: str, blank: bool) -> dict[str, _Tab]:
    """The tabs with a new one beside the one it was opened from, or last when it opens blank."""
    tab.opener, tab.blank = opener, blank
    others = [item for item in tabs.values() if item is not tab]
    at = next((index + 1 for index, item in enumerate(others) if item.id == opener and not blank), len(others))
    return {item.id: item for item in [*others[:at], tab, *others[at:]]}


def _pick(tabs: dict[str, _Tab], watched: str, picked: str) -> None:
    """Going to another tab keeps a single step back and ends the opener of the blank ones."""
    for tab in tabs.values():
        if tab.blank and tab.id != picked:
            tab.opener, tab.blank = "", False
    if watched in tabs:
        tabs[watched].left = ""
        tabs[picked].left = watched


def _after(tabs: dict[str, _Tab], gone: _Tab) -> str:
    """The tab to show once `gone` closes: the one left for it, its opener or the one beside it."""
    ids = list(tabs)
    at = ids.index(gone.id)
    return next((tab for tab in (gone.left, gone.opener, *ids[at + 1:], *reversed(ids[:at])) if tab in tabs), "")


class _Cdp:
    def __init__(self, socket):
        self._socket = socket
        self._last_id = 0
        self._pending: dict[int, asyncio.Future] = {}
        self.events: asyncio.Queue = asyncio.Queue()
        self.waiting: asyncio.Queue = asyncio.Queue()
        self.closed = False

    def _envelope(self, method: str, params: dict | None, session: str) -> dict:
        self._last_id += 1
        message: dict[str, Any] = {"id": self._last_id, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        return message

    async def call(self, method: str, params: dict | None = None, session: str = "") -> dict:
        if self.closed:
            raise RuntimeError("cdp closed")
        message = self._envelope(method, params, session)
        future = asyncio.get_running_loop().create_future()
        self._pending[message["id"]] = future
        await self._socket.send(json.dumps(message))
        return await future

    async def post(self, method: str, params: dict | None = None, session: str = ""):
        if self.closed:
            raise RuntimeError("cdp closed")
        await self._socket.send(json.dumps(self._envelope(method, params, session)))

    async def pump(self):
        async for raw in self._socket:
            message = json.loads(raw)
            identifier = message.get("id")
            if identifier is None:
                (self.waiting if message.get("method") in _WAITING_EVENTS else self.events).put_nowait(message)
                continue
            future = self._pending.pop(identifier, None)
            if future is None or future.done():
                continue
            error = message.get("error")
            if error:
                future.set_exception(RuntimeError(error.get("message") or "cdp error"))
            else:
                future.set_result(message.get("result") or {})

    async def close(self):
        await self._socket.close()

    def fail_pending(self, exc: BaseException):
        self.closed = True
        for future in self._pending.values():
            if not future.done():
                future.set_exception(exc)
        self._pending.clear()


class BrowserSession:
    def __init__(self):
        self._process: subprocess.Popen | None = None
        self._cdp: _Cdp | None = None
        self._tasks: list[asyncio.Task] = []
        self._tabs: dict[str, _Tab] = {}
        self._known: set[str] = set()
        self._active = ""
        self._chat_tabs: dict[str, str] = {}
        self._counter = 0
        self._subscribers: set[asyncio.Queue] = set()
        self._lock = asyncio.Lock()
        self._registry = asyncio.Lock()
        self._width = _DEFAULT_WIDTH
        self._height = _DEFAULT_HEIGHT
        self._scale = 1.0
        self._device = ""
        self._picking = False
        self._settling: asyncio.Task | None = None
        self._load_pending = False
        self._loaded = asyncio.Event()
        self._back = False
        self._forward = False
        self._agent = ""
        self._icons: set[asyncio.Task] = set()
        self._watchers = 0
        self._jpeg_viewers = 0
        self._frames = 0
        self._unacked: list[tuple[int, Any, str]] = []
        self._capturer = ""
        self._worker: asyncio.Future[str] | None = None
        self._feed_token = secrets.token_urlsafe(24)
        self._feed: Any = None
        self._stream_info: dict = {}
        self._streaming = ""
        self._feed_chunks = 0
        self._capture_failed = False
        self._frame_extra = (0, 0)
        self._inner = (0, 0)
        self._downloads: dict[str, _Stream] = {}
        self._contexts: dict[str, tuple[str, int]] = {}
        self._driver: asyncio.Queue | None = None

    @property
    def running(self) -> bool:
        return self._cdp is not None and not self._cdp.closed

    @property
    def _live(self) -> _Cdp:
        if self._cdp is None:
            raise RuntimeError("the browser is closed")
        return self._cdp

    @property
    def pid(self) -> int | None:
        return self._process.pid if self._process is not None and self._process.poll() is None else None

    @property
    def _page(self) -> str:
        tab = self._tabs.get(self._active)
        return tab.session if tab else ""

    @property
    def active_tab(self) -> str:
        return self._active

    def tab_of(self, chat: str) -> str:
        """The tab a chat works in, or the one in front while it has none."""
        tab = self._chat_tabs.get(chat, "")
        return tab if tab in self._tabs else self._active

    def give_tab(self, chat: str, tab_id: str) -> None:
        if chat and tab_id in self._tabs:
            self._chat_tabs[chat] = tab_id

    def _session_of(self, tab_id: str) -> str:
        tab = self._tabs.get(tab_id)
        return tab.session if tab else self._page

    def _video_able(self) -> bool:
        return bool(self._capturer) and not self._device and not self._jpeg_viewers and not self._capture_failed

    def status(self) -> dict:
        tab = self._tabs.get(self._active)
        device = _DEVICES.get(self._device)
        css_width, css_height, _ = self._viewport()
        fitted = self._video_able() and self._inner[0] > 0
        return {
            "device": self._device,
            "picking": self._picking,
            "deviceWidth": device["width"] if device else 0,
            "deviceHeight": device["height"] if device else 0,
            "running": self.running,
            "available": executable() is not None,
            "headless": BROWSER_HEADLESS,
            "viewers": len(self._subscribers),
            "width": self._width,
            "height": self._height,
            "pageWidth": self._inner[0] if fitted else css_width,
            "pageHeight": self._inner[1] if fitted else css_height,
            "stream": self._streaming or ("video" if self._video_able() else "jpeg"),
            "url": tab.url if tab else "",
            "title": tab.title if tab else "",
            "canGoBack": self._back,
            "canGoForward": self._forward,
            "activeTab": self._active,
            "tabs": [
                {"id": item.id, "url": item.url, "title": item.title, "favicon": item.favicon}
                for item in self._tabs.values()
            ],
        }

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue):
        self._subscribers.discard(queue)
        if self._driver is queue:
            self._driver = None

    def drove(self, queue: asyncio.Queue):
        self._driver = queue

    def _tell_driver(self, item: tuple[str, Any]):
        if self._driver is not None and self._driver in self._subscribers:
            self._driver.put_nowait(item)

    async def delivered(self, number: int):
        """Acknowledges every frame up to one a viewer sent, so Chromium only encodes frames someone takes."""
        acked = [entry for entry in self._unacked if entry[0] <= number]
        if not acked:
            return
        self._unacked = [entry for entry in self._unacked if entry[0] > number]
        cdp = self._cdp
        if cdp is None:
            return
        with suppress(ConnectionClosed, OSError, RuntimeError):
            for _, frame, page in acked:
                await cdp.post("Page.screencastFrameAck", {"sessionId": frame}, page)

    async def watch(self, video: bool = True):
        self._watchers += 1
        self._jpeg_viewers += 0 if video else 1
        if not self.running:
            return
        if self._watchers == 1 or (self._streaming == "video" and not video):
            async with self._lock:
                await self._stop_stream()
                await self._start_stream()
        elif self._streaming == "video":
            self._publish(("stream", self._stream_info))
            self.ask_key()

    async def unwatch(self, video: bool = True):
        self._watchers -= 1
        self._jpeg_viewers -= 0 if video else 1
        if not self.running:
            return
        async with self._lock:
            if not self._watchers:
                await self._stop_stream()
            elif not video and self._video_able():
                await self._stop_stream()
                await self._start_stream()

    async def ensure(self, width: int, height: int, scale: float):
        async with self._lock:
            fresh = False
            if not self.running:
                await self._teardown()
                await self._launch()
                await self._discover()
                fresh = True
            elif not self._tabs:
                await self._discover()
                fresh = True
            await self._apply_viewport(width, height, scale, force=fresh)
            await self._kick()

    async def stop(self):
        async with self._lock:
            await self._teardown()

    async def navigate(self, url: str):
        target = url.strip()
        if not target:
            return
        if "://" not in target and not target.startswith("about:"):
            target = f"https://{target}"
        self._loaded.clear()
        await self._live.call("Page.navigate", {"url": target}, self._page)

    async def go_home(self):
        await self.navigate(_HOME)

    async def await_load(self, timeout: float = _LOAD_TIMEOUT) -> bool:
        try:
            await asyncio.wait_for(self._loaded.wait(), timeout)
        except TimeoutError:
            return False
        await self._refresh()
        return True

    async def reload(self):
        await self._live.call("Page.reload", {}, self._page)

    async def go(self, delta: int):
        history = await self._live.call("Page.getNavigationHistory", {}, self._page)
        entries = history.get("entries") or []
        index = int(history.get("currentIndex") or 0) + delta
        if 0 <= index < len(entries):
            await self._live.call(
                "Page.navigateToHistoryEntry", {"entryId": entries[index]["id"]}, self._page
            )

    async def open_tab(self, url: str = "") -> str:
        opener = self._active
        created = await self._live.call("Target.createTarget", {"url": url or _HOME})
        target_id = created["targetId"]
        await self._register(target_id, url)
        tab = next((item for item in self._tabs.values() if item.target == target_id), None)
        if tab is None:
            return ""
        self._tabs = _with_opener(self._tabs, tab, opener, blank=not url)
        await self.switch_tab(tab.id)
        return tab.id

    async def reorder(self, ids: list[str]):
        ordered = {item: self._tabs[item] for item in ids if item in self._tabs}
        for tab_id, tab in self._tabs.items():
            ordered.setdefault(tab_id, tab)
        self._tabs = ordered
        self._publish(("state", self.status()))

    async def close_tab(self, tab_id: str):
        tab = self._tabs.get(tab_id)
        if tab is not None:
            await self._live.call("Target.closeTarget", {"targetId": tab.target})

    async def switch_tab(self, tab_id: str):
        if tab_id not in self._tabs or tab_id == self._active:
            return
        _pick(self._tabs, self._active, tab_id)
        async with self._lock:
            await self._stop_stream()
            self._active = tab_id
            self._capture_failed = False
            await self._live.call("Target.activateTarget", {"targetId": self._tabs[tab_id].target})
            await self._start_stream()
        await self._refresh()

    async def resize(self, width: int, height: int, scale: float):
        async with self._lock:
            if self.running:
                await self._apply_viewport(width, height, scale)

    async def mouse(self, payload: dict):
        params = {
            "type": payload.get("event") or "mouseMoved",
            "x": float(payload.get("x") or 0),
            "y": float(payload.get("y") or 0),
            "button": payload.get("button") or "none",
            "buttons": int(payload.get("buttons") or 0),
            "clickCount": int(payload.get("clickCount") or 0),
            "modifiers": int(payload.get("modifiers") or 0),
        }
        if params["type"] == "mouseWheel":
            params["deltaX"] = float(payload.get("deltaX") or 0)
            params["deltaY"] = float(payload.get("deltaY") or 0)
        if params["type"] in _UNANSWERED_MOUSE:
            await self._live.post("Input.dispatchMouseEvent", params, self._page)
        else:
            await self._live.call("Input.dispatchMouseEvent", params, self._page)

    async def touch(self, payload: dict):
        points = [
            {"x": float(point.get("x") or 0), "y": float(point.get("y") or 0), "id": int(point.get("id") or 0)}
            for point in payload.get("points") or []
            if isinstance(point, dict)
        ]
        await self._live.call(
            "Input.dispatchTouchEvent",
            {"type": payload.get("event") or "touchEnd", "touchPoints": points, "modifiers": int(payload.get("modifiers") or 0)},
            self._page,
        )

    def feed_ok(self, token: str, host: str) -> bool:
        return host in _LOOPBACK and hmac.compare_digest(token, self._feed_token)

    def feed_attached(self, feed: Any):
        self._feed = feed

    def feed_detached(self, feed: Any):
        if self._feed is not feed:
            return
        self._feed = None
        if self._streaming != "video" or not self._watchers:
            return
        if not self._feed_chunks:
            self._capture_failed = True
        self._spawn(self._recover_capture())

    def video(self, chunk: bytes):
        self._feed_chunks += 1
        self._publish(("video", (frames.is_key(chunk), chunk)))

    def stream_info(self, info: dict):
        self._stream_info = info
        self._publish(("stream", info))

    def ask_key(self):
        feed = self._feed
        if feed is not None:
            self._spawn(self._tell_feed(feed, "key"))

    async def _tell_feed(self, feed: Any, text: str):
        with suppress(Exception):
            await feed.send_text(text)

    async def key(self, payload: dict):
        params = {
            "type": payload.get("event") or "keyDown",
            "key": payload.get("key") or "",
            "code": payload.get("code") or "",
            "modifiers": int(payload.get("modifiers") or 0),
            "windowsVirtualKeyCode": int(payload.get("keyCode") or 0),
            "nativeVirtualKeyCode": int(payload.get("keyCode") or 0),
        }
        text = payload.get("text")
        if text:
            params["text"] = text
            params["unmodifiedText"] = text
        await self._live.call("Input.dispatchKeyEvent", params, self._page)

    async def clip(self, cut: bool):
        page = self._page
        if not page:
            return
        picked = await self._live.call(
            "Runtime.evaluate",
            {"expression": "String(document.getSelection() || '')", "returnByValue": True},
            page,
        )
        text = (picked.get("result") or {}).get("value") or ""
        if cut and text:
            await self._live.call(
                "Runtime.evaluate", {"expression": "document.execCommand('cut')"}, page
            )
        self._publish(("clipboard", {"text": text}))

    async def insert(self, text: str):
        if text:
            await self._live.call("Input.insertText", {"text": text}, self._page)

    async def _launch(self):
        binary = executable()
        if binary is None:
            raise RuntimeError("no_browser")
        profile = paths.BROWSER_PROFILE_DIR
        profile.mkdir(parents=True, exist_ok=True)
        await _close_stale(BROWSER_DEBUG_PORT)
        arguments = [
            binary,
            f"--remote-debugging-port={BROWSER_DEBUG_PORT}",
            "--enable-unsafe-extension-debugging",
            f"--allowlisted-extension-id={_EXTENSION_ID}",
            f"--user-data-dir={profile}",
            "--remote-allow-origins=*",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-timer-throttling",
            "--disable-renderer-backgrounding",
            _HOME,
        ]
        if BROWSER_HEADLESS:
            arguments.insert(1, "--headless=new")
        creation = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self._process = subprocess.Popen(
            arguments,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creation,
        )
        process_job.tie(self._process.pid)

        loop = asyncio.get_running_loop()
        announced: asyncio.Future = loop.create_future()
        threading.Thread(target=_watch_stderr, args=(self._process.stderr, loop, announced), daemon=True).start()
        try:
            target = await asyncio.wait_for(announced, _LAUNCH_TIMEOUT)
        except TimeoutError:
            target = None
        if target is None:
            await self._teardown()
            raise RuntimeError("no_endpoint")

        socket = await connect(target, max_size=None, ping_interval=None, compression=None)
        self._cdp = _Cdp(socket)
        self._tasks = [
            asyncio.create_task(self._pump()),
            asyncio.create_task(self._consume()),
            asyncio.create_task(self._answer_waiting()),
        ]
        self._agent = (await self._live.call("Browser.getVersion")).get("userAgent") or ""
        await self._live.call("Browser.setDownloadBehavior", {"behavior": "deny", "eventsEnabled": True})
        logger.info(f"browser: attached to {binary}")
        with suppress(Exception):
            await self._live.call("Extensions.loadUnpacked", {"path": str(paths.CAPTURE_DIR)})

    async def _find_capturer(self) -> str:
        if self._capturer:
            return self._capturer
        with suppress(RuntimeError):
            await self._live.call("ServiceWorker.enable")
        self._worker = asyncio.get_running_loop().create_future()
        found = await self._live.call("Target.getTargets")
        for info in found.get("targetInfos") or []:
            self._notice_worker(info)
        try:
            worker = await asyncio.wait_for(self._worker, _CAPTURER_TIMEOUT)
        except TimeoutError:
            return ""
        attached = await self._live.call("Target.attachToTarget", {"targetId": worker, "flatten": True})
        self._capturer = attached["sessionId"]
        return self._capturer

    def _notice_worker(self, info: dict) -> None:
        if info.get("type") != "service_worker" or _EXTENSION_ID not in (info.get("url") or ""):
            return
        if self._worker is not None and not self._worker.done():
            self._worker.set_result(info["targetId"])

    async def _discover(self):
        self._known = {tab.target for tab in self._tabs.values()}
        await self._live.call("Target.setDiscoverTargets", {"discover": True, "filter": [{"type": "service_worker"}]})
        await self._find_capturer()
        await self._live.call("Target.setDiscoverTargets", {"discover": False})
        await self._live.call("Target.setDiscoverTargets", {"discover": True})
        found = await self._live.call("Target.getTargets")
        for info in found.get("targetInfos") or []:
            if info.get("type") == "page":
                await self._register(info["targetId"], info.get("url") or "", info.get("title") or "")
        if not self._tabs:
            created = await self._live.call("Target.createTarget", {"url": _HOME})
            await self._register(created["targetId"])
        if not self._active and self._tabs:
            self._active = next(iter(self._tabs))

    async def _register(self, target_id: str, url: str = "", title: str = "") -> _Tab | None:
        async with self._registry:
            return await self._attach(target_id, url, title)

    async def _attach(self, target_id: str, url: str, title: str) -> _Tab | None:
        if target_id in self._known:
            return None
        self._known.add(target_id)
        try:
            attached = await self._live.call(
                "Target.attachToTarget", {"targetId": target_id, "flatten": True}
            )
        except RuntimeError:
            self._known.discard(target_id)
            return None
        self._counter += 1
        tab = _Tab(
            id=f"t{self._counter}", target=target_id, session=attached["sessionId"], url=url, title=title
        )
        self._tabs[tab.id] = tab
        await self._live.call("Page.enable", {}, tab.session)
        await self._live.call("Runtime.enable", {}, tab.session)
        await self._live.call("Fetch.enable", _PAUSED_DOCUMENTS, tab.session)
        await self._live.call("Target.setAutoAttach", _FRAME_ATTACH, tab.session)
        for binding, script in (
            (_CURSOR_BINDING, _CURSOR_SCRIPT),
            (_EDITING_BINDING, _EDITING_SCRIPT),
            (_ICON_BINDING, _ICON_WATCH),
            (_HOLD_BINDING, _HOLD_WATCH),
            ("", _BLOBS_KEEP),
        ):
            if binding:
                await self._live.call("Runtime.addBinding", {"name": binding}, tab.session)
            await self._live.call("Page.addScriptToEvaluateOnNewDocument", {"source": script}, tab.session)
            await self._live.call("Runtime.evaluate", {"expression": script}, tab.session)
        if self._device:
            await self._emulate(tab.session)
            if url and not url.startswith("about:"):
                await self._live.call("Page.reload", {}, tab.session)
        return tab

    def _spawn(self, work):
        spawn(work, self._icons)

    async def _favicon(self, tab: _Tab, url: str):
        if url == tab.icon:
            return
        tab.icon = url
        tab.favicon = await asyncio.to_thread(_fetch_icon, url, self._agent) if url else ""
        if self._tabs.get(tab.id) is tab:
            self._publish(("state", self.status()))

    async def _drop(self, target_id: str):
        self._known.discard(target_id)
        gone = next((item for item in self._tabs.values() if item.target == target_id), None)
        if gone is None:
            return
        following = _after(self._tabs, gone)
        self._tabs.pop(gone.id, None)
        self._chat_tabs ={chat: tab for chat, tab in self._chat_tabs.items() if tab != gone.id}
        if self._active != gone.id:
            self._publish(("state", self.status()))
            return
        self._active = following
        if not self._active:
            self._publish(("state", self.status()))
            await self.open_tab()
            return
        await self._start_stream()
        await self._refresh()

    def _viewport(self) -> tuple[int, int, float]:
        device = _DEVICES.get(self._device)
        if device is None:
            return max(1, round(self._width * self._scale)), max(1, round(self._height * self._scale)), 1.0
        return device["width"], device["height"], device["scale"]

    def _metrics(self) -> tuple[int, int, dict]:
        width, height, scale = self._viewport()
        return round(width * scale), round(height * scale), {
            "width": width,
            "height": height,
            "deviceScaleFactor": scale,
            "mobile": self._device in _DEVICES,
        }

    async def _fit_window(self):
        tab = self._tabs.get(self._active)
        if tab is None:
            return
        width, height, _ = self._viewport()
        await self._live.call("Emulation.clearDeviceMetricsOverride", {}, tab.session)
        window = (await self._live.call("Browser.getWindowForTarget", {"targetId": tab.target})).get("windowId")
        wanted = inner = (_aligned(width), _aligned(height))
        for _ in range(_FIT_ATTEMPTS):
            bounds = {
                "width": wanted[0] + self._frame_extra[0],
                "height": wanted[1] + self._frame_extra[1],
                "windowState": "normal",
            }
            await self._live.call("Browser.setWindowBounds", {"windowId": window, "bounds": bounds})
            measured = await self._live.call(
                "Runtime.evaluate",
                {"expression": _settled_size(*wanted), "awaitPromise": True, "returnByValue": True},
                tab.session,
            )
            got = (measured.get("result") or {}).get("value")
            inner = (int(got[0]), int(got[1])) if isinstance(got, list) and len(got) == 2 else inner
            if inner == wanted:
                break
            actual = (await self._live.call("Browser.getWindowBounds", {"windowId": window})).get("bounds") or {}
            if actual.get("width") and actual.get("height"):
                self._frame_extra = (int(actual["width"]) - inner[0], int(actual["height"]) - inner[1])
            if inner[0] > width:
                wanted = (_aligned(inner[0]), _aligned(height * inner[0] / width))
        self._inner = inner

    async def _capture(self) -> bool:
        if not self._capturer:
            return False
        _, _, scale = self._viewport()
        options = {
            "width": _aligned(self._inner[0] * scale),
            "height": _aligned(self._inner[1] * scale),
            "feed": f"ws://127.0.0.1:{PORT}{FEED_PATH}/{self._feed_token}",
            "motion": _VIDEO_MOTION_QUANTIZER,
            "still": _VIDEO_STILL_QUANTIZER,
        }
        try:
            result = await self._live.call(
                "Runtime.evaluate",
                {"expression": f"__capture({json.dumps(options)})", "awaitPromise": True, "returnByValue": True},
                self._capturer,
            )
        except RuntimeError:
            return False
        value = (result.get("result") or {}).get("value")
        if result.get("exceptionDetails") or not isinstance(value, dict) or value.get("error"):
            return False
        self._feed_chunks = 0
        self._streaming = "video"
        return True

    async def _recover_capture(self):
        async with self._lock:
            await self._stop_stream()
            await self._find_capturer()
            await self._start_stream()

    async def set_picking(self, enabled: bool):
        page = self._page
        if not page:
            return
        self._picking = enabled
        await self._live.call("DOM.enable", {}, page)
        await self._live.call("Overlay.enable", {}, page)
        await self._live.call(
            "Overlay.setInspectMode",
            {"mode": "searchForNode" if enabled else "none", "highlightConfig": _HIGHLIGHT},
            page,
        )
        self._publish(("state", self.status()))

    async def _picked(self, backend_node_id: int, session: str):
        self._picking = False
        await self._live.call(
            "Overlay.setInspectMode", {"mode": "none", "highlightConfig": _HIGHLIGHT}, session
        )
        resolved = await self._live.call("DOM.resolveNode", {"backendNodeId": backend_node_id}, session)
        handle = (resolved.get("object") or {}).get("objectId")
        if handle:
            described = await self._live.call(
                "Runtime.callFunctionOn",
                {"objectId": handle, "functionDeclaration": _DESCRIBE, "returnByValue": True},
                session,
            )
            body = (described.get("result") or {}).get("value")
            if body:
                self._publish(("picked", json.loads(body)))
        self._publish(("state", self.status()))

    async def set_device(self, name: str):
        if name == self._device or (name and name not in _DEVICES):
            return
        async with self._lock:
            self._device = name if name in _DEVICES else ""
            await self._stop_stream()
            tabs = list(self._tabs.values())
            for tab in tabs:
                await self._emulate(tab.session)
            await self._start_stream()
        for tab in tabs:
            with suppress(RuntimeError):
                await self._live.call("Page.reload", {}, tab.session)
        self._publish(("state", self.status()))

    def _major(self) -> str:
        found = _MAJOR.search(self._agent)
        return found.group(1) if found else _FALLBACK_MAJOR

    async def _emulate(self, session: str):
        device = _DEVICES.get(self._device)
        touch = device is not None
        await self._live.call(
            "Emulation.setTouchEmulationEnabled",
            {"enabled": touch, "maxTouchPoints": 5 if touch else 1},
            session,
        )
        await self._live.call(
            "Emulation.setEmitTouchEventsForMouse",
            {"enabled": touch, "configuration": "mobile" if touch else "desktop"},
            session,
        )
        await self._live.call(
            "Emulation.setUserAgentOverride",
            _agent_of(device, self._major()) if device else {"userAgent": ""},
            session,
        )
        if self._video_able():
            await self._live.call("Emulation.clearDeviceMetricsOverride", {}, session)
        else:
            await self._live.call("Emulation.setDeviceMetricsOverride", self._metrics()[2], session)

    async def _start_stream(self):
        page = self._page
        if not page:
            return
        self._streaming = ""
        raster_width, raster_height, metrics = self._metrics()
        if self._video_able():
            await self._fit_window()
        else:
            await self._live.call("Emulation.setDeviceMetricsOverride", metrics, page)
        if not self._watchers:
            return
        if self._video_able() and await self._capture():
            await self._kick()
            return
        await self._live.call(
            "Page.startScreencast",
            {
                "format": "jpeg",
                "quality": BROWSER_QUALITY,
                "maxWidth": raster_width,
                "maxHeight": raster_height,
                "everyNthFrame": 1,
            },
            page,
        )
        self._streaming = "jpeg"
        await self._kick()

    async def shot(self, tab_id: str = "") -> bytes:
        page = self._session_of(tab_id)
        if not page:
            return b""
        try:
            taken = await self._live.call(
                "Page.captureScreenshot", {"format": "jpeg", "quality": BROWSER_QUALITY}, page
            )
        except (RuntimeError, ConnectionClosed, OSError):
            return b""
        return base64.b64decode(taken.get("data") or "")

    async def text(self, tab_id: str = "") -> str:
        page = self._session_of(tab_id)
        if not page:
            return ""
        read = await self._live.call(
            "Runtime.evaluate",
            {"expression": "String(document.body ? document.body.innerText : '')", "returnByValue": True},
            page,
        )
        return (read.get("result") or {}).get("value") or ""

    async def _kick(self):
        if not self._watchers:
            return
        frame = await self.shot()
        if frame:
            self._publish(("frame", (self._frames, frame)))

    async def _stop_stream(self):
        self._unacked = []
        streaming, self._streaming = self._streaming, ""
        if streaming == "video":
            if self._capturer:
                with suppress(RuntimeError):
                    await self._live.call("Runtime.evaluate", {"expression": "__stop()", "awaitPromise": True}, self._capturer)
            return
        page = self._page
        if page:
            try:
                await self._live.call("Page.stopScreencast", {}, page)
            except RuntimeError:
                pass

    async def _apply_viewport(self, width: int, height: int, scale: float, force: bool = False):
        width = max(_MIN_WIDTH, int(width or _DEFAULT_WIDTH))
        height = max(_MIN_HEIGHT, int(height or _DEFAULT_HEIGHT))
        scale = min(_MAX_SCALE, max(1.0, float(scale or 1.0)))
        if not force and (width, height, scale) == (self._width, self._height, self._scale):
            return
        self._width, self._height, self._scale = width, height, scale
        self._capture_failed = False
        await self._stop_stream()
        await self._start_stream()
        self._publish(("state", self.status()))

    async def _pump(self):
        cdp = self._live
        try:
            await cdp.pump()
        except (ConnectionClosed, OSError):
            pass
        finally:
            cdp.fail_pending(ConnectionClosed(None, None))
            self._publish(("state", {**self.status(), "running": False}))

    async def _answer_waiting(self):
        cdp = self._live
        while True:
            message = await cdp.waiting.get()
            params = message.get("params") or {}
            if message.get("method") == "Fetch.requestPaused":
                self._spawn(self._paused(params, message.get("sessionId") or ""))
            elif (params.get("targetInfo") or {}).get("type") == "iframe":
                self._spawn(self._attach_frame(params.get("sessionId") or ""))

    async def _attach_frame(self, session: str):
        cdp = self._cdp
        if cdp is None or not session:
            return
        with suppress(RuntimeError, ConnectionClosed, OSError):
            await cdp.call("Page.enable", {}, session)
            await cdp.call("Runtime.enable", {}, session)
            await cdp.call("Fetch.enable", _PAUSED_DOCUMENTS, session)
            await cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source": _BLOBS_KEEP}, session)
            await cdp.call("Target.setAutoAttach", _FRAME_ATTACH, session)
        with suppress(RuntimeError, ConnectionClosed, OSError):
            await cdp.call("Runtime.runIfWaitingForDebugger", {}, session)

    def _forget_contexts(self, session: str, context: int | None = None):
        for frame, (owner, kept) in list(self._contexts.items()):
            if owner == session and context in (None, kept):
                del self._contexts[frame]

    async def _paused(self, params: dict, session: str):
        cdp = self._cdp
        if cdp is None:
            return
        request_id = params.get("requestId") or ""
        request = params.get("request") or {}
        headers = {str(item.get("name")).lower(): str(item.get("value")) for item in params.get("responseHeaders") or []}
        status = int(params.get("responseStatusCode") or 0)
        if request.get("method") not in _REFETCHED_METHODS and _saved_as_file(status, headers):
            with suppress(RuntimeError, ConnectionClosed, OSError):
                taken = await cdp.call("Fetch.takeResponseBodyAsStream", {"requestId": request_id}, session)
                url = request.get("url") or ""
                self._announce(_Stream(handle=taken["stream"], session=session, url=url, headers=headers, paused=request_id))
                return
        with suppress(RuntimeError, ConnectionClosed, OSError):
            await cdp.call("Fetch.continueRequest", {"requestId": request_id}, session)

    async def _consume(self):
        while True:
            message = await self._live.events.get()
            method = message.get("method")
            params = message.get("params") or {}
            session = message.get("sessionId") or ""
            try:
                await self._handle(method, params, session)
            except (ConnectionClosed, OSError) as exc:
                logger.info(f"browser: stream closed ({exc})")
                return
            except (RuntimeError, KeyError) as exc:
                logger.info(f"browser: {method} failed ({exc})")

    async def _handle(self, method: str, params: dict, session: str):
        if method == "Page.screencastFrame":
            if session != self._page:
                return
            self._frames += 1
            self._unacked.append((self._frames, params.get("sessionId"), session))
            self._publish(("frame", (self._frames, base64.b64decode(params.get("data") or ""))))
            return
        if method == "Runtime.bindingCalled":
            if params.get("name") == _CURSOR_BINDING and session == self._page:
                self._publish(("cursor", {"shape": params.get("payload") or "auto"}))
            elif params.get("name") == _EDITING_BINDING and session == self._page:
                self._publish(("editing", _editing(params.get("payload") or "")))
            elif params.get("name") == _ICON_BINDING:
                tab = next((item for item in self._tabs.values() if item.session == session), None)
                if tab is not None:
                    self._spawn(self._favicon(tab, params.get("payload") or ""))
            elif params.get("name") == _HOLD_BINDING and session == self._page:
                with suppress(ValueError):
                    self._tell_driver(("hold", json.loads(params.get("payload") or "{}")))
            return
        if method == "Browser.downloadWillBegin":
            self._spawn(self._will_download(params))
            return
        if method == "Runtime.executionContextCreated":
            context = params.get("context") or {}
            aux = context.get("auxData") or {}
            if aux.get("isDefault") and aux.get("frameId"):
                self._contexts[aux["frameId"]] = (session, int(context["id"]))
            return
        if method == "Runtime.executionContextDestroyed":
            self._forget_contexts(session, params.get("executionContextId"))
            return
        if method == "Runtime.executionContextsCleared":
            self._forget_contexts(session)
            return
        if method == "Overlay.inspectNodeRequested" and session == self._page:
            await self._picked(int(params.get("backendNodeId") or 0), session)
            return
        if method == "Target.detachedFromTarget":
            self._forget_contexts(params.get("sessionId") or "")
        if method == "Target.detachedFromTarget" and params.get("sessionId") == self._capturer:
            self._capturer = ""
            if self._streaming == "video":
                self._spawn(self._recover_capture())
            return
        if method == "Target.targetCreated":
            info = params.get("targetInfo") or {}
            self._notice_worker(info)
            if info.get("type") == "page":
                tab = await self._register(info["targetId"], info.get("url") or "", info.get("title") or "")
                opener = next((item.id for item in self._tabs.values() if item.target == info.get("openerId")), "")
                if tab is not None and opener:
                    self._tabs = _with_opener(self._tabs, tab, opener, blank=False)
                if tab is not None and self._idle():
                    await self.switch_tab(tab.id)
                self._publish(("state", self.status()))
            return
        if method == "Target.targetDestroyed":
            await self._drop(params.get("targetId") or "")
            return
        if method == "Target.targetInfoChanged":
            info = params.get("targetInfo") or {}
            tab = next((item for item in self._tabs.values() if item.target == info.get("targetId")), None)
            if tab is not None:
                tab.url = info.get("url") or tab.url
                tab.title = info.get("title") or ""
                self._publish(("state", self.status()))
            return
        if method in _PAGE_EVENTS and session == self._page:
            if method == "Page.loadEventFired":
                self._loaded.set()
            self._schedule(method == "Page.loadEventFired")

    def _idle(self) -> bool:
        tab = self._tabs.get(self._active)
        return tab is None or not tab.url or tab.url.startswith("about:")

    def _schedule(self, loaded: bool):
        self._load_pending = self._load_pending or loaded
        if self._settling is not None and not self._settling.done():
            return
        self._settling = asyncio.create_task(self._settle())

    async def _settle(self):
        while True:
            loaded, self._load_pending = self._load_pending, False
            try:
                await self._refresh()
                if loaded and self._watchers and self._streaming != "video":
                    async with self._lock:
                        await self._stop_stream()
                        await self._start_stream()
            except (RuntimeError, ConnectionClosed, OSError, KeyError):
                return
            if not self._load_pending:
                return

    async def _refresh(self):
        page = self._page
        if not page:
            return
        history = await self._live.call("Page.getNavigationHistory", {}, page)
        entries = history.get("entries") or []
        index = int(history.get("currentIndex") or 0)
        current = entries[index] if 0 <= index < len(entries) else {}
        tab = self._tabs.get(self._active)
        if tab is not None:
            tab.url = current.get("url") or ""
            tab.title = current.get("title") or ""
        self._back = index > 0
        self._forward = index < len(entries) - 1
        self._publish(("state", self.status()))

    async def _read(self, stream: _Stream) -> AsyncIterator[bytes]:
        if stream.data is not None:
            yield stream.data
            return
        try:
            while self._cdp is not None:
                chunk = await self._live.call("IO.read", {"handle": stream.handle, "size": _STREAM_CHUNK}, stream.session)
                data = chunk.get("data") or ""
                if data:
                    yield base64.b64decode(data) if chunk.get("base64Encoded") else data.encode("utf-8")
                if chunk.get("eof"):
                    break
        finally:
            await self._release(stream)

    async def _release(self, stream: _Stream):
        cdp = self._cdp
        if cdp is None or not stream.handle:
            return
        with suppress(RuntimeError, ConnectionClosed, OSError):
            await cdp.call("IO.close", {"handle": stream.handle}, stream.session)
        if stream.paused:
            with suppress(RuntimeError, ConnectionClosed, OSError):
                await cdp.call("Fetch.failRequest", {"requestId": stream.paused, "errorReason": "Aborted"}, stream.session)

    def _served(self, stream: _Stream) -> RemoteFile:
        decoded = stream.headers.get("content-encoding", "identity").lower() != "identity"
        headers = {
            name: stream.headers[name]
            for name in _SERVED_HEADERS
            if stream.headers.get(name) and not (decoded and name == "content-length")
        }
        return RemoteFile(status=200, headers=headers, body=self._read(stream))

    async def _load(self, url: str, session: str) -> _Stream | None:
        if self._cdp is None or not session:
            return None
        try:
            tree = await self._live.call("Page.getFrameTree", {}, session)
            frame = ((tree.get("frameTree") or {}).get("frame") or {}).get("id") or ""
            loaded = await self._live.call(
                "Network.loadNetworkResource",
                {"frameId": frame, "url": url, "options": {"disableCache": False, "includeCredentials": True}},
                session,
            )
        except RuntimeError:
            return None
        resource = loaded.get("resource") or {}
        status = int(resource.get("httpStatusCode") or 0)
        if not resource.get("success") or not resource.get("stream") or status >= 400:
            return None
        headers = {str(name).lower(): str(value) for name, value in (resource.get("headers") or {}).items()}
        return _Stream(handle=resource["stream"], session=session, url=url, headers=headers)

    async def open_file(self, url: str) -> RemoteFile | None:
        stream = await self._load(url, self._page)
        return None if stream is None else self._served(stream)

    def take_download(self, token: str) -> RemoteFile | None:
        stream = self._downloads.pop(token, None)
        return None if stream is None else self._served(stream)

    def _expire(self, token: str):
        stream = self._downloads.pop(token, None)
        if stream is not None:
            self._spawn(self._release(stream))

    def _announce(self, stream: _Stream):
        token = secrets.token_urlsafe(16)
        self._downloads[token] = stream
        asyncio.get_running_loop().call_later(_UNCLAIMED_SECONDS, self._expire, token)
        kind = stream.headers.get("content-type", "").split(";")[0].strip().lower()
        extension = (mimetypes.guess_extension(kind) or "").lstrip(".") if kind and kind != _GENERIC_TYPE else ""
        self._tell_driver(
            (
                "download",
                {
                    "token": token,
                    "url": stream.url,
                    "disposition": stream.headers.get("content-disposition", ""),
                    "extension": extension,
                },
            )
        )

    @staticmethod
    async def _object(cdp: _Cdp, expression: str, session: str, context: int | None = None) -> str | None:
        params: dict[str, Any] = {"expression": expression, "awaitPromise": True}
        if context is not None:
            params["contextId"] = context
        found = await cdp.call("Runtime.evaluate", params, session)
        return None if found.get("exceptionDetails") else (found.get("result") or {}).get("objectId")

    async def _blob(self, url: str, frame: str) -> _Stream | None:
        cdp = self._cdp
        session, context = self._contexts.get(frame, (self._page, None))
        if cdp is None or not session:
            return None
        try:
            blob = await self._object(cdp, _BLOB_KEPT.format(url=json.dumps(url)), session, context)
            if blob is None and frame:
                world = await cdp.call("Page.createIsolatedWorld", {"frameId": frame, "worldName": _BLOB_WORLD}, session)
                blob = await self._object(cdp, _BLOB_READ.format(url=json.dumps(url)), session, world["executionContextId"])
            if blob is None:
                return None
            facts = await cdp.call(
                "Runtime.callFunctionOn",
                {"objectId": blob, "functionDeclaration": _BLOB_FACTS, "returnByValue": True},
                session,
            )
            handle = f"blob:{(await cdp.call('IO.resolveBlob', {'objectId': blob}, session))['uuid']}"
        except (RuntimeError, KeyError):
            return None
        kind, size = (facts.get("result") or {}).get("value") or ["", 0]
        headers = {"content-type": kind or _GENERIC_TYPE, "content-length": str(size)}
        return _Stream(handle=handle, session=session, url=url, headers=headers)

    async def _will_download(self, params: dict):
        url = params.get("url") or ""
        if url.startswith(("http://", "https://")):
            stream = await self._load(url, self._page)
        elif url.startswith("blob:"):
            stream = await self._blob(url, params.get("frameId") or "")
        elif url.startswith("data:"):
            stream = _data_stream(url)
        else:
            return
        if stream is None:
            return
        suggested = params.get("suggestedFilename") or ""
        if suggested and not stream.headers.get("content-disposition"):
            stream.headers["content-disposition"] = f"attachment; filename*=UTF-8''{quote(suggested)}"
        self._announce(stream)

    def _publish(self, item: tuple[str, Any]):
        kind = item[0]
        key_wanted = False
        for queue in list(self._subscribers):
            pending = []
            while not queue.empty():
                pending.append(queue.get_nowait())
            if kind == "frame":
                pending = [entry for entry in pending if entry[0] != "frame"]
            elif kind == "video":
                waiting = sum(1 for entry in pending if entry[0] == "video")
                if item[1][0]:
                    pending = [entry for entry in pending if entry[0] != "video"]
                elif waiting >= _VIDEO_BACKLOG:
                    pending = [entry for entry in pending if entry[0] != "video"]
                    key_wanted = True
                    for entry in pending:
                        queue.put_nowait(entry)
                    continue
            for entry in pending:
                queue.put_nowait(entry)
            queue.put_nowait(item)
        if key_wanted:
            self.ask_key()

    async def _teardown(self):
        cdp, process, tasks = self._cdp, self._process, self._tasks
        self._cdp, self._process, self._tasks = None, None, []
        self._tabs = {}
        self._known = set()
        self._active = ""
        self._back = self._forward = False
        self._capturer = ""
        self._streaming = ""
        self._capture_failed = False
        self._inner = (0, 0)
        self._downloads = {}
        self._contexts = {}

        if cdp is not None:
            try:
                await asyncio.wait_for(cdp.call("Browser.close"), _CLOSE_TIMEOUT)
            except (TimeoutError, ConnectionClosed, OSError, RuntimeError):
                pass
        for task in [*tasks, *self._icons]:
            task.cancel()
        if cdp is not None:
            try:
                await cdp.close()
            except (ConnectionClosed, OSError, RuntimeError):
                pass
        if process is not None and process.poll() is None:
            try:
                await asyncio.wait_for(asyncio.to_thread(process.wait), _CLOSE_TIMEOUT)
            except TimeoutError:
                await asyncio.to_thread(process_tree.terminate, process.pid, _CLOSE_TIMEOUT)


session = BrowserSession()
