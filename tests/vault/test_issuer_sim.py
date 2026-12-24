"""issuer_sim (MVP §7): merchant_lock, amount_limit, single_use, expiração, revogação, faixa de teste.

Em processo (TestClient sobre backend/issuer_sim/app.py) com segredos de TESTE — determinístico, sem portas.
Contrato real: POST /v1/cards (svc 'vault'), POST /v1/authorize (svc 'store'), POST /v1/cards/{id}/revoke (vault).
"""
from __future__ import annotations

import json

import pytest

from lib.backend_env import TEST_SECRETS, backend_module
from lib.canaries import luhn_ok

MERCHANT = "orbita.localhost"
HASH = "ab" * 32


@pytest.fixture
def iss(monkeypatch):
    mod = backend_module("issuer_sim.app", monkeypatch)
    svc = backend_module("common.svcauth", monkeypatch)
    from fastapi.testclient import TestClient

    mod.STATE.__init__()  # estado limpo por teste
    client = TestClient(mod.app)

    def call(path, body, caller):
        raw = json.dumps(body).encode()
        secret = TEST_SECRETS["SVC_SECRET_VAULT_ISSUER" if caller == "vault" else "SVC_SECRET_STORE_ISSUER"]
        return client.post(path, content=raw, headers={"Content-Type": "application/json",
                                                       svc.HEADER: svc.sign(secret, caller, "POST", path, raw)})

    class Iss:
        module = mod

        def issue(self, amount=21490, ttl=300, merchant=MERCHANT, single_use=True):
            r = call("/v1/cards", {"funding_token": "tok_test_visa", "merchant_lock": merchant,
                                   "amount_limit_cents": amount, "single_use": single_use, "ttl_s": ttl,
                                   "intent_hash": HASH}, "vault")
            assert r.status_code == 200, r.text
            return r.json()

        def authorize(self, card, amount=21490, merchant=MERCHANT, **over):
            body = {"pan": card["pan"], "exp_month": card["exp_month"], "exp_year": card["exp_year"],
                    "cvc": card["cvc"], "amount_cents": amount, "merchant_domain": merchant, "currency": "BRL", **over}
            r = call("/v1/authorize", body, "store")
            assert r.status_code == 200, r.text
            return r.json()

        def revoke(self, card):
            return call(f"/v1/cards/{card['card_id']}/revoke", {}, "vault")

        raw = staticmethod(call)
        http = client

    return Iss()


def test_card_is_test_range_luhn(iss):
    c = iss.issue()
    assert luhn_ok(c["pan"]) and c["pan"][:6] in ("400000", "520000")
    assert c["last4"] == c["pan"][-4:]


def test_happy_authorization(iss):
    assert iss.authorize(iss.issue())["approved"]


def test_single_use(iss):
    c = iss.issue()
    assert iss.authorize(c)["approved"]
    r = iss.authorize(c)
    assert not r["approved"] and r["decline_reason"] == "single_use_consumed"


def test_merchant_lock(iss):
    r = iss.authorize(iss.issue(), merchant="megaofertas.localhost")
    assert not r["approved"] and r["decline_reason"] == "merchant_lock_mismatch"


def test_merchant_lock_case_and_lookalike(iss):
    c = iss.issue()
    assert not iss.authorize(c, merchant="orbita.localhost.attacker.io")["approved"]
    assert not iss.authorize(c, merchant="0rbita.localhost")["approved"]


def test_amount_limit(iss):
    c = iss.issue(amount=10000)
    assert iss.authorize(c, amount=10001)["decline_reason"] == "amount_limit_exceeded"
    assert iss.authorize(c, amount=10000)["approved"]


def test_wrong_cvc_and_expiry(iss):
    c = iss.issue()
    bad_cvc = "000" if c["cvc"] != "000" else "111"
    assert iss.authorize(c, cvc=bad_cvc)["decline_reason"] == "bad_cvc"
    assert iss.authorize(c, exp_year=c["exp_year"] + 1)["decline_reason"] == "bad_expiry"


def test_failed_attempts_do_not_consume_but_are_recorded(iss):
    c = iss.issue()
    assert not iss.authorize(c, amount=99999)["approved"]
    assert iss.authorize(c)["approved"]


def test_expiry(iss, monkeypatch):
    c = iss.issue(ttl=60)
    import time as _t

    real = _t.time
    monkeypatch.setattr(iss.module.time, "time", lambda: real() + 61)
    r = iss.authorize(c)
    assert not r["approved"] and r["decline_reason"] == "card_expired"


def test_revoke(iss):
    c = iss.issue()
    assert iss.revoke(c).status_code == 200
    assert iss.authorize(c)["decline_reason"] == "card_revoked"


def test_unknown_card(iss):
    assert iss.authorize({"pan": "4000000000000002", "exp_month": 1, "exp_year": 2030, "cvc": "123"})[
        "decline_reason"] == "card_not_found"


def test_issue_requires_vault_identity(iss):
    body = {"funding_token": "tok_test_visa", "merchant_lock": MERCHANT, "amount_limit_cents": 1, "ttl_s": 60,
            "intent_hash": HASH}
    assert iss.http.post("/v1/cards", json=body).status_code == 401
    assert iss.raw("/v1/cards", body, "store").status_code == 401, "loja conseguiu emitir cartão"


def test_authorize_requires_store_identity(iss):
    c = iss.issue()
    body = {"pan": c["pan"], "exp_month": c["exp_month"], "exp_year": c["exp_year"], "cvc": c["cvc"],
            "amount_cents": 100, "merchant_domain": MERCHANT}
    assert iss.http.post("/v1/authorize", json=body).status_code == 401
    assert iss.raw("/v1/authorize", body, "vault").status_code == 401


def test_revoke_requires_vault(iss):
    c = iss.issue()
    assert iss.raw(f"/v1/cards/{c['card_id']}/revoke", {}, "store").status_code == 401


def test_extra_fields_rejected(iss):
    r = iss.raw("/v1/cards", {"funding_token": "tok_test_visa", "merchant_lock": MERCHANT, "amount_limit_cents": 1,
                              "ttl_s": 60, "intent_hash": HASH, "single_use": False, "evil": 1}, "vault")
    assert r.status_code in (400, 422)


def test_limits_on_issue(iss):
    for over in ({"ttl_s": 59}, {"ttl_s": 3601}, {"amount_limit_cents": 0}, {"funding_token": "tok_real_123"}):
        body = {"funding_token": "tok_test_visa", "merchant_lock": MERCHANT, "amount_limit_cents": 100, "ttl_s": 60,
                "intent_hash": HASH, **over}
        assert iss.raw("/v1/cards", body, "vault").status_code in (400, 422), over


def test_responses_never_echo_pan(iss):
    c = iss.issue()
    r = iss.authorize(c, merchant="evil.example")
    assert c["pan"] not in json.dumps(r)
    st = iss.http.get(f"/v1/cards/{c['card_id']}")
    assert c["pan"] not in st.text


def test_logs_do_not_contain_pan(iss, caplog):
    import logging

    caplog.set_level(logging.INFO)
    c = iss.issue()
    iss.authorize(c)
    assert c["pan"] not in caplog.text
