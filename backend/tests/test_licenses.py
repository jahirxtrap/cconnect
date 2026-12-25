from types import SimpleNamespace

import pytest

from services import licenses


class _Metadata(dict):
    def get_all(self, name):
        return self.get(name)


@pytest.fixture
def shelf(monkeypatch):
    def package(name, requires=(), **fields):
        return SimpleNamespace(metadata=_Metadata({"Name": name, **fields}), version="1.0", requires=list(requires), files=[])

    held = {
        "cconnect": package("cconnect", ["web[extra]>=1", "gone>=2"]),
        "web": package("web", ["core", 'fast; extra == "extra"', 'slow; extra == "other"'], **{"License-Expression": "MIT"}),
        "core": package("core", ["web"], Classifier=["License :: OSI Approved", "License :: OSI Approved :: BSD License"]),
        "fast": package("fast", License="Apache-2.0", **{"Project-URL": ["Docs, https://docs", "Repository, https://code"]}),
        "slow": package("slow"),
    }
    monkeypatch.setattr(licenses, "_found", held.get)


def test_it_lists_what_the_server_needs_and_nothing_else(shelf):
    listed = {package["name"]: package for package in licenses.installed()["packages"]}
    assert list(listed) == ["core", "fast", "web"]
    assert [listed[name]["license"] for name in listed] == ["BSD License", "Apache-2.0", "MIT"]
    assert listed["fast"]["url"] == "https://code"


def test_the_real_packages_carry_their_license_texts():
    found = licenses.installed()
    fastapi = next(package for package in found["packages"] if package["name"] == "fastapi")
    assert fastapi["license"] and "Permission is hereby granted" in found["texts"][fastapi["texts"][0]]
