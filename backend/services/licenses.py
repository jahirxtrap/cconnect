"""The licenses of the packages this server runs on, read from the packages themselves."""

import re
from collections.abc import Iterator
from hashlib import sha256
from importlib import metadata

from packaging.requirements import Requirement

from core.packages import installed_version

_PACKAGE = "cconnect"
_LICENSE_FILE = re.compile(r"(?i)^(licen[cs]es?|copying|notice|unlicense)([-_.].*)?$")
_CLASSIFIER = "License :: "
_UNNAMED = "OSI Approved"
_NAMED_LENGTH = 60
_PAGES = ("source", "repository", "homepage", "github")
_ID_LENGTH = 12


def _found(name: str) -> metadata.Distribution | None:
    return metadata.distribution(name) if installed_version(name) else None


def _needed(name: str, extras: frozenset[str], seen: set[tuple[str, frozenset[str]]]) -> Iterator[metadata.Distribution]:
    """The installed packages one needs, through every level."""
    package = _found(name)
    if package is None or (name.lower(), extras) in seen:
        return
    seen.add((name.lower(), extras))
    yield package
    for line in package.requires or []:
        need = Requirement(line)
        if need.marker is None or any(need.marker.evaluate({"extra": extra}) for extra in extras | {""}):
            yield from _needed(need.name, frozenset(need.extras), seen)


def _license(package: metadata.Distribution) -> str:
    said = package.metadata.get("License-Expression") or ""
    if said:
        return said
    lines = [line for line in package.metadata.get_all("Classifier") or [] if line.startswith(_CLASSIFIER)]
    classified = [name for line in lines if (name := line.rpartition(" :: ")[2]) != _UNNAMED]
    if classified:
        return ", ".join(classified)
    named = (package.metadata.get("License") or "").strip()
    return named if len(named) <= _NAMED_LENGTH else named.splitlines()[0][:_NAMED_LENGTH]


def _page(package: metadata.Distribution) -> str:
    listed = [entry.partition(",") for entry in package.metadata.get_all("Project-URL") or []]
    pages = {label.strip().lower(): url.strip() for label, _, url in listed}
    return next((pages[label] for label in _PAGES if label in pages), None) or package.metadata.get("Home-page") or next(iter(pages.values()), "")


def _texts(package: metadata.Distribution) -> list[str]:
    files = [file for file in package.files or [] if _LICENSE_FILE.match(file.name) and ".dist-info" in str(file.parent)]
    return [text for file in files if (text := file.locate().read_text(encoding="utf-8", errors="replace").strip())]


def installed() -> dict:
    """Every package the server needs, with its license texts stored once each."""
    texts: dict[str, str] = {}
    packages: dict[str, dict] = {}
    for package in _needed(_PACKAGE, frozenset(), set()):
        name = package.metadata["Name"]
        if name.lower() == _PACKAGE or name in packages:
            continue
        held = []
        for text in _texts(package):
            key = sha256(text.encode()).hexdigest()[:_ID_LENGTH]
            texts[key] = text
            held.append(key)
        packages[name] = {
            "name": name,
            "version": package.version,
            "license": _license(package),
            "url": _page(package),
            "texts": held,
        }
    return {"packages": sorted(packages.values(), key=lambda package: package["name"].lower()), "texts": texts}
