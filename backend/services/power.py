"""The server's battery, read each time its operating system reports a change, never on a timer."""

from __future__ import annotations

import sys
import threading
import uuid
from typing import Callable, Optional

import psutil
from loguru import logger

POWER_EVENT = "power"
LOW = "low"
CRITICAL = "critical"

_LIFETIME_UNKNOWN = 0xFFFFFFFF

_WINDOWS_BATTERY_SUBGROUP = "e73a048d-bf27-4f12-9731-8b2076e8891f"
_WINDOWS_LOW_LEVEL = "8183ba9a-e910-48da-8769-14ae6dc1170a"
_WINDOWS_CRITICAL_LEVEL = "9a66d8d7-4ff7-4ef9-b5a2-5a326ca2a469"
_WINDOWS_PERCENT_REMAINING = "a7ad8041-b45a-4cae-87a3-eecbb468a9e1"
_WINDOWS_POWER_SOURCE = "5d3e9a59-e9d5-4b00-a6bd-ff34ff516548"
_DEVICE_NOTIFY_CALLBACK = 2

_UPOWER = "org.freedesktop.UPower"
_UPOWER_DISPLAY = "/org/freedesktop/UPower/devices/DisplayDevice"
_UPOWER_DEVICE = "org.freedesktop.UPower.Device"
_UPOWER_LEVELS = {3: LOW, 4: CRITICAL, 5: CRITICAL}

_MACOS_LEVELS = {2: LOW, 3: CRITICAL}

Changed = Callable[[Optional[str]], None]


def reading() -> dict | None:
    try:
        battery = psutil.sensors_battery()
    except Exception:
        return None
    if battery is None:
        return None
    left = battery.secsleft
    if (
        left in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN)
        or left is None
        or left < 0
        or left >= _LIFETIME_UNKNOWN
    ):
        left = None
    return {
        "percent": round(battery.percent, 1),
        "plugged": bool(battery.power_plugged),
        "secsleft": left,
    }


def _windows(changed: Changed) -> None:
    import ctypes
    from ctypes import wintypes

    class Guid(ctypes.Structure):
        _fields_ = [
            ("data1", wintypes.DWORD),
            ("data2", wintypes.WORD),
            ("data3", wintypes.WORD),
            ("data4", ctypes.c_ubyte * 8),
        ]

    def guid(text: str) -> Guid:
        return Guid.from_buffer_copy(uuid.UUID(text).bytes_le)

    callback_type = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p)

    class Subscription(ctypes.Structure):
        _fields_ = [("callback", callback_type), ("context", ctypes.c_void_p)]

    powrprof = ctypes.WinDLL("powrprof", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    powrprof.PowerGetActiveScheme.argtypes = [wintypes.HKEY, ctypes.POINTER(ctypes.POINTER(Guid))]
    powrprof.PowerGetActiveScheme.restype = wintypes.DWORD
    powrprof.PowerReadDCValueIndex.argtypes = [
        wintypes.HKEY,
        ctypes.POINTER(Guid),
        ctypes.POINTER(Guid),
        ctypes.POINTER(Guid),
        ctypes.POINTER(wintypes.DWORD),
    ]
    powrprof.PowerReadDCValueIndex.restype = wintypes.DWORD
    powrprof.PowerSettingRegisterNotification.argtypes = [
        ctypes.POINTER(Guid),
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    powrprof.PowerSettingRegisterNotification.restype = wintypes.DWORD
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]

    subgroup = guid(_WINDOWS_BATTERY_SUBGROUP)
    settings = {LOW: guid(_WINDOWS_LOW_LEVEL), CRITICAL: guid(_WINDOWS_CRITICAL_LEVEL)}

    def thresholds() -> dict[str, int] | None:
        scheme = ctypes.POINTER(Guid)()
        if powrprof.PowerGetActiveScheme(None, ctypes.byref(scheme)):
            return None
        try:
            found = {}
            for name, setting in settings.items():
                value = wintypes.DWORD()
                if powrprof.PowerReadDCValueIndex(None, scheme, subgroup, setting, ctypes.byref(value)):
                    return None
                found[name] = value.value
            return found
        finally:
            kernel32.LocalFree(scheme)

    def level() -> str | None:
        battery = reading()
        limits = thresholds()
        if battery is None or limits is None or battery["plugged"]:
            return None
        if battery["percent"] <= limits[CRITICAL]:
            return CRITICAL
        return LOW if battery["percent"] <= limits[LOW] else None

    def notified(context, kind, setting) -> int:
        changed(level())
        return 0

    callback = callback_type(notified)
    subscription = Subscription(callback, None)
    handles = []
    for name in (_WINDOWS_PERCENT_REMAINING, _WINDOWS_POWER_SOURCE):
        handle = ctypes.c_void_p()
        if powrprof.PowerSettingRegisterNotification(
            guid(name), _DEVICE_NOTIFY_CALLBACK, ctypes.byref(subscription), ctypes.byref(handle)
        ):
            return
        handles.append(handle)
    changed(level())
    threading.Event().wait()


def _linux(changed: Changed) -> None:
    from jeepney import DBusAddress, MatchRule, Properties, message_bus
    from jeepney.io.blocking import open_dbus_connection

    device = DBusAddress(_UPOWER_DISPLAY, bus_name=_UPOWER, interface=_UPOWER_DEVICE)
    rule = MatchRule(
        type="signal",
        sender=_UPOWER,
        interface="org.freedesktop.DBus.Properties",
        member="PropertiesChanged",
        path=_UPOWER_DISPLAY,
    )
    with open_dbus_connection(bus="SYSTEM") as connection:
        connection.send_and_get_reply(message_bus.AddMatch(rule))

        def level() -> str | None:
            _, value = connection.send_and_get_reply(Properties(device).get("WarningLevel")).body[0]
            return _UPOWER_LEVELS.get(value)

        with connection.filter(rule) as signals:
            changed(level())
            while True:
                connection.recv_until_filtered(signals)
                changed(level())


def _macos(changed: Changed) -> None:
    import ctypes
    import ctypes.util

    iokit = ctypes.cdll.LoadLibrary(ctypes.util.find_library("IOKit"))
    foundation = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
    callback_type = ctypes.CFUNCTYPE(None, ctypes.c_void_p)
    iokit.IOPSNotificationCreateRunLoopSource.argtypes = [callback_type, ctypes.c_void_p]
    iokit.IOPSNotificationCreateRunLoopSource.restype = ctypes.c_void_p
    iokit.IOPSGetBatteryWarningLevel.restype = ctypes.c_int
    foundation.CFRunLoopGetCurrent.restype = ctypes.c_void_p
    foundation.CFRunLoopAddSource.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]

    def notified(context) -> None:
        changed(_MACOS_LEVELS.get(iokit.IOPSGetBatteryWarningLevel()))

    callback = callback_type(notified)
    source = iokit.IOPSNotificationCreateRunLoopSource(callback, None)
    if not source:
        return
    mode = ctypes.c_void_p.in_dll(foundation, "kCFRunLoopDefaultMode")
    foundation.CFRunLoopAddSource(foundation.CFRunLoopGetCurrent(), source, mode)
    notified(None)
    foundation.CFRunLoopRun()


def _waiter() -> Callable[[Changed], None] | None:
    if sys.platform == "win32":
        return _windows
    if sys.platform == "darwin":
        return _macos
    return _linux if sys.platform.startswith("linux") else None


class PowerWatch:
    def __init__(self):
        self._level: str | None = None
        self._sent: dict | None = None
        self._lock = threading.Lock()

    def battery(self) -> dict | None:
        battery = reading()
        with self._lock:
            return battery and {**battery, "level": self._level}

    def event(self) -> dict:
        return {"type": POWER_EVENT, "battery": self.battery()}

    def start(self) -> None:
        """Follow the battery in a sleeping thread, on a machine that has one."""
        wait = _waiter()
        if wait is None or reading() is None:
            return

        def run() -> None:
            try:
                wait(self._changed)
            except Exception as exc:
                logger.debug(f"battery signal unavailable: {type(exc).__name__}: {exc}")

        threading.Thread(target=run, name="power", daemon=True).start()

    def _changed(self, level: str | None) -> None:
        with self._lock:
            self._level = level
        state = self.battery()
        with self._lock:
            if state == self._sent:
                return
            self._sent = state
        from services import chat_list

        chat_list.hub.publish([{"type": POWER_EVENT, "battery": state}])


watch = PowerWatch()
