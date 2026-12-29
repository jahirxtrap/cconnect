import pytest

from services import device_storage
from services.devices import MISSING, DeviceError

REPORT = """Disks:
  DiskInfo{disk:179,0}:
    flags=ADOPTABLE|SD size=256000000000 label= volumeCount=1
    sysPath=/sys//devices/mmcblk0
  DiskInfo{disk:8,0}:
    flags=ADOPTABLE|USB size=62109253632 label=Kingston volumeCount=1
    sysPath=/sys//devices/sda
  DiskInfo{disk:8,16}:
    flags=USB size=268435456 label=QEMU volumeCount=1
    sysPath=/sys//devices/sdb

Volumes:
Size:5
  VolumeInfo{public:8,1}:
    type=PUBLIC diskId=disk:8,0 partGuid= mountFlags=VISIBLE_FOR_WRITE mountUserId=0 state=MOUNTED
    fsType=vfat fsUuid=7F211EAF06F488D4 fsLabel=My drive
    path=/storage/7F211EAF06F488D4 internalPath=/mnt/media_rw/7F211EAF06F488D4
  VolumeInfo{public:179,1}:
    type=PUBLIC diskId=disk:179,0 partGuid= mountFlags=VISIBLE_FOR_WRITE mountUserId=0 state=MOUNTED
    fsType=exfat fsUuid=1A2B-3C4D fsLabel=
    path=/storage/1A2B-3C4D internalPath=/mnt/media_rw/1A2B-3C4D
  VolumeInfo{public:8,2}:
    type=PUBLIC diskId=disk:8,0 partGuid= mountFlags=0 mountUserId=0 state=UNMOUNTED
    fsType=vfat fsUuid=B63B-4759 fsLabel=null
    path=/storage/B63B-4759 internalPath=null
  VolumeInfo{public:8,16}:
    type=PUBLIC diskId=disk:8,16 partGuid= mountFlags=0 mountUserId=0 state=MOUNTED
    fsType=vfat fsUuid=0000-0000 fsLabel=Out of reach
    path=/mnt/media_rw/0000-0000 internalPath=/mnt/media_rw/0000-0000
  VolumeInfo{emulated;0}:
    type=EMULATED diskId=null partGuid= mountFlags=PRIMARY|VISIBLE_FOR_WRITE mountUserId=0 state=MOUNTED
    fsType=null fsUuid=null fsLabel=null
    path=/storage/emulated internalPath=/data/media

Records:
4096|100|250|/sdcard
1024|600|1000|/storage/1A2B-3C4D
4096|100|250|/storage/emulated
512|10|50|/storage/7F211EAF06F488D4
"""


@pytest.fixture(autouse=True)
def features(monkeypatch):
    monkeypatch.setitem(device_storage._features, "serial", {"ls_v2", "stat_v2"})


def _storage(rows, stat):
    class Sync:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def listing(self, folder, v2):
            return rows

        async def stat(self, path, v2):
            return stat

    async def opened(serial):
        return Sync()

    return opened


def test_units_are_the_internal_storage_then_cards_then_drives():
    assert device_storage._units_in(REPORT) == [
        {"id": "internal", "kind": "internal", "label": "", "used": 614400, "total": 1024000, "access": "open"},
        {"id": "1A2B-3C4D", "kind": "card", "label": "", "used": 409600, "total": 1024000, "access": "open"},
        {"id": "7F211EAF06F488D4", "kind": "usb", "label": "My drive", "used": 20480, "total": 25600, "access": "open"},
        {"id": "0000-0000", "kind": "usb", "label": "Out of reach", "used": 0, "total": 268435456, "access": "blocked"},
    ]


def test_only_usb_drives_are_told_as_granted_by_the_setting():
    found = device_storage._units_in(f"persist.sys.adoptable=force_on\n{REPORT}")
    assert [unit["access"] for unit in found] == ["open", "open", "granted", "blocked"]


@pytest.fixture
def phone(monkeypatch):
    """A phone whose reports come in order, and the commands it was sent."""
    sent = []

    def answering(*reports, refused=False):
        left = list(reports)

        async def shell(serial, command, timeout=None):
            if command == device_storage._UNITS_COMMAND:
                return left.pop(0)
            sent.append(command)
            if refused:
                raise DeviceError(device_storage.FAILED, "Permission denied")
            return ""

        monkeypatch.setattr(device_storage, "_shell", shell)
        return sent

    return answering


REACHED = REPORT.replace("path=/mnt/media_rw/0000-0000", "path=/storage/0000-0000")


async def test_allowing_usb_waits_for_every_drive_and_tells_the_units(phone):
    sent = phone(REPORT, f"persist.sys.adoptable=force_on\n{REACHED}")
    assert {unit["access"] for unit in await device_storage.allow_usb("serial", True) if unit["kind"] == "usb"} == {"granted"}
    assert sent[0].startswith("sm set-force-adoptable on && ")
    assert "[ -d /storage/0000-0000 ]" in sent[0] and "[ -d /storage/7F211EAF06F488D4 ]" in sent[0]


async def test_denying_usb_puts_back_what_the_phone_does(phone):
    sent = phone(REACHED, REPORT)
    assert "blocked" in [unit["access"] for unit in await device_storage.allow_usb("serial", False)]
    assert sent[0].startswith("sm set-force-adoptable default && ") and "! [ -d /storage/0000-0000 ]" in sent[0]


@pytest.mark.parametrize("refused", [True, False])
async def test_a_phone_that_does_not_give_in_is_told_as_blocked(phone, refused):
    phone(REPORT, REPORT, refused=refused)
    with pytest.raises(DeviceError) as failed:
        await device_storage.allow_usb("serial", True)
    assert failed.value.reason == device_storage.BLOCKED


@pytest.mark.parametrize(("rows", "stat"), [([], (0o040770, 0, 0)), ([("a", 0o100660, 1, 1)], None)])
async def test_a_folder_that_exists_is_listed(monkeypatch, rows, stat):
    monkeypatch.setattr(device_storage._Sync, "open", _storage(rows, stat))
    assert [entry["name"] for entry in await device_storage.listing("serial", "internal/x")] == [name for name, *_ in rows]


async def test_hidden_files_are_told_apart(monkeypatch):
    rows = [(".", 0o040770, 0, 0), ("..", 0o040770, 0, 0), (".thumbnails", 0o040770, 0, 0), ("a", 0o100660, 1, 1)]
    monkeypatch.setattr(device_storage._Sync, "open", _storage(rows, None))
    found = await device_storage.listing("serial", "internal/x")
    assert {entry["name"]: entry["hidden"] for entry in found} == {".thumbnails": True, "a": False}


@pytest.mark.parametrize("hidden", [False, True])
async def test_a_search_enters_hidden_folders_only_when_asked(monkeypatch, hidden):
    asked = []

    async def shell(serial, command):
        asked.append(command)
        return "regular file|5|1|/sdcard/x/.cache/a.txt\n"

    monkeypatch.setattr(device_storage, "_shell", shell)
    found = await device_storage.search("serial", "internal/x", "a", hidden)
    assert ("-name '.?*' -prune" in asked[0]) is not hidden
    assert [(entry["name"], entry["hidden"]) for entry in found] == [(".cache/a.txt", False)]


async def test_a_folder_that_is_gone_is_not_an_empty_one(monkeypatch):
    monkeypatch.setattr(device_storage._Sync, "open", _storage([], None))
    with pytest.raises(DeviceError) as failed:
        await device_storage.listing("serial", "0000-0000/DCIM")
    assert failed.value.reason == MISSING


def test_a_device_that_reports_nothing_still_has_its_internal_storage():
    assert device_storage._units_in("") == [{"id": "internal", "kind": "internal", "label": "", "used": 0, "total": 0, "access": "open"}]


@pytest.mark.parametrize(("relative", "path"), [
    ("internal", "/sdcard"),
    ("internal/DCIM/a b.jpg", "/sdcard/DCIM/a b.jpg"),
    ("1A2B-3C4D", "/storage/1A2B-3C4D"),
    ("1A2B-3C4D/DCIM", "/storage/1A2B-3C4D/DCIM"),
])
def test_a_path_starts_with_its_unit_both_ways(relative, path):
    assert device_storage.located(relative) == path
    assert device_storage._relative(path) == relative


@pytest.mark.parametrize("relative", ["", "/", "..", "internal/../x", "emulated/0", "self/primary", "a b/x", "-rf/x"])
def test_a_path_outside_the_units_is_refused(relative):
    with pytest.raises(DeviceError):
        device_storage.located(relative)


@pytest.mark.parametrize("relative", ["internal", "1A2B-3C4D"])
def test_a_unit_is_never_renamed_nor_deleted(relative):
    with pytest.raises(DeviceError):
        device_storage._named(relative)
