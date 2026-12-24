from __future__ import annotations

import json
import time

from fastapi.testclient import TestClient

from common.passkeys import AssertionError_, verify_assertion
from common.settings import get_settings
from common.svcauth import sign
from devtools.soft_authenticator import SoftAuthenticator, b64url
from issuer_sim.app import app


def call(c, caller, secret, method, path, body=None):
    raw = b"" if body is None else json.dumps(body).encode()
    return c.request(method, path, content=raw, headers={"X-Svc-Auth": sign(secret, caller, method, path, raw),
                                                         "Content-Type": "application/json"})


def issue(c, **kw):
    s = get_settings()
    body = {"funding_token": "tok_test_visa", "merchant_lock": "orbita.localhost", "amount_limit_cents": 10000,
            "single_use": True, "ttl_s": 600, "intent_hash": "a" * 64, **kw}
    return call(c, "vault", s.svc_vault_issuer, "POST", "/v1/cards", body).json()


def auth(c, card, **kw):
    s = get_settings()
    body = {"pan": card["pan"], "exp_month": card["exp_month"], "exp_year": card["exp_year"], "cvc": card["cvc"],
            "amount_cents": 10000, "merchant_domain": "orbita.localhost", **kw}
    return call(c, "store", s.svc_store_issuer, "POST", "/v1/authorize", body).json()


def test_issuer_requires_svc_auth():
    c = TestClient(app)
    assert c.post("/v1/cards", json={}).status_code == 401
    # a store cannot issue cards, the vault cannot authorize charges
    assert call(c, "store", get_settings().svc_store_issuer, "POST", "/v1/cards", {}).status_code == 401


def test_issuer_locks():
    c = TestClient(app)
    card = issue(c)
    assert len(card["pan"]) == 16
    assert auth(c, card, merchant_domain="evil.localhost")["decline_reason"] == "merchant_lock_mismatch"
    assert auth(c, card, amount_cents=10001)["decline_reason"] == "amount_limit_exceeded"
    assert auth(c, card, cvc="000" if card["cvc"] != "000" else "111")["decline_reason"] == "bad_cvc"
    assert auth(c, card)["approved"] is True
    assert auth(c, card)["decline_reason"] == "single_use_consumed"
    card2 = issue(c)
    s = get_settings()
    assert call(c, "vault", s.svc_vault_issuer, "POST", f"/v1/cards/{card2['card_id']}/revoke", {}).status_code == 200
    assert auth(c, card2)["decline_reason"] == "card_revoked"


def test_issuer_expiry(monkeypatch):
    c = TestClient(app)
    card = issue(c, ttl_s=60)
    monkeypatch.setattr(time, "time", lambda: 10**10)
    assert auth(c, card)["decline_reason"] == "card_expired"


def test_soft_authenticator_against_verifier():
    from webauthn import verify_registration_response

    a = SoftAuthenticator()
    challenge = b"\x01" * 32
    reg = a.create({"user": {"id": b64url(b"u" * 16)}, "challenge": b64url(challenge)})
    v = verify_registration_response(credential=json.dumps(reg), expected_challenge=challenge,
                                     expected_rp_id="localhost", expected_origin="http://localhost:3000",
                                     require_user_verification=True)
    intent_hash = bytes.fromhex("ab" * 32)
    assertion = a.get({"challenge": b64url(intent_hash)})
    assert verify_assertion(assertion, intent_hash, v.credential_public_key, 0) == 1
    # an assertion over a different intent hash must fail
    other = a.get({"challenge": b64url(b"\x02" * 32)})
    try:
        verify_assertion(other, intent_hash, v.credential_public_key, 1)
        raise AssertionError("should fail")
    except AssertionError_:
        pass
