from __future__ import annotations

import pytest

from app.core.crypto import decrypt_json, encrypt_json


def test_roundtrip() -> None:
    payload = {"ltuid": "123", "ltoken": "secret-token", "nested": [1, 2, 3]}
    token = encrypt_json(payload)
    assert token.startswith("v1:")
    assert "secret-token" not in token
    assert decrypt_json(token) == payload


def test_nonce_is_random() -> None:
    assert encrypt_json({"a": 1}) != encrypt_json({"a": 1})


def test_tampered_ciphertext_fails() -> None:
    token = encrypt_json({"a": 1})
    version, blob = token.split(":", 1)
    tampered = blob[:-4] + ("AAAA" if not blob.endswith("AAAA") else "BBBB")
    with pytest.raises(Exception):
        decrypt_json(f"{version}:{tampered}")


def test_malformed_token() -> None:
    with pytest.raises(ValueError):
        decrypt_json("nonsense")
