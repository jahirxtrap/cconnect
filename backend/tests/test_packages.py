import shutil
import subprocess
import sys
import tomllib
from subprocess import CompletedProcess

import pytest
from packaging.requirements import Requirement

from core import cli, packages, paths, sdk
from services import licenses

SDK_VERSION = "1.0"


@pytest.fixture
def shelf(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(tmp_path)
    whole = tmp_path / "whole-1.2.dist-info"
    whole.mkdir()
    (whole / "METADATA").write_text("Metadata-Version: 2.1\nName: whole\nVersion: 1.2\n", encoding="utf-8")
    (tmp_path / "broken-1.0.dist-info").mkdir()


@pytest.mark.parametrize(("name", "version"), [("whole", "1.2"), ("broken", None), ("missing", None)])
def test_a_half_installed_package_counts_as_missing(shelf, name, version):
    assert packages.installed_version(name) == version
    assert (licenses._found(name) is None) == (version is None)


@pytest.mark.parametrize("script", ["install.sh", "install.ps1"])
def test_the_installers_ask_for_the_python_the_server_needs(script):
    project = tomllib.loads((paths.BACKEND_DIR / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert f'"{project["requires-python"]}"' in (paths.BACKEND_DIR.parent / script).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("system", "machine", "ready"),
    [("darwin", "x86_64", "48.0.1"), ("darwin", "arm64", "51.0.1"), ("linux", "x86_64", "51.0.1"), ("win32", "AMD64", "51.0.1")],
)
def test_every_system_asks_for_a_cryptography_that_comes_built(system, machine, ready):
    project = tomllib.loads((paths.BACKEND_DIR / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    here = {"sys_platform": system, "platform_machine": machine}
    asked = [item for item in map(Requirement, project["dependencies"]) if item.name == "cryptography" and item.marker.evaluate(here)]
    assert [ready in item.specifier for item in asked] == [True]


def test_an_install_asks_for_no_compiler():
    shown = packages.run([sys.executable, "-c", "import os; print(os.environ['SKIP_CYTHON'])"])
    assert shown.stdout.strip() == "1"


def test_an_install_belongs_to_uv_when_it_keeps_its_receipt(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(packages.shutil, "which", lambda name: name)
    assert packages.uv_tool() == ""
    (tmp_path / packages.UV_RECEIPT).touch()
    assert packages.uv_tool() == "uv"


@pytest.mark.parametrize(
    ("receipt", "pip", "found", "installer"),
    [(True, True, "uv", "uv"), (False, True, "uv", "pip"), (False, False, "uv", "uv"), (False, False, None, "pip")],
)
def test_packages_change_with_the_installer_the_environment_has(monkeypatch, tmp_path, receipt, pip, found, installer):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(packages.shutil, "which", lambda name: found)
    monkeypatch.setattr(packages, "find_spec", lambda name: pip or None)
    if receipt:
        (tmp_path / packages.UV_RECEIPT).touch()
    start = {"uv": ["uv", "pip"], "pip": [sys.executable, "-m", "pip"]}[installer]
    for command in (packages.install_command("some"), packages.uninstall_command("some"), packages._mend_command("some", ())):
        assert command[: len(start)] == start
    assert packages.upgrade_command("some") == (["uv", "tool", "upgrade", "some"] if receipt else packages.install_command("some"))


class Uv:
    def __init__(self, *codes):
        self.codes = list(codes)
        self.commands = []
        self.before = lambda: None

    def __call__(self, command):
        self.commands.append(command)
        self.before()
        return CompletedProcess(command, self.codes.pop(0), "", "said")


@pytest.fixture
def environment(monkeypatch, tmp_path):
    site = tmp_path / "site-packages"
    site.mkdir()
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(packages, "uv_tool", lambda: "uv")
    monkeypatch.setattr(packages, "_site", lambda: site.resolve())
    return site


def _use(monkeypatch, *codes) -> Uv:
    uv = Uv(*codes)
    monkeypatch.setattr(packages, "run", uv)
    return uv


def test_a_change_that_ends_leaves_no_mark(environment, monkeypatch):
    uv = _use(monkeypatch, 0, 1)
    seen = []
    uv.before = lambda: seen.append(packages.cut_short())
    assert packages.change(["uv"]) == (True, "said")
    assert seen == [True]
    assert not packages.cut_short()
    assert packages.change(["uv"]) == (False, "said")
    assert packages.cut_short()


def test_a_change_stopped_halfway_is_known_later(environment, monkeypatch):
    def killed(command):
        raise subprocess.TimeoutExpired(command, 1)

    monkeypatch.setattr(packages, "run", killed)
    assert packages.change(["uv"])[0] is False
    assert packages.cut_short()


@pytest.fixture
def program(environment):
    file = environment / "tool" / ("program.exe" if sys.platform == "win32" else "program")
    file.parent.mkdir()
    shutil.copy(sys.executable if sys.platform != "win32" else shutil.which("ping"), file)
    arguments = ["-n", "60", "127.0.0.1"] if sys.platform == "win32" else ["-c", "import time; time.sleep(60)"]
    running = subprocess.Popen([str(file), *arguments], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    yield file
    running.kill()
    running.wait()


def test_a_program_in_use_steps_aside_while_the_packages_change(program, monkeypatch):
    uv = _use(monkeypatch, 0)
    seen = []
    uv.before = lambda: seen.append(program.exists())
    assert packages.change_around_programs(["uv"])[0]
    assert seen == [False]
    assert not program.exists()


def test_a_program_in_use_comes_back_when_the_change_fails(program, monkeypatch):
    _use(monkeypatch, 1)
    assert not packages.change_around_programs(["uv"])[0]
    assert program.exists()


def test_mending_reinstalls_what_was_left_half_done(environment, monkeypatch):
    half = environment / "claude_agent_sdk-1.0.dist-info"
    half.mkdir()
    uv = _use(monkeypatch, 0)
    assert packages.mend("cconnect==1.0")[0]
    assert uv.commands[0][-3:] == ["--reinstall-package", "claude_agent_sdk", "cconnect==1.0"]
    assert not half.exists()


@pytest.mark.parametrize(("codes", "half", "done", "runs"), [((0,), False, True, 1), ((1,), False, False, 1), ((1, 0), True, True, 2)])
def test_an_sdk_update_that_breaks_it_is_finished(environment, monkeypatch, codes, half, done, runs):
    monkeypatch.setattr(sdk, "installed_version", lambda: SDK_VERSION)
    if half:
        (environment / "claude_agent_sdk-1.0.dist-info").mkdir()
    uv = _use(monkeypatch, *codes)
    assert sdk._upgrade()[0] is done
    assert len(uv.commands) == runs


@pytest.mark.parametrize(("installed", "cut", "mended"), [(True, True, True), (True, False, False), (False, True, False)])
def test_the_server_repairs_a_cut_install_before_it_starts(environment, monkeypatch, installed, cut, mended):
    asked = []
    monkeypatch.setattr(paths, "INSTALLED", installed)
    monkeypatch.setattr(packages, "cut_short", lambda: cut)
    monkeypatch.setattr(packages, "mend", lambda requirement: (asked.append(requirement) or True, ""))
    cli._check_install()
    assert bool(asked) is mended


SITE = "machine.tail.ts.net"


def _served(port, *public):
    return {
        "TCP": {"443": {"HTTPS": True}},
        "Web": {f"{SITE}:443": {"Handlers": {"/": {"Proxy": f"http://127.0.0.1:{port}"}}}},
        **({"AllowFunnel": {f"{SITE}:{outside}": True for outside in public}} if public else {}),
    }


@pytest.mark.parametrize(("command", "served", "kept"), [
    ("funnel", _served(8723, 443), True),
    ("serve", _served(8723), True),
    ("serve", _served(8723, 443), False),
    ("serve", _served(8723, 8443), False),
    ("funnel", _served(8723, 443, 8443), False),
    ("funnel", _served(8723), False),
    ("funnel", _served(9000, 443), False),
    ("funnel", {}, False),
])
def test_a_name_that_is_already_served_is_not_taken_down(monkeypatch, command, served, kept):
    ran = []
    monkeypatch.setattr(cli, "tailscale_status", lambda *of: served)
    monkeypatch.setattr(cli, "_tailscale_session", lambda: _Session())
    monkeypatch.setattr(cli.subprocess, "run", lambda words, **_: ran.append(words[1:]) or CompletedProcess(words, 0, "", ""))
    assert cli._publish(command, 8723) == f"https://{SITE}"
    assert ran == ([] if kept else [[command, "reset"], [command, "--bg", "8723"]])


class _Session:
    def __enter__(self):
        return {"Self": {"DNSName": f"{SITE}."}}

    def __exit__(self, *_):
        return None
