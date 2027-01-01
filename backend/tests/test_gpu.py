import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from services import gpu, gpu_counters, processes
from services.gpu_reading import UNUSED, share, together

MB = 2**20
SLOT = "slot-3"


def test_a_process_that_leaves_the_card_alone_has_no_share():
    assert share(0.04, 0, own_memory=True) == UNUSED
    assert share(0.0, 300 * MB, own_memory=True) == {"gpu": 0.0, "vram": 300 * MB}
    assert share(0.0, 300 * MB, own_memory=False) == {"gpu": 0.0, "vram": None}


def test_processes_add_up_to_the_whole_card_at_most():
    assert together([UNUSED, UNUSED]) == UNUSED
    assert together([{"gpu": 70.0, "vram": 2 * MB}, UNUSED, {"gpu": 60.0, "vram": MB}]) == {"gpu": 100.0, "vram": 3 * MB}
    assert together([{"gpu": 7.0, "vram": None}]) == {"gpu": 7.0, "vram": None}


def test_a_group_of_processes_carries_its_share_of_the_card():
    used = {"cpu": 1.0, "memory": MB, "gpu": 40.0, "vram": MB}
    idle = {"cpu": 2.0, "memory": MB, **UNUSED}
    assert processes._taken([used, idle]) == {"cpu": 3.0, "memory": 2 * MB, "gpu": 40.0, "vram": MB}
    assert processes._taken([]) == {"cpu": 0, "memory": 0, **UNUSED}


class _Library:
    class NVMLError(Exception):
        pass

    NVML_TEMPERATURE_GPU = 0

    def __init__(self):
        self.asleep = False
        self.samples = [SimpleNamespace(pid=7, timeStamp=10, smUtil=30, encUtil=0, decUtil=0)]

    def nvmlInit(self):
        pass

    def nvmlDeviceGetHandleByIndex(self, index):
        return index

    def nvmlDeviceGetPciInfo(self, handle):
        return SimpleNamespace(pciDeviceId=0x28A110DE)

    def nvmlDeviceGetName(self, handle):
        return "Card"

    def nvmlDeviceGetUtilizationRates(self, handle):
        if self.asleep:
            raise self.NVMLError
        return SimpleNamespace(gpu=19)

    def nvmlDeviceGetEncoderUtilization(self, handle):
        return [99, 1000]

    def nvmlDeviceGetDecoderUtilization(self, handle):
        raise self.NVMLError

    def nvmlDeviceGetMemoryInfo(self, handle):
        return SimpleNamespace(used=100 * MB, total=400 * MB)

    def nvmlDeviceGetTemperature(self, handle, sensor):
        return 52

    def nvmlDeviceGetGraphicsRunningProcesses(self, handle):
        return [SimpleNamespace(pid=7, usedGpuMemory=50 * MB), SimpleNamespace(pid=8, usedGpuMemory=None)]

    def nvmlDeviceGetComputeRunningProcesses(self, handle):
        return [SimpleNamespace(pid=7, usedGpuMemory=50 * MB)]

    def nvmlDeviceGetProcessUtilization(self, handle, since):
        return self.samples


@pytest.fixture
def library(monkeypatch):
    fake = _Library()
    monkeypatch.setattr(gpu, "pynvml", fake)
    return fake


def test_the_card_is_as_busy_as_its_busiest_engine(library):
    nvidia = gpu._Nvidia()
    assert nvidia.pci == (0x10DE, 0x28A1)
    assert nvidia.card() == {"name": "Card", "percent": 99.0, "mem_used": 100 * MB, "mem_total": 400 * MB, "mem_percent": 25.0, "temp": 52}


def test_a_sleeping_card_keeps_what_it_last_said(library):
    nvidia = gpu._Nvidia()
    library.asleep = True
    assert nvidia.card() is None
    library.asleep = False
    nvidia.card()
    library.asleep = True
    assert nvidia.card() == {"name": "Card", "percent": 0.0, "mem_used": 100 * MB, "mem_total": 400 * MB, "mem_percent": 25.0, "temp": None}


def test_only_what_ran_since_the_last_look_counts(library):
    nvidia = gpu._Nvidia()
    nvidia.prime()
    assert nvidia.share_of()(7) == {"gpu": 0.0, "vram": 50 * MB}
    library.samples.append(SimpleNamespace(pid=7, timeStamp=20, smUtil=12, encUtil=80, decUtil=3))
    share_of = nvidia.share_of()
    assert share_of(7) == {"gpu": 80.0, "vram": 50 * MB}
    assert share_of(8) == UNUSED


def test_a_sleeping_card_is_not_asked_who_keeps_it_busy(library, monkeypatch):
    nvidia = gpu._Nvidia()
    nvidia.card()
    library.asleep = True
    nvidia.card()
    monkeypatch.setattr(library, "nvmlDeviceGetProcessUtilization", lambda handle, since: pytest.fail("asking wakes the card"))
    assert nvidia.share_of()(7) == {"gpu": 0.0, "vram": 50 * MB}


def _device(root: Path, own_memory: bool) -> Path:
    device = root / SLOT
    (device / "hwmon" / "hwmon3").mkdir(parents=True)
    files = {
        "vendor": "0x1002\n", "device": "0x73ff\n", "gpu_busy_percent": "42\n", "mem_info_vram_total": f"{800 * MB}\n",
        "mem_info_vram_used": f"{200 * MB}\n", "hwmon/hwmon3/temp1_input": "51000\n",
    }
    if own_memory:
        files["mem_info_vram_vendor"] = "samsung\n"
    for name, text in files.items():
        (device / name).write_text(text)
    return device


def _client(root: Path, pid: int, fd: int, client: int, spent: int, slot: str = SLOT) -> None:
    for folder in ("fd", "fdinfo"):
        (root / str(pid) / folder).mkdir(parents=True, exist_ok=True)
    (root / str(pid) / "fd" / str(fd)).write_text("/dev/dri/renderD128")
    (root / str(pid) / "fdinfo" / str(fd)).write_text(
        f"pos:\t0\ndrm-driver:\tamdgpu\ndrm-client-id:\t{client}\ndrm-pdev:\t{slot}\n"
        f"drm-memory-vram:\t{64 * 1024} KiB\ndrm-memory-gtt: \t{32 * 1024} KiB\n"
        f"drm-engine-capacity-gfx:\t1\ndrm-engine-gfx:\t{spent} ns\ndrm-engine-compute:\t{spent // 2} ns\n"
    )


@pytest.fixture
def opened(tmp_path, monkeypatch):
    table = tmp_path / "pci.ids"
    table.write_text("# ids\n1001  Other\n\t73ff  Wrong\n1002  Maker\n\t73fe  Older\n\t73ff  Chip 23 [Model 6600]\n")
    monkeypatch.setattr(gpu, "_PCI_TABLES", (tmp_path / "missing", table))
    monkeypatch.setattr(gpu, "_PROCESSES", tmp_path / "proc")
    monkeypatch.setattr(os, "readlink", lambda path: Path(path).read_text())
    return tmp_path


def test_linux_tells_an_amd_card_and_its_processes(opened, monkeypatch):
    clock = iter((1_000_000_000, 2_000_000_000))
    radeon = gpu._Radeon(_device(opened, own_memory=True))
    monkeypatch.setattr(gpu, "time", SimpleNamespace(monotonic_ns=lambda: next(clock)))
    _client(opened / "proc", 7, 3, client=1, spent=0)
    _client(opened / "proc", 7, 4, client=1, spent=0)
    _client(opened / "proc", 7, 5, client=2, spent=0, slot="slot-7")
    first = radeon.read()
    assert first.card == {
        "name": "AMD Model 6600", "percent": 42.0, "mem_used": 200 * MB, "mem_total": 800 * MB, "mem_percent": 25.0, "temp": 51.0,
    }
    assert first.share_of(7) == {"gpu": 0.0, "vram": 64 * MB}
    _client(opened / "proc", 7, 3, client=1, spent=600_000_000)
    assert radeon.read().share_of(7) == {"gpu": 60.0, "vram": 64 * MB}
    assert radeon.read().share_of(99) == UNUSED


def test_a_card_that_lives_off_the_system_has_no_memory_of_its_own(opened):
    radeon = gpu._Radeon(_device(opened, own_memory=False))
    _client(opened / "proc", 7, 3, client=1, spent=0)
    reading = radeon.read()
    assert (reading.card["mem_used"], reading.card["mem_total"]) == (0, 0)
    assert reading.share_of(7) == {"gpu": 0.0, "vram": None}


def _counters(own_memory: int, rows: dict[str, list[tuple[str, float]]]) -> gpu_counters.Counters:
    counters = object.__new__(gpu_counters.Counters)
    counters._opened = threading.Event()
    counters._adapter = gpu_counters.Adapter("Card", 1, 2, "luid_0x0_0x1_", own_memory)
    counters._query = None
    counters._pdh = SimpleNamespace(PdhCollectQueryData=lambda query: 0)
    counters._values = lambda path: rows.get(path, [])
    return counters


def test_windows_takes_the_busiest_engine_of_each_process():
    engine = "pid_{}_luid_0x0_0x1_phys_0_eng_{}_engtype_{}".format
    counters = _counters(400 * MB, {
        gpu_counters._ENGINES: [(engine(7, 0, "3D"), 20.0), (engine(7, 4, "VideoEncode"), 90.0), (engine(8, 0, "3D"), 15.0)],
        gpu_counters._HELD: [("pid_7_luid_0x0_0x1_phys_0", 64.0 * MB)],
        gpu_counters._BORROWED: [("pid_8_luid_0x0_0x1_phys_0", 32.0 * MB)],
        gpu_counters._CARD_HELD: [("luid_0x0_0x1_phys_0", 100.0 * MB)],
    })
    assert counters.read() == gpu_counters.Reading()
    counters._opened.set()
    card, share_of = counters.read()
    assert card == {"name": "Card", "percent": 90.0, "mem_used": 100 * MB, "mem_total": 400 * MB, "mem_percent": 25.0, "temp": None}
    assert share_of(7) == {"gpu": 90.0, "vram": 64 * MB}
    assert share_of(8) == {"gpu": 15.0, "vram": 0}
    assert share_of(9) == UNUSED


@pytest.mark.skipif(os.name != "nt", reason="the counters are Windows's own")
def test_windows_opens_its_counters_out_of_the_way():
    began = time.monotonic()
    counters = gpu_counters.Counters(None)
    assert time.monotonic() - began < 1
    assert counters._opened.wait(30) or counters._adapter is None
    counters.prime()
    reading = counters.read()
    assert reading.card is None or reading.share_of(os.getpid())["vram"] in (None, 0)
