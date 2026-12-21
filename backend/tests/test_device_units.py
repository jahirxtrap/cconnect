import pytest

from services import device_storage
from services.devices import DeviceError

REPORT = """Disks:
  DiskInfo{disk:179,0}:
    flags=ADOPTABLE|SD size=256000000000 label= volumeCount=1
    sysPath=/sys//devices/mmcblk0
  DiskInfo{disk:8,0}:
    flags=ADOPTABLE|USB size=62109253632 label=Kingston volumeCount=1
    sysPath=/sys//devices/sda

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


def test_units_are_the_internal_storage_then_cards_then_drives():
    assert device_storage._units_in(REPORT) == [
        {"id": "internal", "kind": "internal", "label": "", "used": 614400, "total": 1024000},
        {"id": "1A2B-3C4D", "kind": "card", "label": "", "used": 409600, "total": 1024000},
        {"id": "7F211EAF06F488D4", "kind": "usb", "label": "My drive", "used": 20480, "total": 25600},
    ]


def test_a_device_that_reports_nothing_still_has_its_internal_storage():
    assert device_storage._units_in("") == [{"id": "internal", "kind": "internal", "label": "", "used": 0, "total": 0}]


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


@pytest.mark.parametrize("relative", ["internal", "1A2B-3C4D", "internal/.hidden"])
def test_a_unit_is_never_renamed_nor_deleted(relative):
    with pytest.raises(DeviceError):
        device_storage._named(relative)
