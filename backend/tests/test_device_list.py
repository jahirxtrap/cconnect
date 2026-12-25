import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core import db, keyed
from core.models import Device
from routers.devices import router
from services import adb, device_tools, devices
from services.devices import CONNECT_SERVICE, IOS, MODEL, SERIAL, DevicesHub
from services.iphones import NotIphone, Remote, iphones

HARDWARE = "R5CT1234ABC"
ADDRESS = "192.168.1.20:41234"
MOVED = "192.168.1.20:37001"
SAVED = {"id": "my-phone", "serial": HARDWARE, "name": "My phone", "model": "SM-X000", "address": ADDRESS, "platform": "android"}
NEIGHBOUR = {**SAVED, "id": "other-phone", "serial": "R5CT9999XYZ", "name": "Other phone", "address": "192.168.1.20:40000"}


def _row(serial, kind, state="offline"):
    return {"serial": serial, "state": state, "kind": kind, "transport": "1"}


@pytest.fixture
def hub(monkeypatch):
    monkeypatch.setattr(device_tools, "emulator_path", lambda: None)
    hub = DevicesHub()
    hub._saved = [SAVED]
    return hub


@pytest.mark.parametrize("state", ["offline", "unauthorized", "device"])
@pytest.mark.parametrize(("serial", "kind"), [(HARDWARE, "usb"), (ADDRESS, "wifi"), (MOVED, "wifi")])
def test_a_saved_phone_keeps_its_name_until_it_answers(hub, serial, kind, state):
    hub._rows = {serial: _row(serial, kind, state)}
    shown = hub.snapshot()
    assert [(device["name"], device["saved"]) for device in shown["devices"]] == [("My phone", "my-phone")]
    assert [entry["connected"] for entry in shown["saved"]] == [True]


def test_a_phone_seen_on_the_network_is_told_by_its_serial(hub):
    hub._saved = [SAVED, NEIGHBOUR]
    hub._services = [{"service": CONNECT_SERVICE, "instance": f"adb-{NEIGHBOUR['serial']}-aBcDeF", "address": MOVED}]
    hub._rows = {MOVED: _row(MOVED, "wifi")}
    shown = hub.snapshot()
    assert shown["devices"][0]["name"] == "Other phone"
    assert {entry["id"]: (entry["found"], entry["address"]) for entry in shown["saved"]} == {"my-phone": (False, ADDRESS), "other-phone": (True, MOVED)}


def test_a_phone_that_answered_never_takes_the_name_of_who_had_its_address(hub):
    hub._rows = {MOVED: _row(MOVED, "wifi", "device")}
    hub._info = {MOVED: {SERIAL: NEIGHBOUR["serial"], MODEL: "SM-Y000"}}
    assert [(device["name"], device["saved"]) for device in hub.snapshot()["devices"]] == [("SM-Y000", None)]


@pytest.fixture
def client(monkeypatch):
    db.init_db()
    with db.Session() as session:
        session.query(Device).delete()
        session.commit()
    monkeypatch.setattr(device_tools, "emulator_path", lambda: None)
    monkeypatch.setattr(device_tools, "adb_path", lambda: None)

    async def refuses(self, address, *_credentials):
        raise NotIphone(address)

    monkeypatch.setattr(type(iphones), "connect", refuses)
    monkeypatch.setattr(keyed, "key_matches", lambda _key: True)
    app = FastAPI()
    app.include_router(router)
    yield TestClient(app)
    devices.hub._saved = []


def _remembered(**fields):
    entry = devices.remember(**{"serial": HARDWARE, "name": "My phone", "model": "SM-X000", "address": ADDRESS, **fields})
    devices.hub.reload_saved()
    return entry


def _answering(monkeypatch, serial, reply="connected to {0}"):
    dropped = []

    async def connect(target):
        return reply.format(target)

    async def disconnect(target):
        dropped.append(target)
        return ""

    async def properties(_target, _names):
        return {SERIAL: serial, MODEL: "SM-Y000"}

    monkeypatch.setattr(adb, "connect", connect)
    monkeypatch.setattr(adb, "disconnect", disconnect)
    monkeypatch.setattr(adb, "properties", properties)
    return dropped


def _connect(client, entry, address=None):
    return client.post(f"/devices/saved/{entry['id']}/connect", json={"address": address} if address else {})


def test_the_saved_phone_answers_at_the_written_address(client, monkeypatch):
    _answering(monkeypatch, HARDWARE)
    assert _connect(client, _remembered(), MOVED).status_code == 200


def test_another_phone_at_the_written_address_is_told_by_name(client, monkeypatch):
    entry = _remembered()
    _remembered(serial=NEIGHBOUR["serial"], name="Other phone", address=None)
    _answering(monkeypatch, NEIGHBOUR["serial"])
    answer = _connect(client, entry, MOVED)
    assert (answer.status_code, answer.json()["data"]) == (422, {"reason": "other", "detail": "Other phone"})
    assert devices.find_saved(entry["id"])["address"] == ADDRESS


def test_a_phone_that_does_not_know_the_server_leaves_no_row_behind(client, monkeypatch):
    dropped = _answering(monkeypatch, HARDWARE, "failed to connect to {0}")
    answer = _connect(client, _remembered(), MOVED)
    assert (answer.status_code, answer.json()["data"]["reason"]) == (422, "unpaired")
    assert dropped == [MOVED]


def test_an_address_belongs_to_the_last_phone_that_answered_there(client):
    entry = _remembered()
    _remembered(serial=NEIGHBOUR["serial"], name="Other phone")
    assert devices.find_saved(entry["id"])["address"] is None


@pytest.mark.parametrize(("answering", "status"), [("saved", 200), ("another", 422)])
def test_an_iphone_that_moved_uses_the_pairing_it_has(client, monkeypatch, answering, status):
    entry = _remembered(serial="saved", name="My iPhone", platform=IOS, token="token", certificate="certificate")
    used = []

    async def connect(self, address, token="", certificate=""):
        used.append((address, token, certificate))
        return Remote(answering, address, "Other iPhone", "", "", token, certificate)

    monkeypatch.setattr(type(iphones), "connect", connect)
    answer = _connect(client, entry, MOVED)
    assert (answer.status_code, used) == (status, [(MOVED, "token", "certificate")])
    if status == 422:
        assert answer.json()["data"] == {"reason": "other", "detail": "Other iPhone"}
