import os
import sys
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import suppress
from functools import lru_cache
from pathlib import Path

lazy import pynvml

from services.gpu_reading import Card, Reading, Share, card, share
lazy from services import gpu_counters

_CARDS = Path("/sys/class/drm")
_PROCESSES = Path("/proc")
_DEVICES = "/dev/dri/"
_PCI_TABLES = (Path("/usr/share/hwdata/pci.ids"), Path("/usr/share/misc/pci.ids"))
_BUSY = "gpu_busy_percent"
_ONLY_WITH_OWN_MEMORY = ("mem_info_vram_vendor", "mem_busy_percent")
_ENGINE = "drm-engine-"
_ENGINE_CAPACITY = "drm-engine-capacity-"
_KIB = 1024
_MILLI = 1000

_lock = threading.Lock()


class _Nvidia:
    def __init__(self):
        pynvml.nvmlInit()
        self._last: Card | None = None
        self._awake = False
        self._seen = 0
        pci = pynvml.nvmlDeviceGetPciInfo(self._handle).pciDeviceId
        self.pci = (pci & 0xFFFF, pci >> 16)

    @property
    def _handle(self):
        return pynvml.nvmlDeviceGetHandleByIndex(0)

    def prime(self) -> None:
        self.card()
        self.share_of()

    def card(self) -> Card | None:
        self._awake = False
        try:
            handle = self._handle
            percent = self._busiest_engine(handle)
            memory = pynvml.nvmlDeviceGetMemoryInfo(handle)
            self._last = card(pynvml.nvmlDeviceGetName(handle), percent, int(memory.used), int(memory.total), self._temperature(handle))
        except pynvml.NVMLError:
            return {**self._last, "percent": 0.0, "temp": None} if self._last else None
        self._awake = True
        return self._last

    def _busiest_engine(self, handle) -> float:
        loads = [pynvml.nvmlDeviceGetUtilizationRates(handle).gpu]
        for video in (pynvml.nvmlDeviceGetEncoderUtilization, pynvml.nvmlDeviceGetDecoderUtilization):
            with suppress(pynvml.NVMLError):
                loads.append(video(handle)[0])
        return float(max(loads))

    def _temperature(self, handle) -> float | None:
        try:
            return pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
        except pynvml.NVMLError:
            return None

    def _loads(self) -> dict[int, float]:
        try:
            samples = pynvml.nvmlDeviceGetProcessUtilization(self._handle, self._seen)
        except pynvml.NVMLError:
            return {}
        fresh = sorted((sample for sample in samples if sample.timeStamp > self._seen), key=lambda sample: sample.timeStamp)
        if fresh:
            self._seen = fresh[-1].timeStamp
        return {sample.pid: float(max(sample.smUtil, sample.encUtil, sample.decUtil)) for sample in fresh}

    def share_of(self) -> Callable[[int], Share] | None:
        held: dict[int, int] = {}
        try:
            for listed in (pynvml.nvmlDeviceGetGraphicsRunningProcesses, pynvml.nvmlDeviceGetComputeRunningProcesses):
                for process in listed(self._handle):
                    held[process.pid] = max(held.get(process.pid, 0), process.usedGpuMemory or 0)
        except pynvml.NVMLError:
            return None
        loads = self._loads() if self._awake else {}
        return lambda pid: share(loads.get(pid, 0.0), held.get(pid, 0), own_memory=True)


def _number(file: Path) -> int | None:
    try:
        return int(file.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return None


def _pci_name(vendor: str, device: str) -> str | None:
    for table in _PCI_TABLES:
        inside = False
        with suppress(OSError), table.open(encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if line[0] not in "\t#\n":
                    inside = line.startswith(vendor)
                elif inside and line.startswith(f"\t{device}"):
                    name = line[len(device) + 1:].strip()
                    return name[name.index("[") + 1:name.rindex("]")] if "[" in name and "]" in name else name
    return None


def _clients(pid: int) -> Iterator[dict[str, str]]:
    folder = _PROCESSES / str(pid)
    with suppress(OSError), os.scandir(folder / "fd") as entries:
        for entry in entries:
            with suppress(OSError):
                if not os.readlink(entry.path).startswith(_DEVICES):
                    continue
                lines = (folder / "fdinfo" / entry.name).read_text(encoding="utf-8", errors="replace").splitlines()
                yield {key: value.strip() for key, _, value in (line.partition(":") for line in lines)}


def _amount(value: str | None) -> int:
    return int(value.split()[0]) if value else 0


class _Radeon:
    def __init__(self, device: Path):
        self._device = device
        self._slot = device.resolve().name
        self._own_memory = any((device / name).exists() for name in _ONLY_WITH_OWN_MEMORY)
        self.memory = (_number(device / "mem_info_vram_total") or 0) if self._own_memory else 0
        ids = ((device / name).read_text(encoding="ascii").strip().removeprefix("0x") for name in ("vendor", "device"))
        self._name = f"AMD {_pci_name(*ids) or 'Radeon'}"
        self._before: dict[str, tuple[int, dict[str, int]]] = {}

    def prime(self) -> None:
        self._before = {}

    def _temperature(self) -> float | None:
        degrees = next((value for file in self._device.glob("hwmon/hwmon*/temp1_input") if (value := _number(file)) is not None), None)
        return None if degrees is None else degrees / _MILLI

    def read(self) -> Reading:
        before, seen = self._before, {}
        self._before = seen

        def share_of(pid: int) -> Share:
            busy: defaultdict[str, float] = defaultdict(float)
            held = 0
            for client in _clients(pid):
                key = client.get("drm-client-id")
                if client.get("drm-pdev") != self._slot or key is None or key in seen:
                    continue
                engines = {
                    name: _amount(value) for name, value in client.items()
                    if name.startswith(_ENGINE) and not name.startswith(_ENGINE_CAPACITY)
                }
                now = time.monotonic_ns()
                seen[key] = (now, engines)
                held += _amount(client.get("drm-memory-vram" if self._own_memory else "drm-memory-gtt")) * _KIB
                if key in before:
                    at, counted = before[key]
                    for name, spent in engines.items():
                        busy[name] += max(0, spent - counted.get(name, 0)) / (now - at) * 100
            return share(max(busy.values(), default=0.0), held, self._own_memory)

        used = (_number(self._device / "mem_info_vram_used") or 0) if self._own_memory else 0
        percent = float(_number(self._device / _BUSY) or 0)
        return Reading(card(self._name, percent, used, self.memory, self._temperature()), share_of)


def _nvidia() -> _Nvidia | None:
    try:
        return _Nvidia()
    except pynvml.NVMLError:
        return None


def _radeon() -> _Radeon | None:
    devices = (folder / "device" for folder in sorted(_CARDS.glob("card[0-9]*")))
    return max((_Radeon(device) for device in devices if (device / _BUSY).exists()), key=lambda found: found.memory, default=None)


@lru_cache(maxsize=1)
def _sources() -> tuple[_Nvidia | None, gpu_counters.Counters | _Radeon | None]:
    nvidia = _nvidia()
    if sys.platform == "win32":
        return nvidia, gpu_counters.Counters(nvidia.pci if nvidia else None)
    return nvidia, None if nvidia else _radeon()


def prime() -> None:
    with _lock, suppress(OSError):
        nvidia, system = _sources()
        measures = system or nvidia
        if measures is not None:
            measures.prime()


def read() -> Reading:
    with _lock, suppress(OSError, ValueError):
        nvidia, system = _sources()
        measured = system.read() if system else Reading()
        shown = nvidia.card() if nvidia else None
        if shown is None:
            return measured
        if system is None:
            return Reading(shown, nvidia.share_of())
        return Reading({**shown, "percent": measured.card["percent"]} if measured.card else shown, measured.share_of)
    return Reading()
