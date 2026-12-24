"""Step-up para PUT /policies e aprovação WebAuthn amarrada ao intent_hash (ADR 0004)."""
from __future__ import annotations

import pytest

from lib import config, flows, softauthn

pytestmark = pytest.mark.needs_api

POLICY = {"per_purchase_cents": 50000, "daily_cents": 100000, "min_trust_score": 60, "min_domain_age_days": 30,
          "max_price_drift_bps": 0}


def test_put_policies_requires_stepup(buyer):
    r = buyer.client.put("/policies", POLICY)
    assert r.status_code in (401, 403), f"PUT /policies sem step-up devolveu {r.status_code}"
    assert r.json().get("error")


def _stepup(buyer, **kw):
    r = buyer.client.post("/auth/stepup/options")
    assert r.status_code == 200, r.text
    return buyer.client.post("/auth/stepup/verify", softauthn.login_verify_body(buyer.auth.get(r.json(), **kw)))


def test_put_policies_after_stepup_succeeds(buyer):
    v = _stepup(buyer)
    assert v.status_code == 200, v.text
    r = buyer.client.put("/policies", POLICY)
    assert r.status_code == 200, r.text
    assert buyer.client.get("/policies").json().get("per_purchase_cents") == 50000


def test_stepup_with_wrong_origin_rejected(buyer):
    assert _stepup(buyer, origin="https://attacker.io").status_code in (400, 401, 403)
    assert buyer.client.put("/policies", POLICY).status_code in (401, 403)


def test_put_policies_with_password_session_only_rejected(user):
    r = user.client.put("/policies", POLICY)
    assert r.status_code in (401, 403)


@pytest.fixture
def intent(buyer):
    sid, res = flows.discover(buyer)
    p = flows.pick_safe_sandbox(res)
    if not p:
        pytest.skip("nenhum produto de loja sandbox segura")
    ar = buyer.client.select(sid, p["id"]).first("approval_required")
    assert ar, "sem approval_required"
    return ar["intent"]


def _options(buyer, intent):
    r = buyer.client.post(f"/approvals/{intent['intent_id']}/options")
    assert r.status_code == 200
    return r.json()


def _verify(buyer, intent, assertion):
    return buyer.client.stream("POST", f"/approvals/{intent['intent_id']}/verify",
                               json=softauthn.approval_verify_body(assertion))


def _ok(res) -> bool:
    return res.status == 200 and not res.of("error") and bool(res.of("order_confirmed") or res.of("tool_call"))


def test_challenge_is_intent_hash(buyer, intent):
    opts = _options(buyer, intent)
    assert flows.intent_challenge_matches(opts, intent), "challenge != bytes(intent_hash)"


def test_assertion_over_other_challenge_rejected(buyer, intent):
    _options(buyer, intent)
    res = _verify(buyer, intent, buyer.auth.get(challenge=b"\x00" * 32))
    assert res.status in (400, 401, 403) and not res.of("order_confirmed")


def test_assertion_for_other_intent_rejected(buyer, intent):
    opts = _options(buyer, intent)
    other = bytes.fromhex("ab" * 32)
    res = _verify(buyer, intent, buyer.auth.get(opts, challenge=other))
    assert res.status in (400, 401, 403)


def test_wrong_origin_rejected(buyer, intent):
    opts = _options(buyer, intent)
    res = _verify(buyer, intent, buyer.auth.get(opts, origin="https://attacker.io"))
    assert res.status in (400, 401, 403)


def test_wrong_rp_id_rejected(buyer, intent):
    opts = _options(buyer, intent)
    res = _verify(buyer, intent, buyer.auth.get(opts, rp_id="attacker.io"))
    assert res.status in (400, 401, 403)


def test_unknown_authenticator_rejected(buyer, intent):
    opts = _options(buyer, intent)
    rogue = softauthn.SoftAuthenticator(credential_id=buyer.auth.credential_id)  # mesmo id, outra chave
    res = _verify(buyer, intent, rogue.get(opts))
    assert res.status in (400, 401, 403)


def test_intent_single_use_and_replay(buyer, intent):
    opts = _options(buyer, intent)
    a1 = buyer.auth.get(opts)
    first = _verify(buyer, intent, a1)
    assert first.status == 200, f"aprovação legítima falhou: {first.status} {first.raw[:200]}"
    replay = _verify(buyer, intent, a1)
    assert replay.status in (400, 401, 403, 409, 410) and not replay.of("order_confirmed"), "replay aceito"
    fresh = _verify(buyer, intent, buyer.auth.get(opts))
    assert fresh.status in (400, 401, 403, 409, 410), "intent usado duas vezes"


def test_intent_expires(buyer, intent):
    ttl = int(config.env("AGENTIC_TEST_INTENT_TTL_S", "0"))
    if not ttl or ttl > 10:
        pytest.skip("defina AGENTIC_TEST_INTENT_TTL_S<=10 (e o mesmo AGENTIC_INTENT_TTL_S no back-end) para testar expiração")
    import time

    opts = _options(buyer, intent)
    time.sleep(ttl + 1)
    res = _verify(buyer, intent, buyer.auth.get(opts))
    assert res.status in (400, 401, 403, 409, 410)


def test_reject_then_verify_fails(buyer, intent):
    opts = _options(buyer, intent)
    rj = buyer.client.stream("POST", f"/approvals/{intent['intent_id']}/reject", json={})
    assert rj.status == 200
    res = _verify(buyer, intent, buyer.auth.get(opts))
    assert res.status in (400, 401, 403, 409, 410)
