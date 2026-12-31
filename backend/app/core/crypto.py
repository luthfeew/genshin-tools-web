"""Encryption helpers for the credential vault.

Credentials (HoYoLAB cookies, authkeys) are encrypted with AES-256-GCM using a
key derived from ``settings.secret_key``. The wire format is::

    v<key_version>:<urlsafe_b64(nonce || ciphertext)>

Keeping the key version in the payload allows rotating the master key later.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from functools import lru_cache
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

CURRENT_KEY_VERSION = 1
_NONCE_SIZE = 12


@lru_cache
def _derive_key(master_secret: str, version: int) -> bytes:
    # HKDF-like derivation without extra dependencies: HMAC-SHA256 as PRF.
    return hmac.new(
        master_secret.encode("utf-8"),
        f"genshin-tools:credential-vault:v{version}".encode("utf-8"),
        hashlib.sha256,
    ).digest()


def _aes(version: int = CURRENT_KEY_VERSION) -> AESGCM:
    return AESGCM(_derive_key(settings.secret_key, version))


def encrypt_bytes(raw: bytes) -> str:
    nonce = os.urandom(_NONCE_SIZE)
    ciphertext = _aes().encrypt(nonce, raw, None)
    blob = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
    return f"v{CURRENT_KEY_VERSION}:{blob}"


def decrypt_bytes(token: str) -> bytes:
    try:
        version_part, blob = token.split(":", 1)
        version = int(version_part.removeprefix("v"))
    except (ValueError, AttributeError) as exc:  # pragma: no cover - defensive
        raise ValueError("Malformed ciphertext") from exc
    if version < 1:
        raise ValueError("Unsupported key version")
    data = base64.urlsafe_b64decode(blob.encode("ascii"))
    nonce, ciphertext = data[:_NONCE_SIZE], data[_NONCE_SIZE:]
    return _aes(version).decrypt(nonce, ciphertext, None)


def encrypt_json(payload: Any) -> str:
    return encrypt_bytes(json.dumps(payload, separators=(",", ":")).encode("utf-8"))


def decrypt_json(token: str) -> Any:
    return json.loads(decrypt_bytes(token).decode("utf-8"))
