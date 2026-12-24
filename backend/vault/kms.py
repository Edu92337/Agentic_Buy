"""KEK management behind a `Kms` interface (swap for AWS/GCP KMS or Vault Transit later)."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from common.settings import SECRETS_DIR


class Kms(Protocol):
    kek_id: str

    def wrap(self, dek: bytes, aad: bytes) -> bytes: ...

    def unwrap(self, wrapped: bytes, aad: bytes) -> bytes: ...


def _read_key(path: Path) -> bytes:
    st = path.stat()
    if stat.S_IMODE(st.st_mode) & 0o077:
        raise RuntimeError(f"{path.name} must be mode 0600")
    data = path.read_bytes()
    if len(data) != 32:
        raise RuntimeError(f"{path.name} must contain exactly 32 bytes")
    return data


class LocalFileKms:
    """MVP KMS: AES-256-GCM key-wrapping with a KEK read from backend/.secrets/kek.bin (0600)."""

    def __init__(self, path: Path | None = None) -> None:
        self._kek = _read_key(path or SECRETS_DIR / "kek.bin")
        self.kek_id = "local-file-v1"

    def wrap(self, dek: bytes, aad: bytes) -> bytes:
        nonce = os.urandom(12)
        return nonce + AESGCM(self._kek).encrypt(nonce, dek, aad)

    def unwrap(self, wrapped: bytes, aad: bytes) -> bytes:
        return AESGCM(self._kek).decrypt(wrapped[:12], wrapped[12:], aad)


def load_index_key(path: Path | None = None) -> bytes:
    return _read_key(path or SECRETS_DIR / "index_key.bin")
