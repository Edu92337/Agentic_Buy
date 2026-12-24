"""Envelope encryption + blind index (ARCHITECTURE §3.5).

- Per-user DEK (32 random bytes) wrapped by the KMS KEK with AAD ``dek|<user_id>``.
- Records: AES-256-GCM(DEK, plaintext, AAD = ``<user_id>|<record_type>|<record_id>``), so a ciphertext
  copied to another user/record fails authentication.
- Blind index: HMAC-SHA256(index_key, normalized value) with a key separate from the KEK.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import unicodedata

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from vault.kms import Kms


def record_aad(user_id: str, record_type: str, record_id: str) -> bytes:
    return f"{user_id}|{record_type}|{record_id}".encode()


def dek_aad(user_id: str) -> bytes:
    return f"dek|{user_id}".encode()


def new_dek() -> bytes:
    return AESGCM.generate_key(bit_length=256)


def wrap_dek(kms: Kms, user_id: str, dek: bytes) -> bytes:
    return kms.wrap(dek, dek_aad(user_id))


def unwrap_dek(kms: Kms, user_id: str, wrapped: bytes) -> bytes:
    return kms.unwrap(wrapped, dek_aad(user_id))


def encrypt(dek: bytes, plaintext: bytes, aad: bytes) -> tuple[bytes, bytes]:
    nonce = os.urandom(12)
    return nonce, AESGCM(dek).encrypt(nonce, plaintext, aad)


def decrypt(dek: bytes, nonce: bytes, ciphertext: bytes, aad: bytes) -> bytes:
    return AESGCM(dek).decrypt(nonce, ciphertext, aad)


def normalize_for_index(value: str) -> str:
    v = unicodedata.normalize("NFKD", value)
    v = "".join(c for c in v if not unicodedata.combining(c))
    return " ".join(v.lower().split())


def blind_index(key: bytes, user_id: str, record_type: str, value: str) -> bytes:
    msg = f"{user_id}|{record_type}|{normalize_for_index(value)}".encode()
    return hmac.new(key, msg, hashlib.sha256).digest()
