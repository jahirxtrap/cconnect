"""Android system images from Google's repository, and emulators built from them."""

import hashlib
import json
import platform
import re
import shutil
import stat
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ElementTree
import zipfile
from pathlib import Path
from typing import Callable, Optional

from core import paths
from core.packages import NO_WINDOW
from services import device_tools

REPOSITORY = "https://dl.google.com/android/repository/"
PACKAGES_FILE = "repository2-3.xml"
IMAGES_FILE = "sys-img2-3.xml"
PLAY_STORE = "google_apis_playstore"
GOOGLE_APIS = "google_apis"
IMAGE_TAGS = (PLAY_STORE, GOOGLE_APIS)
EMULATOR_PACKAGE = "emulator"
STABLE_CHANNEL = "channel-0"
SYSTEM_IMAGES = "system-images"
LICENSES = "licenses"

EMULATOR_STAGE = "emulator"
IMAGE_STAGE = "image"
UNPACK_STAGE = "unpack"
CREATE_STAGE = "create"

CATALOG_FAILED = "catalog"
CREATE_FAILED = "create"
CANCELLED = "cancelled"

_FETCH_TIMEOUT = 30
_DOWNLOAD_TIMEOUT = 60
_ACCEL_TIMEOUT = 20
_CHUNK = 1024 * 1024
_UNPACK_FACTOR = 2.5
_DATA_PARTITION = 6 * 1024 ** 3
_HEAP_SIZE = 256
_CORES = 4
_ACCEL_MARK = "accel"
_SOURCE_PROPERTIES = "source.properties"
_STAGING = ".cconnect-"
_EXTENSION = "-ext"
_UNSAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
_API_LEVEL = re.compile(r"\d{1,3}(?:\.\d{1,2})?")
_TAG_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_HOST_OS = {"win32": "windows", "darwin": "macosx", "linux": "linux"}.get(sys.platform)
_MACHINE = platform.machine().lower()
_HOST_ARCH = {"amd64": "x64", "x86_64": "x64", "arm64": "aarch64", "aarch64": "aarch64"}.get(_MACHINE)
HOST_ABI = {"x64": "x86_64", "aarch64": "arm64-v8a"}.get(_HOST_ARCH or "")
PROFILES: dict[str, dict] = json.loads(paths.DEVICE_PROFILES_FILE.read_text(encoding="utf-8"))

Progress = Callable[[str, float], None]


class CatalogError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


def _local(tag: str) -> str:
    return tag.rpartition("}")[2]


def _child(element: Optional[ElementTree.Element], name: str) -> Optional[ElementTree.Element]:
    return next((item for item in element if _local(item.tag) == name), None) if element is not None else None


def _text(element: Optional[ElementTree.Element], name: str) -> str:
    found = _child(element, name)
    return (found.text or "").strip() if found is not None else ""


def _revision(element: Optional[ElementTree.Element]) -> tuple[int, ...]:
    if element is None:
        return ()
    return tuple(int(_text(element, part) or 0) for part in ("major", "minor", "micro"))


def _fetch(url: str) -> ElementTree.Element:
    with urllib.request.urlopen(url, timeout=_FETCH_TIMEOUT) as response:
        return ElementTree.fromstring(response.read())


def _packages(root: ElementTree.Element) -> list[ElementTree.Element]:
    return [item for item in root if _local(item.tag) == "remotePackage"]


def _license_texts(root: ElementTree.Element) -> dict[str, str]:
    return {item.get("id", ""): (item.text or "").strip() for item in root if _local(item.tag) == "license" and item.get("id")}


def _ref(package: ElementTree.Element, name: str) -> str:
    found = _child(package, name)
    return found.get("ref", "") if found is not None else ""


def _archive(package: ElementTree.Element, base: str) -> Optional[dict]:
    for archive in _child(package, "archives") or []:
        host, arch = _text(archive, "host-os"), _text(archive, "host-arch")
        complete = _child(archive, "complete")
        checksum = _child(complete, "checksum")
        if (host and host != _HOST_OS) or (arch and arch != _HOST_ARCH) or checksum is None:
            continue
        return {"url": base + _text(complete, "url"), "size": int(_text(complete, "size") or 0), "sha1": (checksum.text or "").strip()}
    return None


def _needed_emulator(package: ElementTree.Element) -> tuple[int, ...]:
    for dependency in _child(package, "dependencies") or []:
        if dependency.get("path") == EMULATOR_PACKAGE:
            return _revision(_child(dependency, "min-revision"))
    return ()


def _level(api: str) -> int:
    head = api.partition(".")[0]
    return int(head) if head.isdigit() else 0


def _newest(api: str) -> tuple[int, ...]:
    parts = [int(part) for part in api.split(".") if part.isdigit()]
    return tuple(-part for part in [*parts, 0, 0][:3])


def _image(image_id: str, tag: str, label: str) -> dict:
    api = image_id.split(";")[1].removeprefix("android-")
    return {"id": image_id, "api": api, "level": _level(api), "tag": tag, "play": tag == PLAY_STORE, "label": label}


def _installed() -> dict[str, dict]:
    found: dict[str, dict] = {}
    for home in device_tools.sdk_homes():
        for marker in sorted((home / SYSTEM_IMAGES).glob(f"*/*/*/{_SOURCE_PROPERTIES}")):
            image_id = ";".join([SYSTEM_IMAGES, *marker.parent.relative_to(home / SYSTEM_IMAGES).parts])
            values = device_tools.properties(marker)
            if image_id in found or values.get("SystemImage.Abi") != HOST_ABI:
                continue
            tag = values.get("SystemImage.TagId", marker.parent.parent.name)
            found[image_id] = {**_image(image_id, tag, values.get("SystemImage.TagDisplay", tag)), "size": paths.tree_size(marker.parent)}
    return found


def _remote() -> tuple[dict[str, dict], dict[str, str]]:
    images: dict[str, dict] = {}
    licenses: dict[str, str] = {}
    for tag in IMAGE_TAGS:
        base = f"{REPOSITORY}sys-img/{tag}/"
        root = _fetch(base + IMAGES_FILE)
        licenses.update(_license_texts(root))
        for package in _packages(root):
            image_id = package.get("path", "")
            details = _child(package, "type-details")
            archive = _archive(package, base)
            parts = image_id.split(";")
            if len(parts) != 4 or parts[2] != tag or _ref(package, "channelRef") != STABLE_CHANNEL or _EXTENSION in parts[1]:
                continue
            if _text(details, "abi") != HOST_ABI or archive is None:
                continue
            label = _text(_child(details, "tag"), "display") or tag
            images[image_id] = {**_image(image_id, tag, label), "license": _ref(package, "uses-license"), "emulator": _needed_emulator(package), "archive": archive}
    return images, licenses


def _emulator_offer() -> tuple[Optional[dict], dict[str, str]]:
    root = _fetch(REPOSITORY + PACKAGES_FILE)
    for package in _packages(root):
        if package.get("path") == EMULATOR_PACKAGE and _ref(package, "channelRef") == STABLE_CHANNEL:
            archive = _archive(package, REPOSITORY)
            offer = archive and {"revision": _revision(_child(package, "revision")), "license": _ref(package, "uses-license"), "archive": archive}
            return offer, _license_texts(root)
    return None, {}


def _license_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def license_accepted(license_id: str, text: str) -> bool:
    try:
        return _license_hash(text) in (device_tools.sdk_home() / LICENSES / license_id).read_text(encoding="utf-8").split()
    except OSError:
        return False


def _accept(license_id: str, text: str) -> None:
    if license_accepted(license_id, text):
        return
    folder = device_tools.sdk_home() / LICENSES
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / license_id).open("a", encoding="utf-8") as file:
        file.write(f"\n{_license_hash(text)}")


def acceleration() -> Optional[dict]:
    """Whether the emulator can use the machine's hypervisor, as -accel-check reports it."""
    executable = device_tools.emulator_path()
    if executable is None:
        return None
    try:
        done = subprocess.run(
            [executable, "-accel-check"], capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=_ACCEL_TIMEOUT, creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "detail": str(exc)}
    lines = [line.strip() for line in done.stdout.splitlines() if line.strip()]
    if f"{_ACCEL_MARK}:" not in lines:
        return {"ok": done.returncode == 0, "detail": " ".join(lines)}
    body = lines[lines.index(f"{_ACCEL_MARK}:") + 1:]
    body = body[:body.index(_ACCEL_MARK)] if _ACCEL_MARK in body else body
    return {"ok": bool(body) and body[0] == "0", "detail": " ".join(body[1:])}


def _emulator_needed(minimum: tuple[int, ...]) -> bool:
    present = device_tools.emulator_revision()
    return present is None or (bool(minimum) and present < minimum)


class Plan:
    """What creating an emulator from one image takes: the downloads and the licenses they carry."""

    def __init__(self, image: dict, emulator: Optional[dict], licenses: dict[str, str]):
        self.image = image
        self.emulator = emulator if emulator and _emulator_needed(image.get("emulator", ())) else None
        needed = [image.get("license") if image.get("archive") else None, self.emulator["license"] if self.emulator else None]
        self.licenses = {lic: licenses.get(lic, "") for lic in needed if lic}

    @property
    def archives(self) -> list[dict]:
        return [archive for archive in (self.image.get("archive"), self.emulator["archive"] if self.emulator else None) if archive]

    @property
    def download(self) -> int:
        return sum(archive["size"] for archive in self.archives if not archive.get("path"))

    @property
    def pending_licenses(self) -> dict[str, str]:
        return {lic: text for lic, text in self.licenses.items() if not license_accepted(lic, text)}


def _host_check() -> None:
    if HOST_ABI is None or _HOST_OS is None:
        raise CatalogError(CATALOG_FAILED, f"the emulator does not run on {sys.platform} {_MACHINE}")


def _offers(remote: bool = True) -> tuple[dict[str, dict], Optional[dict], dict[str, str], Optional[str]]:
    _host_check()
    installed = {image_id: {**image, "archive": None} for image_id, image in _installed().items()}
    if not remote:
        return installed, None, {}, None
    try:
        offered, licenses = _remote()
        emulator, emulator_licenses = _emulator_offer()
    except (urllib.error.URLError, OSError, ElementTree.ParseError) as exc:
        return installed, None, {}, str(exc)
    images = dict(offered)
    for image_id, image in installed.items():
        images[image_id] = {**images.get(image_id, image), "archive": None, "size": image["size"]}
    return images, emulator, {**licenses, **emulator_licenses}, None


def catalog(remote: bool = True) -> dict:
    """The images this machine boots, installed ones first; without remote, only what is on disk."""
    images, emulator, licenses, failure = _offers(remote)
    listed = sorted(images.values(), key=lambda image: (image.get("archive") is not None, _newest(image["api"]), not image["play"]))
    plans = [Plan(image, emulator, licenses) for image in listed]
    pending = {lic: text for plan in plans for lic, text in plan.pending_licenses.items()}
    return {
        "images": [described(plan) for plan in plans],
        "profiles": [{"id": key, "name": profile["name"]} for key, profile in PROFILES.items()],
        "licenses": pending,
        "emulator": device_tools.emulator_path() is not None,
        "acceleration": acceleration() if remote else None,
        "free": shutil.disk_usage(device_tools.sdk_home()).free,
        "failure": failure,
    }


def plan(image_id: str) -> Plan:
    images, emulator, licenses, failure = _offers()
    if image_id not in images:
        raise CatalogError(CATALOG_FAILED, failure or f"{image_id} is not offered for this machine")
    found = Plan(images[image_id], emulator, licenses)
    if found.emulator is None and _emulator_needed(images[image_id].get("emulator", ())) and device_tools.emulator_path() is None:
        raise CatalogError(CATALOG_FAILED, failure or "the emulator package is not offered for this machine")
    return found


def needed_space(found: Plan) -> int:
    return int(sum(archive["size"] for archive in found.archives) * _UNPACK_FACTOR)


def local_image(path: Path) -> dict:
    """A system image archive on this machine, described by the source.properties inside it."""
    try:
        with zipfile.ZipFile(path) as bundle:
            marker = next((name for name in bundle.namelist() if name.count("/") == 1 and name.endswith(f"/{_SOURCE_PROPERTIES}")), None)
            values = device_tools.parse_properties(bundle.read(marker).decode("utf-8", "replace")) if marker else {}
    except (OSError, zipfile.BadZipFile) as exc:
        raise CatalogError(CATALOG_FAILED, str(exc)) from exc
    api, tag, abi = values.get("AndroidVersion.ApiLevel"), values.get("SystemImage.TagId"), values.get("SystemImage.Abi")
    if not api or not tag or not abi or not _API_LEVEL.fullmatch(api) or not _TAG_ID.fullmatch(tag):
        raise CatalogError(CATALOG_FAILED, f"{path.name} is not an Android system image")
    if abi != HOST_ABI:
        raise CatalogError(CATALOG_FAILED, f"{path.name} is for {abi} and this machine runs {HOST_ABI}")
    image = _image(";".join([SYSTEM_IMAGES, f"android-{api}", tag, abi]), tag, values.get("SystemImage.TagDisplay", tag))
    return {**image, "archive": {"path": str(path), "size": path.stat().st_size}}


def local_plan(path: Path) -> Plan:
    _host_check()
    image = local_image(path)
    if not _emulator_needed(()):
        return Plan(image, None, {})
    try:
        emulator, licenses = _emulator_offer()
    except (urllib.error.URLError, OSError, ElementTree.ParseError) as exc:
        raise CatalogError(CATALOG_FAILED, str(exc)) from exc
    if emulator is None:
        raise CatalogError(CATALOG_FAILED, "the emulator package is not offered for this machine")
    return Plan(image, emulator, licenses)


def described(found: Plan) -> dict:
    """An image as the apps list it, with what creating an emulator from it takes."""
    return {
        "id": found.image["id"],
        "api": found.image["api"],
        "play": found.image["play"],
        "label": found.image["label"],
        "installed": found.image.get("archive") is None,
        "size": found.image.get("size"),
        "download": found.download,
        "space": needed_space(found),
        "licenses": sorted(found.pending_licenses),
    }


def described_local(path: Path) -> dict:
    found = local_plan(path)
    return {"image": {**described(found), "path": str(path)}, "licenses": found.pending_licenses}


def avd_id(name: str, taken: set[str]) -> str:
    base = _UNSAFE_NAME.sub("_", name.strip()).strip("_") or EMULATOR_PACKAGE
    candidates = (base if number == 1 else f"{base}_{number}" for number in range(1, 1000))
    return next(candidate for candidate in candidates if candidate not in taken)


def _download(archive: dict, target: Path, stage: str, progress: Progress, cancelled: Callable[[], bool]) -> None:
    digest = hashlib.sha1()
    done = 0
    with urllib.request.urlopen(archive["url"], timeout=_DOWNLOAD_TIMEOUT) as response, target.open("wb") as file:
        while chunk := response.read(_CHUNK):
            if cancelled():
                raise CatalogError(CANCELLED)
            file.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            progress(stage, done / archive["size"] if archive["size"] else 0)
    if digest.hexdigest() != archive["sha1"]:
        raise CatalogError(CREATE_FAILED, f"{archive['url']} does not match its checksum")


def _unpack(archive: Path, target: Path) -> None:
    """Extracts a package keeping the executable bits the emulator's binaries need outside Windows."""
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            destination = (target / member.filename).resolve()
            if not destination.is_relative_to(root):
                raise CatalogError(CREATE_FAILED, f"{member.filename} leaves the package folder")
            bundle.extract(member, target)
            mode = member.external_attr >> 16
            if mode and not member.is_dir() and stat.S_IMODE(mode) & stat.S_IXUSR:
                destination.chmod(destination.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _install(archive: dict, folder: Path, stage: str, progress: Progress, cancelled: Callable[[], bool]) -> None:
    """Downloads a package, or takes its local archive, and swaps its single top folder into place."""
    home = device_tools.sdk_home()
    if not folder.resolve().is_relative_to(home.resolve()):
        raise CatalogError(CREATE_FAILED, f"{folder} is outside the SDK")
    staging = home / f"{_STAGING}{uuid.uuid4().hex}"
    staging.mkdir(parents=True)
    try:
        bundle = Path(archive["path"]) if archive.get("path") else staging / "package.zip"
        if not archive.get("path"):
            _download(archive, bundle, stage, progress, cancelled)
        progress(UNPACK_STAGE, 0)
        unpacked = staging / "files"
        _unpack(bundle, unpacked)
        tops = list(unpacked.iterdir())
        if len(tops) != 1 or not tops[0].is_dir():
            raise CatalogError(CREATE_FAILED, f"{archive.get('url') or bundle.name} does not hold a single folder")
        previous = staging / "previous"
        if folder.exists():
            folder.rename(previous)
        folder.parent.mkdir(parents=True, exist_ok=True)
        try:
            tops[0].rename(folder)
        except OSError:
            if previous.exists():
                previous.rename(folder)
            raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _config(profile: dict, image: dict, avd: str, name: str) -> dict[str, str]:
    abi = HOST_ABI or ""
    return {
        "AvdId": avd,
        "PlayStore.enabled": "true" if image["play"] else "false",
        "abi.type": abi,
        "avd.ini.displayname": name,
        "avd.ini.encoding": "UTF-8",
        "disk.dataPartition.size": str(_DATA_PARTITION),
        "hw.accelerometer": "yes",
        "hw.audioInput": "yes",
        "hw.battery": "yes",
        "hw.camera.back": "virtualscene",
        "hw.camera.front": "emulated",
        "hw.cpu.arch": "arm64" if abi.startswith("arm64") else abi,
        "hw.cpu.ncore": str(_CORES),
        "hw.device.manufacturer": "Google",
        "hw.device.name": profile["id"],
        "hw.gps": "yes",
        "hw.gpu.enabled": "yes",
        "hw.gpu.mode": "auto",
        "hw.initialOrientation": "landscape" if profile["landscape"] else "portrait",
        "hw.keyboard": "yes",
        "hw.lcd.density": str(profile["density"]),
        "hw.lcd.height": str(profile["height"]),
        "hw.lcd.width": str(profile["width"]),
        "hw.mainKeys": "no",
        "hw.ramSize": str(profile["ram"]),
        "hw.sdCard": "no",
        "hw.sensors.orientation": "yes",
        "hw.sensors.proximity": "yes",
        "image.sysdir.1": "/".join(image["id"].split(";")) + "/",
        "tag.display": image["label"],
        "tag.id": image["tag"],
        "vm.heapSize": str(_HEAP_SIZE),
    }


def _write_ini(path: Path, values: dict[str, str]) -> None:
    path.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")


def create(
    found: Plan, profile_id: str, name: str, avd: str, avd_home: Path, progress: Progress, cancelled: Callable[[], bool],
) -> None:
    """Downloads what the plan lacks, accepting its licenses, and writes the emulator's files."""
    if profile_id not in PROFILES:
        raise CatalogError(CREATE_FAILED, f"{profile_id} is not a known device")
    for license_id, text in found.licenses.items():
        _accept(license_id, text)
    home = device_tools.sdk_home()
    if found.emulator is not None:
        _install(found.emulator["archive"], home / EMULATOR_PACKAGE, EMULATOR_STAGE, progress, cancelled)
    if found.image.get("archive") is not None:
        _install(found.image["archive"], home.joinpath(*found.image["id"].split(";")), IMAGE_STAGE, progress, cancelled)
    progress(CREATE_STAGE, 0)
    folder = avd_home / f"{avd}.avd"
    header = avd_home / f"{avd}.ini"
    folder.mkdir(parents=True, exist_ok=False)
    try:
        _write_ini(folder / "config.ini", _config({**PROFILES[profile_id], "id": profile_id}, found.image, avd, name))
        _write_ini(header, {
            "avd.ini.encoding": "UTF-8",
            "path": str(folder),
            "path.rel": str(Path(avd_home.name) / folder.name),
            "target": f"android-{found.image['api']}",
        })
    except OSError:
        shutil.rmtree(folder, ignore_errors=True)
        header.unlink(missing_ok=True)
        raise
