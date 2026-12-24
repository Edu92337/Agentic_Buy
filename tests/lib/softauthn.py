"""Autenticador WebAuthn em software (ES256, attestation "none") para testes de API.

Produz JSON no formato que ``py_webauthn`` (lib ``webauthn``) aceita em
``verify_registration_response``/``verify_authentication_response``.
Permite forjar asserções com challenge/origem/rpId arbitrários para os testes
negativos (replay, intent trocado, origem errada).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
from dataclasses import dataclass, field

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from . import config


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def b64u_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def unwrap_options(opts: dict) -> dict:
    """Aceita {publicKey: {...}}, {options: {...}} ou o objeto direto."""
    for k in ("publicKey", "options"):
        if isinstance(opts.get(k), dict):
            return unwrap_options(opts[k])
    return opts


@dataclass
class SoftAuthenticator:
    rp_id: str = config.WEBAUTHN_RP_ID
    origin: str = config.WEBAUTHN_ORIGIN
    key: ec.EllipticCurvePrivateKey = field(default_factory=lambda: ec.generate_private_key(ec.SECP256R1()))
    credential_id: bytes = field(default_factory=lambda: os.urandom(32))
    sign_count: int = 0
    user_handle: bytes | None = None

    # ------------------------------------------------------------------ helpers
    def _cose_pub(self) -> bytes:
        nums = self.key.public_key().public_numbers()
        return cbor2.dumps({1: 2, 3: -7, -1: 1, -2: nums.x.to_bytes(32, "big"), -3: nums.y.to_bytes(32, "big")})

    def _client_data(self, typ: str, challenge_b64u: str, origin: str | None) -> bytes:
        return json.dumps(
            {"type": typ, "challenge": challenge_b64u, "origin": origin or self.origin, "crossOrigin": False},
            separators=(",", ":"),
        ).encode()

    # ------------------------------------------------------------------ registration
    def create(self, options: dict, *, origin: str | None = None) -> dict:
        o = unwrap_options(options)
        rp_id = (o.get("rp") or {}).get("id") or self.rp_id
        user = o.get("user") or {}
        if user.get("id"):
            self.user_handle = b64u_dec(user["id"]) if isinstance(user["id"], str) else bytes(user["id"])
        cdj = self._client_data("webauthn.create", o["challenge"], origin)
        flags = 0x01 | 0x04 | 0x40  # UP | UV | AT
        attested = b"\x00" * 16 + struct.pack(">H", len(self.credential_id)) + self.credential_id + self._cose_pub()
        auth_data = hashlib.sha256(rp_id.encode()).digest() + bytes([flags]) + struct.pack(">I", self.sign_count) + attested
        att_obj = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        return {
            "id": b64u(self.credential_id),
            "rawId": b64u(self.credential_id),
            "type": "public-key",
            "authenticatorAttachment": "platform",
            "clientExtensionResults": {},
            "response": {
                "clientDataJSON": b64u(cdj),
                "attestationObject": b64u(att_obj),
                "transports": ["internal"],
            },
        }

    # ------------------------------------------------------------------ authentication
    def get(
        self,
        options: dict | None = None,
        *,
        challenge: bytes | str | None = None,
        origin: str | None = None,
        rp_id: str | None = None,
        bump_counter: bool = True,
    ) -> dict:
        o = unwrap_options(options or {})
        if challenge is None:
            challenge_b64 = o["challenge"]
        elif isinstance(challenge, bytes):
            challenge_b64 = b64u(challenge)
        else:
            challenge_b64 = challenge
        rp = rp_id or o.get("rpId") or self.rp_id
        if bump_counter:
            self.sign_count += 1
        cdj = self._client_data("webauthn.get", challenge_b64, origin)
        auth_data = hashlib.sha256(rp.encode()).digest() + bytes([0x01 | 0x04]) + struct.pack(">I", self.sign_count)
        sig = self.key.sign(auth_data + hashlib.sha256(cdj).digest(), ec.ECDSA(hashes.SHA256()))
        resp = {
            "clientDataJSON": b64u(cdj),
            "authenticatorData": b64u(auth_data),
            "signature": b64u(sig),
        }
        if self.user_handle:
            resp["userHandle"] = b64u(self.user_handle)
        return {
            "id": b64u(self.credential_id),
            "rawId": b64u(self.credential_id),
            "type": "public-key",
            "authenticatorAttachment": "platform",
            "clientExtensionResults": {},
            "response": resp,
        }


def challenge_of(options: dict) -> bytes:
    return b64u_dec(unwrap_options(options)["challenge"])


# Formatos de corpo (CredentialIn / AssertionIn em backend/api). Centralizados aqui.
def register_verify_body(credential: dict) -> dict:
    return {"credential": credential}


def login_verify_body(credential: dict) -> dict:
    return {"credential": credential}


def approval_verify_body(assertion: dict) -> dict:
    return {"assertion": assertion}
