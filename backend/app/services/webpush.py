"""Standard Web Push (RFC 8030) with VAPID (RFC 8292) and aes128gcm payloads (RFC 8291).

Implemented on ``cryptography`` and ``http_ece`` rather than a client library that would pull in
two HTTP stacks. The server's VAPID key is a P-256 private key (PEM) from
``AQUALENS_VAPID_PRIVATE_KEY``; without it, push is disabled and nothing is sent. Subscriptions
hold only what the browser's push service needs (endpoint and the two public keys): no account,
email or location.

Time complexity O(payload) per message; one HTTPS request per subscription.
"""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

import http_ece
import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from app.core.config import get_settings

TTL_SECONDS = 24 * 3600  # a missed alert older than a day is no longer news
GONE = {404, 410}  # the push service says the subscription no longer exists


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@dataclass(frozen=True, slots=True)
class Subscription:
    endpoint: str
    p256dh: str  # browser's public key, base64url
    auth: str  # browser's auth secret, base64url


@lru_cache(maxsize=4)
def _key(pem: str) -> ec.EllipticCurvePrivateKey:
    key = serialization.load_pem_private_key(pem.encode(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey) or key.curve.name != "secp256r1":
        raise ValueError("AQUALENS_VAPID_PRIVATE_KEY must be a P-256 (prime256v1) private key")
    return key


def server_key() -> ec.EllipticCurvePrivateKey | None:
    pem = get_settings().aqualens_vapid_private_key
    return _key(pem.strip()) if pem and pem.strip() else None


def public_key_b64(key: ec.EllipticCurvePrivateKey) -> str:
    """The uncompressed public point, as browsers expect for applicationServerKey."""
    raw = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return b64url(raw)


def vapid_authorization(endpoint: str, key: ec.EllipticCurvePrivateKey, subject: str) -> str:
    """``vapid t=<ES256 JWT>, k=<public key>`` for one push service origin, valid 12 hours."""
    parts = urlsplit(endpoint)
    header = b64url(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = {
        "aud": f"{parts.scheme}://{parts.netloc}",
        "exp": int(time.time()) + 12 * 3600,
        "sub": subject,
    }
    body = b64url(json.dumps(claims, separators=(",", ":")).encode())
    der = key.sign(f"{header}.{body}".encode(), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    signature = b64url(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={header}.{body}.{signature}, k={public_key_b64(key)}"


def encrypt(payload: bytes, sub: Subscription) -> bytes:
    """aes128gcm body for one subscription (fresh ephemeral key and salt per message)."""
    ephemeral = ec.generate_private_key(ec.SECP256R1())
    return http_ece.encrypt(
        payload,
        private_key=ephemeral,
        dh=unb64url(sub.p256dh),
        auth_secret=unb64url(sub.auth),
        version="aes128gcm",
    )


def send(sub: Subscription, message: dict[str, Any], client: httpx.Client) -> int:
    """POST one notification; returns the push service's status code (201 accepted)."""
    key = server_key()
    if key is None:
        raise RuntimeError("Web Push is not configured (AQUALENS_VAPID_PRIVATE_KEY)")
    settings = get_settings()
    response = client.post(
        sub.endpoint,
        content=encrypt(json.dumps(message, separators=(",", ":")).encode(), sub),
        headers={
            "Authorization": vapid_authorization(
                sub.endpoint, key, settings.aqualens_vapid_subject
            ),
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": str(TTL_SECONDS),
            "Urgency": "normal",
        },
        timeout=10.0,
    )
    return response.status_code
