import ctypes
import threading
import uuid
from collections import defaultdict
from ctypes import wintypes
from typing import NamedTuple

from services.gpu_reading import Reading, Share, card, share

_FACTORY = uuid.UUID("770aae78-f26f-4dba-a829-253c83d1b387")
_ADAPTER_3 = uuid.UUID("645967a4-1392-4310-a798-8053ce3e93fd")
_QUERY_INTERFACE = 0
_RELEASE = 2
_GET_DESCRIPTION = 10
_ENUM_ADAPTERS = 12
_QUERY_MEMORY = 14
_LOCAL_MEMORY = 0
_SOFTWARE = 2

_ENGINES = r"\GPU Engine(*)\Utilization Percentage"
_HELD = r"\GPU Process Memory(*)\Dedicated Usage"
_BORROWED = r"\GPU Process Memory(*)\Shared Usage"
_CARD_HELD = r"\GPU Adapter Memory(*)\Dedicated Usage"
_COUNTERS = (_ENGINES, _HELD, _BORROWED, _CARD_HELD)
_AS_DOUBLE = 0x200
_MORE_DATA = 0x800007D2
_VALID = frozenset({0, 1})
_PROCESS = "pid_"
_ENGINE_TYPE = "_engtype_"


class _Description(ctypes.Structure):
    _fields_ = [
        ("name", wintypes.WCHAR * 128),
        ("vendor", wintypes.UINT),
        ("device", wintypes.UINT),
        ("subsystem", wintypes.UINT),
        ("revision", wintypes.UINT),
        ("video_memory", ctypes.c_size_t),
        ("system_memory", ctypes.c_size_t),
        ("shared_memory", ctypes.c_size_t),
        ("luid_low", wintypes.DWORD),
        ("luid_high", wintypes.DWORD),
        ("flags", wintypes.UINT),
    ]


class _MemoryInfo(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in ("budget", "usage", "available", "reserved")]


class _Value(ctypes.Structure):
    _fields_ = [("status", wintypes.DWORD), ("number", ctypes.c_double)]


class _Item(ctypes.Structure):
    _fields_ = [("name", wintypes.LPWSTR), ("value", _Value)]


class Adapter(NamedTuple):
    name: str
    vendor: int
    device: int
    luid: str
    own_memory: int


def _guid(value: uuid.UUID):
    return (ctypes.c_byte * 16).from_buffer_copy(value.bytes_le)


def _call(pointer: ctypes.c_void_p, index: int, types: tuple, *args) -> int:
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[index])(pointer, *args)


def _lives_off_the_system(adapter: ctypes.c_void_p, video_memory: int) -> bool:
    newer = ctypes.c_void_p()
    if _call(adapter, _QUERY_INTERFACE, (ctypes.c_void_p, ctypes.c_void_p), _guid(_ADAPTER_3), ctypes.byref(newer)):
        return False
    local = _MemoryInfo()
    failed = _call(newer, _QUERY_MEMORY, (wintypes.UINT, ctypes.c_int, ctypes.c_void_p), 0, _LOCAL_MEMORY, ctypes.byref(local))
    _call(newer, _RELEASE, ())
    return not failed and local.budget > video_memory


def adapters() -> list[Adapter]:
    factory = ctypes.c_void_p()
    if ctypes.WinDLL("dxgi").CreateDXGIFactory1(_guid(_FACTORY), ctypes.byref(factory)):
        return []
    found = []
    index = 0
    adapter = ctypes.c_void_p()
    while not _call(factory, _ENUM_ADAPTERS, (wintypes.UINT, ctypes.c_void_p), index, ctypes.byref(adapter)):
        index += 1
        seen = _Description()
        _call(adapter, _GET_DESCRIPTION, (ctypes.c_void_p,), ctypes.byref(seen))
        if not seen.flags & _SOFTWARE:
            luid = f"luid_0x{seen.luid_high:08X}_0x{seen.luid_low:08X}_"
            own_memory = 0 if _lives_off_the_system(adapter, seen.video_memory) else seen.video_memory
            found.append(Adapter(seen.name, seen.vendor, seen.device, luid, own_memory))
        _call(adapter, _RELEASE, ())
    _call(factory, _RELEASE, ())
    return found


def _pid_of(name: str) -> int:
    return int(name[len(_PROCESS):name.index("_", len(_PROCESS))])


class Counters:
    def __init__(self, pci: tuple[int, int] | None):
        self._pci = pci
        self._adapter: Adapter | None = None
        self._pdh = ctypes.WinDLL("pdh")
        self._pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wintypes.HANDLE)]
        self._pdh.PdhAddEnglishCounterW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wintypes.HANDLE)]
        self._pdh.PdhCollectQueryData.argtypes = [wintypes.HANDLE]
        self._pdh.PdhGetFormattedCounterArrayW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
        ]
        self._pdh.PdhGetFormattedCounterArrayW.restype = wintypes.DWORD
        self._query = wintypes.HANDLE()
        self._counters: dict[str, wintypes.HANDLE] = {}
        self._opened = threading.Event()
        threading.Thread(target=self._open, name="gpu-counters", daemon=True).start()

    def _open(self) -> None:
        self._adapter = self._shown()
        if self._adapter is None or self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query)):
            return
        for path in _COUNTERS:
            counter = self._counters[path] = wintypes.HANDLE()
            if self._pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(counter)):
                return
        self._pdh.PdhCollectQueryData(self._query)
        self._opened.set()

    def _shown(self) -> Adapter | None:
        found = adapters()
        if self._pci is None:
            return max(found, key=lambda adapter: adapter.own_memory, default=None)
        return next((adapter for adapter in found if (adapter.vendor, adapter.device) == self._pci), None)

    def prime(self) -> None:
        if self._opened.is_set():
            self._adapter = self._shown()
            self._pdh.PdhCollectQueryData(self._query)

    def _values(self, path: str) -> list[tuple[str, float]]:
        size, count = wintypes.DWORD(0), wintypes.DWORD(0)
        ask = self._pdh.PdhGetFormattedCounterArrayW
        if ask(self._counters[path], _AS_DOUBLE, ctypes.byref(size), ctypes.byref(count), None) != _MORE_DATA:
            return []
        room = ctypes.create_string_buffer(size.value)
        if ask(self._counters[path], _AS_DOUBLE, ctypes.byref(size), ctypes.byref(count), room):
            return []
        items = ctypes.cast(room, ctypes.POINTER(_Item))[:count.value]
        return [(item.name, item.value.number) for item in items if item.value.status in _VALID and self._adapter.luid in item.name]

    def read(self) -> Reading:
        if not self._opened.is_set() or self._adapter is None:
            return Reading()
        self._pdh.PdhCollectQueryData(self._query)
        name, *_, luid, own_memory = self._adapter
        engines: defaultdict[str, float] = defaultdict(float)
        busy: defaultdict[int, float] = defaultdict(float)
        for instance, load in self._values(_ENGINES):
            pid = _pid_of(instance)
            busy[pid] = max(busy[pid], load)
            engines[instance[instance.index(luid):instance.index(_ENGINE_TYPE)]] += load
        held: defaultdict[int, int] = defaultdict(int)
        for instance, amount in self._values(_HELD if own_memory else _BORROWED):
            held[_pid_of(instance)] += int(amount)
        used = sum(int(amount) for _, amount in self._values(_CARD_HELD)) if own_memory else 0

        def share_of(pid: int) -> Share:
            return share(busy.get(pid, 0.0), held.get(pid, 0), own_memory > 0)

        return Reading(card(name, max(engines.values(), default=0.0), used, own_memory), share_of)
