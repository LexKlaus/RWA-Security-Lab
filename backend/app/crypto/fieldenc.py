"""Field encryption for personal data (Module 09, CTL-26): AES-256-GCM with the record as associated data.

Stored form: ``version (1) | key id (1) | nonce (12) | ciphertext and tag``. The associated data names the
table, column and record, so a ciphertext copied into another row or column does not decrypt. The key id
allows rotation: new values use the active key, old values stay readable while their key is configured.
"""

from __future__ import annotations

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

VERSION = 1


class FieldDecryptionError(Exception):
    """Wrong key, altered ciphertext, or ciphertext moved to another record."""


def parse_key(value: str) -> bytes:
    try:
        key = base64.b64decode(value, validate=True)
    except binascii.Error:
        raise ValueError("data key must be base64") from None
    if len(key) != 32:
        raise ValueError("data key must be 32 bytes")
    return key


class FieldCipher:
    def __init__(self, keys: dict[int, bytes], active: int):
        if active not in keys or any(not 0 <= k <= 255 for k in keys):
            raise ValueError("active key id must be one of the configured keys (0-255)")
        self._keys = {k: AESGCM(v) for k, v in keys.items()}
        self._active = active

    def encrypt(self, plaintext: str | bytes, aad: str) -> bytes:
        data = plaintext.encode() if isinstance(plaintext, str) else plaintext
        nonce = os.urandom(12)
        return (
            bytes([VERSION, self._active])
            + nonce
            + self._keys[self._active].encrypt(nonce, data, aad.encode())
        )

    def decrypt(self, blob: bytes, aad: str) -> bytes:
        blob = bytes(blob)
        if len(blob) < 30 or blob[0] != VERSION or blob[1] not in self._keys:
            raise FieldDecryptionError("unknown format or key id")
        try:
            return self._keys[blob[1]].decrypt(blob[2:14], blob[14:], aad.encode())
        except InvalidTag:
            raise FieldDecryptionError("authentication failed") from None

    def decrypt_text(self, blob: bytes, aad: str) -> str:
        return self.decrypt(blob, aad).decode()


def aad(table: str, column: str, record_id: str) -> str:
    return f"{table}|{column}|{record_id}"
