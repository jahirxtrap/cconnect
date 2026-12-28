import asyncio
import io
import math
import time
from collections.abc import Awaitable
from contextlib import suppress
from typing import Any

from loguru import logger
lazy from PIL import Image, UnidentifiedImageError

from core.config import BROWSER_QUALITY
from services import frames, wda
from services.device_screen import FRAME, HOME, POWER, SCREEN_FAILED, STATE, VOLUME_DOWN, VOLUME_UP
from services.devices import DeviceError

DOWN = "down"
MOVE = "move"
UP = "up"
CANCEL = "cancel"
SIZE_PARAM = "size"
CAPTURE_SETTINGS = {"mjpegFixOrientation": True, "mjpegServerFramerate": 30, "mjpegServerScreenshotQuality": BROWSER_QUALITY}
SCALING_SETTING = "mjpegScalingFactor"

_MIN_STEP_MS = 16
_SCROLL_SHARE = 0.25
_SCROLL_LIMIT = 0.8
_SCROLL_GATHER_SECONDS = 0.12
_SCROLL_MS = 250
_DEFAULT_SCALING = 50
_MIN_SCALING = 10
_FULL_SCALING = 100
_TYPED = {"Enter": "\n", "Backspace": "\b", "Tab": "\t"}
_BUTTONS = {VOLUME_UP: wda.VOLUME_UP, VOLUME_DOWN: wda.VOLUME_DOWN}
_STREAM_ENDED = "the screen stream ended"
_FIRST_FRAME_SECONDS = 15.0
_NO_IMAGE = "the iPhone sent no image"


def _jpeg_size(data: bytes) -> tuple[int, int]:
    try:
        with Image.open(io.BytesIO(data)) as image:
            return image.size
    except (UnidentifiedImageError, OSError):
        return 0, 0


def _clamped(value: float, limit: float) -> float:
    return min(max(value, 0.0), limit)


class IphoneScreen:
    def __init__(self, serial: str, link: wda.Link, screen_path: str, tunes_capture: bool):
        self.serial = serial
        self._link = link
        self._wda = wda.Wda(link)
        self._screen_path = screen_path
        self._tunes_capture = tunes_capture
        self._subscribers: set[asyncio.Queue] = set()
        self._scroll = (0, 0, 0.0, 0.0)
        self._scrolling: asyncio.TimerHandle | None = None
        self._reader: asyncio.Task | None = None
        self._frame = b""
        self._size = (0, 0)
        self._points = (0.0, 0.0)
        self._failure: str | None = None
        self._touches: dict[int, list[wda.TouchPoint]] = {}
        self._moved: dict[int, float] = {}
        self._released: set[int] = set()
        self._work: set[asyncio.Task] = set()

    def use_token(self, token: str) -> None:
        self._link = self._link._replace(token=token)
        self._wda.use_token(token)

    @property
    def running(self) -> bool:
        return self._reader is not None and not self._reader.done()

    def status(self) -> dict:
        width, height = self._size
        return {"type": STATE, "serial": self.serial, "running": self.running, "name": "", "width": width, "height": height, "codec": "", "failure": self._failure}

    async def watch(self, viewer: asyncio.Queue, video: bool, width: int, height: int) -> None:
        self._subscribers.add(viewer)
        if not self.running:
            self._failure = None
            self._frame = b""
            size = max(width, height)
            try:
                self._points = await self._wda.window_size()
                if self._tunes_capture:
                    await self._tune(size)
            except wda.WdaError as exc:
                raise DeviceError(SCREEN_FAILED, exc.detail) from exc
            path = self._screen_path if self._tunes_capture or not size else f"{self._screen_path}?{SIZE_PARAM}={size}"
            self._reader = asyncio.create_task(self._read(path))
        elif self._frame:
            viewer.put_nowait((FRAME, frames.JPEG_KIND + self._frame))
        viewer.put_nowait((STATE, self.status()))

    async def unwatch(self, viewer: asyncio.Queue) -> None:
        self._subscribers.discard(viewer)
        if not self._subscribers:
            await self.stop()

    async def stop(self) -> None:
        reader, self._reader = self._reader, None
        if reader is not None:
            reader.cancel()
            with suppress(asyncio.CancelledError):
                await reader
        self._touches.clear()
        self._released.clear()
        if self._scrolling is not None:
            self._scrolling.cancel()
            self._scrolling = None

    async def close(self) -> None:
        await self.stop()
        for task in list(self._work):
            task.cancel()
        await self._wda.close()

    async def _tune(self, size: int) -> None:
        longest = max(self._points) * float((await self._wda.screen()).get("scale") or 1)
        scaling = min(max(math.ceil(100 * size / longest), _MIN_SCALING), _FULL_SCALING) if size and longest else _DEFAULT_SCALING
        await self._wda.apply_settings({**CAPTURE_SETTINGS, SCALING_SETTING: scaling})

    async def _read(self, path: str) -> None:
        stream = wda.mjpeg_frames(self._link, path)
        try:
            self._show(await asyncio.wait_for(anext(stream), _FIRST_FRAME_SECONDS))
            async for jpeg in stream:
                self._show(jpeg)
            self._failure = _STREAM_ENDED
        except StopAsyncIteration:
            self._failure = _STREAM_ENDED
        except TimeoutError:
            self._failure = _NO_IMAGE
        except wda.WdaError as exc:
            self._failure = exc.detail
        self._publish((STATE, self.status()))

    def _show(self, jpeg: bytes) -> None:
        if jpeg == self._frame:
            return
        self._frame = jpeg
        size = _jpeg_size(jpeg)
        if size != self._size:
            self._size = size
            self._publish((STATE, self.status()))
        self._publish((FRAME, frames.JPEG_KIND + jpeg))

    def _publish(self, item: tuple[str, Any]) -> None:
        for viewer in list(self._subscribers):
            pending = []
            while not viewer.empty():
                pending.append(viewer.get_nowait())
            if item[0] == FRAME:
                pending = [entry for entry in pending if entry[0] != FRAME]
            for entry in pending:
                viewer.put_nowait(entry)
            viewer.put_nowait(item)

    def _spawn(self, work: Awaitable[None]) -> None:
        task = asyncio.ensure_future(work)
        self._work.add(task)
        task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task) -> None:
        self._work.discard(task)
        if not task.cancelled() and isinstance(task.exception(), wda.WdaError):
            logger.warning(f"iPhone {self.serial} ignored a command: {task.exception().detail}")

    def _point(self, x: int, y: int) -> tuple[float, float]:
        width, height = self._size
        points_width, points_height = self._points
        if not width or not height or not points_width or not points_height:
            return float(x), float(y)
        if (width > height) != (points_width > points_height):
            points_width, points_height = points_height, points_width
        return x * points_width / width, y * points_height / height

    def touch(self, action: str, pointer: int, x: int, y: int) -> None:
        now = time.monotonic()
        if action == CANCEL:
            self._touches.pop(pointer, None)
            self._released.discard(pointer)
            return
        if action == DOWN:
            self._touches[pointer] = [wda.TouchPoint(0, *self._point(x, y))]
            self._moved[pointer] = now
            self._released.discard(pointer)
            return
        path = self._touches.get(pointer)
        if path is None:
            return
        elapsed = int((now - self._moved[pointer]) * 1000)
        if action == MOVE and elapsed < _MIN_STEP_MS:
            return
        path.append(wda.TouchPoint(elapsed, *self._point(x, y)))
        self._moved[pointer] = now
        if action == UP:
            self._released.add(pointer)
        if self._released and self._released >= set(self._touches):
            gesture = [self._touches[slot] for slot in sorted(self._touches)]
            self._touches.clear()
            self._released.clear()
            self._spawn(self._wda.perform(gesture))

    def scroll(self, x: int, y: int, horizontal: float, vertical: float) -> None:
        if not horizontal and not vertical:
            return
        if self._scrolling is None:
            self._scroll = (x, y, horizontal, vertical)
            self._scrolling = asyncio.get_running_loop().call_later(_SCROLL_GATHER_SECONDS, self._swipe)
            return
        start_x, start_y, gathered_horizontal, gathered_vertical = self._scroll
        self._scroll = (start_x, start_y, gathered_horizontal + horizontal, gathered_vertical + vertical)

    def _swipe(self) -> None:
        self._scrolling = None
        x, y, horizontal, vertical = self._scroll
        if not horizontal and not vertical:
            return
        start_x, start_y = self._point(x, y)
        points_width, points_height = self._points
        longest = max(points_width, points_height)
        reach = lambda ticks: math.copysign(min(abs(ticks) * _SCROLL_SHARE, _SCROLL_LIMIT) * longest, ticks)
        end_x = _clamped(start_x - reach(horizontal), points_width) if horizontal else start_x
        end_y = _clamped(start_y + reach(vertical), points_height) if vertical else start_y
        self._spawn(self._wda.perform([[wda.TouchPoint(0, start_x, start_y), wda.TouchPoint(_SCROLL_MS, end_x, end_y)]]))

    def key(self, name: str, action: str, modifiers: int) -> None:
        typed = _TYPED.get(name)
        if action == DOWN and typed:
            self._spawn(self._wda.type_text(typed))

    def press(self, name: str) -> None:
        if name == HOME:
            self._spawn(self._wda.home())
        elif name == POWER:
            self._spawn(self._toggle_lock())
        elif name in _BUTTONS:
            self._spawn(self._wda.press_button(_BUTTONS[name]))

    async def _toggle_lock(self) -> None:
        if await self._wda.locked():
            await self._wda.unlock()
        else:
            await self._wda.lock()

    def text(self, value: str) -> None:
        if value:
            self._spawn(self._wda.type_text(value))

    def display_power(self, on: bool) -> None:
        return

    def rotate(self) -> None:
        self._spawn(self._rotate())

    async def _rotate(self) -> None:
        current = await self._wda.orientation()
        await self._wda.set_orientation(wda.LANDSCAPE if current == wda.PORTRAIT else wda.PORTRAIT)
        self._points = await self._wda.window_size()

    def ask_key(self) -> None:
        if self._frame:
            self._publish((FRAME, frames.JPEG_KIND + self._frame))
