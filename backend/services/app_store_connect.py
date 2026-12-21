import asyncio
import base64
import json
import time
from datetime import datetime, timedelta, timezone
from typing import NamedTuple, Optional

import httpx2
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

from core.db import Session
from core.models import AppStoreConnectKey

API = "https://api.appstoreconnect.apple.com"
AUDIENCE = "appstoreconnect-v1"
PLATFORM = "IOS"
CERTIFICATE_TYPE = "IOS_DEVELOPMENT"
PROFILE_TYPE = "IOS_APP_DEVELOPMENT"
BUNDLE_PREFIX = "dev.cconnect.control"
BUNDLE_SUFFIX = ".xctrunner"
RENEW_BEFORE = timedelta(days=30)

_TOKEN_SECONDS = 1200
_TIMEOUT = 30.0
_RSA_BITS = 2048
_COORDINATE_BYTES = 32
_COMMON_NAME = "CConnect"
_ENABLED = "ENABLED"
_CONFLICT = 409


class AppleError(Exception):
    def __init__(self, detail: str, status: int = 0):
        super().__init__(detail)
        self.detail = detail
        self.status = status


class Credentials(NamedTuple):
    key_id: str
    issuer_id: str
    private_key: str


class Identity(NamedTuple):
    certificate_id: str
    certificate: str
    private_key: str
    team_id: str
    expires: datetime


class Signing(NamedTuple):
    identity: Identity
    profile: bytes
    bundle_id: str
    expires: datetime


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _signing_key(credentials: Credentials) -> ec.EllipticCurvePrivateKey:
    try:
        key = serialization.load_pem_private_key(credentials.private_key.encode(), password=None)
    except (ValueError, TypeError) as exc:
        raise AppleError(f"the .p8 key could not be read: {exc}") from exc
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise AppleError("the .p8 key is not an App Store Connect API key")
    return key


def _token(credentials: Credentials) -> str:
    now = int(time.time())
    header = {"alg": "ES256", "kid": credentials.key_id, "typ": "JWT"}
    claims = {"iss": credentials.issuer_id, "iat": now, "exp": now + _TOKEN_SECONDS, "aud": AUDIENCE}
    signing_input = f"{_encode(json.dumps(header).encode())}.{_encode(json.dumps(claims).encode())}"
    r, s = decode_dss_signature(_signing_key(credentials).sign(signing_input.encode(), ec.ECDSA(hashes.SHA256())))
    return f"{signing_input}.{_encode(r.to_bytes(_COORDINATE_BYTES, 'big') + s.to_bytes(_COORDINATE_BYTES, 'big'))}"


def _moment(value: object) -> datetime:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError as exc:
        raise AppleError(f"unexpected date from Apple: {value}") from exc


def _problem(response: httpx2.Response) -> AppleError:
    try:
        errors = response.json().get("errors") or []
    except ValueError:
        errors = []
    detail = "; ".join(str(error.get("detail") or error.get("title") or "") for error in errors if isinstance(error, dict)).strip("; ")
    return AppleError(detail or f"Apple answered {response.status_code}", response.status_code)


class _Client:
    def __init__(self, credentials: Credentials):
        self._credentials = credentials

    async def call(self, method: str, path: str, body: Optional[dict] = None, params: Optional[dict] = None) -> dict:
        headers = {"Authorization": f"Bearer {_token(self._credentials)}"}
        try:
            async with httpx2.AsyncClient(base_url=API, timeout=_TIMEOUT, headers=headers) as client:
                response = await client.request(method, path, json=body, params=params)
        except httpx2.HTTPError as exc:
            raise AppleError(str(exc) or type(exc).__name__) from exc
        if response.is_error:
            raise _problem(response)
        return response.json() if response.content else {}


def _row(row: AppStoreConnectKey) -> dict:
    return {
        "key_id": row.key_id,
        "issuer_id": row.issuer_id,
        "private_key": row.private_key,
        "certificate_id": row.certificate_id,
        "certificate": row.certificate,
        "certificate_key": row.certificate_key,
        "certificate_expires": row.certificate_expires,
    }


def stored() -> Optional[dict]:
    with Session() as session:
        row = session.query(AppStoreConnectKey).first()
        return _row(row) if row is not None else None


def configured() -> Optional[dict]:
    found = stored()
    return {"key_id": found["key_id"], "issuer_id": found["issuer_id"]} if found else None


def _keep(credentials: Credentials) -> None:
    with Session() as session:
        session.query(AppStoreConnectKey).filter(AppStoreConnectKey.key_id != credentials.key_id).delete()
        row = session.get(AppStoreConnectKey, credentials.key_id)
        if row is None:
            session.add(AppStoreConnectKey(key_id=credentials.key_id, issuer_id=credentials.issuer_id, private_key=credentials.private_key))
        else:
            row.issuer_id = credentials.issuer_id
            row.private_key = credentials.private_key
        session.commit()


def _keep_identity(key_id: str, identity: Identity) -> None:
    with Session() as session:
        row = session.get(AppStoreConnectKey, key_id)
        if row is not None:
            row.certificate_id = identity.certificate_id
            row.certificate = identity.certificate
            row.certificate_key = identity.private_key
            row.certificate_expires = identity.expires
            session.commit()


def forget() -> None:
    with Session() as session:
        session.query(AppStoreConnectKey).delete()
        session.commit()


async def save(key_id: str, issuer_id: str, private_key: str) -> None:
    credentials = Credentials(key_id.strip(), issuer_id.strip(), private_key.strip() + "\n")
    if not credentials.key_id or not credentials.issuer_id:
        raise AppleError("the key ID and the issuer ID are both needed")
    await _Client(credentials).call("GET", "/v1/bundleIds", params={"limit": 1})
    await asyncio.to_thread(_keep, credentials)


def _team_of(certificate: x509.Certificate) -> str:
    units = certificate.subject.get_attributes_for_oid(NameOID.ORGANIZATIONAL_UNIT_NAME)
    if not units:
        raise AppleError("Apple's certificate names no team")
    return str(units[0].value)


def _stored_identity(found: dict) -> Optional[Identity]:
    if not (found["certificate_id"] and found["certificate"] and found["certificate_key"] and found["certificate_expires"]):
        return None
    expires = found["certificate_expires"].replace(tzinfo=found["certificate_expires"].tzinfo or timezone.utc)
    if expires - RENEW_BEFORE <= datetime.now(timezone.utc):
        return None
    team = _team_of(x509.load_pem_x509_certificate(found["certificate"].encode()))
    return Identity(found["certificate_id"], found["certificate"], found["certificate_key"], team, expires)


async def _new_identity(client: _Client, previous: Optional[str]) -> Identity:
    key = rsa.generate_private_key(public_exponent=65537, key_size=_RSA_BITS)
    request = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, _COMMON_NAME)]))
        .sign(key, hashes.SHA256())
    )
    body = {"data": {"type": "certificates", "attributes": {"certificateType": CERTIFICATE_TYPE, "csrContent": request.public_bytes(serialization.Encoding.PEM).decode()}}}
    try:
        created = await client.call("POST", "/v1/certificates", body)
    except AppleError as exc:
        if exc.status != _CONFLICT or not previous:
            raise
        await client.call("DELETE", f"/v1/certificates/{previous}")
        created = await client.call("POST", "/v1/certificates", body)
    data = created.get("data") or {}
    attributes = data.get("attributes") or {}
    certificate = x509.load_der_x509_certificate(base64.b64decode(attributes.get("certificateContent") or ""))
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    return Identity(
        str(data.get("id") or ""),
        certificate.public_bytes(serialization.Encoding.PEM).decode(),
        private,
        _team_of(certificate),
        _moment(attributes.get("expirationDate") or certificate.not_valid_after_utc.isoformat()),
    )


async def _bundle(client: _Client, identifier: str) -> str:
    listed = await client.call("GET", "/v1/bundleIds", params={"filter[identifier]": identifier, "filter[platform]": PLATFORM})
    found = next((item for item in listed.get("data") or [] if (item.get("attributes") or {}).get("identifier") == identifier), None)
    if found is not None:
        return str(found["id"])
    body = {"data": {"type": "bundleIds", "attributes": {"identifier": identifier, "name": f"{_COMMON_NAME} control", "platform": PLATFORM}}}
    return str((await client.call("POST", "/v1/bundleIds", body))["data"]["id"])


async def _device(client: _Client, udid: str, name: str) -> str:
    listed = await client.call("GET", "/v1/devices", params={"filter[udid]": udid})
    found = next((item for item in listed.get("data") or [] if (item.get("attributes") or {}).get("udid") == udid), None)
    if found is None:
        body = {"data": {"type": "devices", "attributes": {"name": name, "udid": udid, "platform": PLATFORM}}}
        return str((await client.call("POST", "/v1/devices", body))["data"]["id"])
    if (found.get("attributes") or {}).get("status") != _ENABLED:
        body = {"data": {"type": "devices", "id": found["id"], "attributes": {"status": _ENABLED}}}
        await client.call("PATCH", f"/v1/devices/{found['id']}", body)
    return str(found["id"])


async def _profile(client: _Client, bundle: str, identity: Identity, device: str, identifier: str) -> tuple[bytes, datetime]:
    name = f"{_COMMON_NAME} {identifier} {datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    body = {
        "data": {
            "type": "profiles",
            "attributes": {"name": name, "profileType": PROFILE_TYPE},
            "relationships": {
                "bundleId": {"data": {"type": "bundleIds", "id": bundle}},
                "certificates": {"data": [{"type": "certificates", "id": identity.certificate_id}]},
                "devices": {"data": [{"type": "devices", "id": device}]},
            },
        }
    }
    attributes = (await client.call("POST", "/v1/profiles", body))["data"]["attributes"]
    return base64.b64decode(attributes["profileContent"]), _moment(attributes["expirationDate"])


_provisioning = asyncio.Lock()


async def provision(udid: str, device_name: str) -> Signing:
    async with _provisioning:
        found = await asyncio.to_thread(stored)
        if found is None:
            raise AppleError("no App Store Connect key is set")
        client = _Client(Credentials(found["key_id"], found["issuer_id"], found["private_key"]))
        identity = _stored_identity(found)
        if identity is None:
            identity = await _new_identity(client, found["certificate_id"])
            await asyncio.to_thread(_keep_identity, found["key_id"], identity)
        identifier = f"{BUNDLE_PREFIX}.{identity.team_id.lower()}{BUNDLE_SUFFIX}"
        bundle = await _bundle(client, identifier)
        device = await _device(client, udid, device_name or udid)
        profile, expires = await _profile(client, bundle, identity, device, identifier)
        return Signing(identity, profile, identifier, min(expires, identity.expires))


def keystore(identity: Identity, password: str) -> bytes:
    key = serialization.load_pem_private_key(identity.private_key.encode(), password=None)
    certificate = x509.load_pem_x509_certificate(identity.certificate.encode())
    encryption = (
        serialization.PrivateFormat.PKCS12.encryption_builder()
        .key_cert_algorithm(pkcs12.PBES.PBESv2SHA256AndAES256CBC)
        .hmac_hash(hashes.SHA256())
        .build(password.encode())
    )
    return pkcs12.serialize_key_and_certificates(_COMMON_NAME.encode(), key, certificate, None, encryption)
