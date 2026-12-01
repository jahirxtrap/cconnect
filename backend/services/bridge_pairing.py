import base64
import hashlib
import hmac
import ssl
from typing import NamedTuple

from spake2 import SPAKE2_A, SPAKE2_B, SPAKEError

CLIENT = b"client"
BRIDGE = b"bridge"

_CLIENT_ID = b"cconnect-server"
_BRIDGE_ID = b"cconnect-iphone"


class PairingError(Exception):
    pass


class Pending(NamedTuple):
    session: str
    key: bytes


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode()


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text.encode())


def opening(code: str) -> tuple[SPAKE2_A, str]:
    side = SPAKE2_A(code.encode(), idA=_CLIENT_ID, idB=_BRIDGE_ID)
    return side, _encode(side.start())


def concluded(side: SPAKE2_A, message: str) -> bytes:
    try:
        return side.finish(_decode(message))
    except (SPAKEError, ValueError) as exc:
        raise PairingError(str(exc) or type(exc).__name__) from exc


def answered(code: str, message: str) -> tuple[bytes, str]:
    side = SPAKE2_B(code.encode(), idA=_CLIENT_ID, idB=_BRIDGE_ID)
    outbound = side.start()
    try:
        return side.finish(_decode(message)), _encode(outbound)
    except (SPAKEError, ValueError) as exc:
        raise PairingError(str(exc) or type(exc).__name__) from exc


def proof(key: bytes, role: bytes, certificate: str) -> str:
    fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(certificate)).digest()
    return _encode(hmac.new(key, role + fingerprint, hashlib.sha256).digest())


def proven(key: bytes, role: bytes, certificate: str, offered: str) -> bool:
    return hmac.compare_digest(proof(key, role, certificate).encode(), offered.encode())
